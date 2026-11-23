import hashlib
import logging
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Lock

from thesis_backend.config import settings
from thesis_backend.services.document_reader import extract_document

from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from thesis_backend.models import CVDocument, ExtractionJob
from thesis_backend.database.session import SessionLocal
from thesis_backend.services import candidates as candidate_service
from thesis_backend.services.model_client import extract_profile

logger = logging.getLogger("thesis_backend.performance")

ACTIVE_STATUSES = {"queued", "reading", "extracting"}
MAX_ACTIVE_JOBS = 4

queue_lock = Lock()
executor = ThreadPoolExecutor(max_workers=1)


def source_hash(path: Path) -> str:
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def get_file_info(ident: str) -> tuple[str, str] | None:
    with SessionLocal() as db:
        job = db.get(ExtractionJob, ident)

        if job is None:
            return None

        return job.document.object_key, job.document.filename

def job_to_dict(job: ExtractionJob) -> dict:
    document = job.document
    result = {
        "id": job.id,
        "filename": document.filename,
        "status": job.status,
        "source_url": f"/api/extractions/{job.id}/original",
        "candidate_id": document.candidate_id,
        "candidate_match_status": document.candidate_match_status,
        "candidate_match_ids": document.candidate_match_ids,
    }

    profile = document.candidate.profile if document.candidate else document.profile
    if profile is not None:
        result["profile"] = profile

    if job.error is not None:
        result["error"] = job.error

    if job.seconds is not None:
        result["seconds"] = job.seconds

    return result

def create_job(
    ident: str,
    filename: str,
    object_key: str,
    content_type: str,
    file_size: int,
    sha256: str,
    candidate_id: str | None = None,
) -> dict | None:
    with queue_lock:
        with SessionLocal() as db:
            active_jobs = db.scalar(
                select(func.count(ExtractionJob.id)).where(
                    ExtractionJob.status.in_(ACTIVE_STATUSES)
                )
            ) or 0

            if active_jobs >= MAX_ACTIVE_JOBS:
                return None

            document = CVDocument(
                id=ident,
                candidate_id=candidate_id,
                filename=filename,
                object_key=object_key,
                content_type=content_type,
                file_size=file_size,
                sha256=sha256,
                candidate_match_status="assigned" if candidate_id else "unassigned",
                candidate_match_ids=[],
            )
            job = ExtractionJob(id=ident, document=document, status="queued")

            db.add(document)
            db.commit()
            db.refresh(job)

            return job_to_dict(job)


def find_duplicate_document(sha256: str) -> dict | None:
    with SessionLocal() as db:
        document = db.scalar(
            select(CVDocument)
            .where(CVDocument.sha256 == sha256)
            .order_by(CVDocument.created_at)
        )
        if document is None:
            return None
        return {
            "document_id": document.id,
            "candidate_id": document.candidate_id,
        }


def get_job(ident: str) -> dict | None:
    with SessionLocal() as db:
        job = db.get(ExtractionJob, ident)

        if job is None:
            return None

        return job_to_dict(job)


def list_jobs() -> list[dict]:
    with SessionLocal() as db:
        jobs = db.scalars(
            select(ExtractionJob)
            .options(
                selectinload(ExtractionJob.document).selectinload(CVDocument.candidate)
            )
            .order_by(ExtractionJob.created_at.desc())
            .limit(100)
        ).all()

        return [job_to_dict(job) for job in jobs]


def remove_job(ident: str, delete_document: bool = False) -> None:
    with SessionLocal() as db:
        job = db.get(ExtractionJob, ident)

        if job is not None:
            if delete_document:
                db.delete(job.document)
            else:
                db.delete(job)
            db.commit()


def update_job(ident: str, **values) -> None:
    with SessionLocal() as db:
        job = db.get(ExtractionJob, ident)

        if job is None:
            return

        for field, value in values.items():
            setattr(job, field, value)

        db.commit()


def update_candidate_profile(ident: str, profile: dict) -> dict:
    with SessionLocal() as db:
        job = db.scalar(
            select(ExtractionJob)
            .where(ExtractionJob.id == ident)
            .options(
                selectinload(ExtractionJob.document).selectinload(CVDocument.candidate)
            )
        )
        if job is None:
            raise ValueError("Extraction not found.")
        candidate = job.document.candidate
        if candidate is None:
            raise ValueError(
                "Resolve the candidate assignment before editing this profile."
            )
        candidate_service.update_profile(
            db,
            candidate.id,
            profile,
            candidate.profile_version,
            source="recruiter",
        )
        db.commit()
        return job_to_dict(job)


def complete_job(
    ident: str,
    profile: dict,
    seconds: float,
    reader_seconds: float,
    model_seconds: float,
) -> None:
    with SessionLocal() as db:
        job = db.get(ExtractionJob, ident)
        if job is None:
            return

        document = job.document
        document.profile = profile
        if document.candidate_id is not None:
            document.candidate_match_status = "assigned"
            document.candidate_match_ids = []
        else:
            matches = candidate_service.find_contact_matches(db, profile)
            if matches:
                document.candidate_match_status = "needs_review"
                document.candidate_match_ids = [item.id for item in matches]
            else:
                candidate = candidate_service.create_candidate(
                    db,
                    profile,
                    source="extraction",
                    source_document_id=document.id,
                )
                document.candidate = candidate
                document.candidate_match_status = "assigned"
                document.candidate_match_ids = []
        job.status = "complete"
        job.seconds = seconds
        job.reader_seconds = reader_seconds
        job.model_seconds = model_seconds
        db.commit()


def start_job(ident: str, source: Path) -> None:
    executor.submit(process, ident, source)


def process(ident: str, source: Path) -> None:
    started_at = time.monotonic()
    folder = source.parent

    try:
        logger.info(
            "Extraction started: id=%s filename=%s bytes=%d",
            ident,
            source.name,
            source.stat().st_size,
        )
        update_job(ident, status="reading")
        reader_started = time.monotonic()
        document = extract_document(source, ocr_dpi=settings.ocr_dpi)
        reader_seconds = time.monotonic() - reader_started

        if not any(page.lines for page in document.pages):
            raise ValueError("The reader found no usable text in this file.")

        logger.info(
            "Reader complete: id=%s seconds=%.3f pages=%d lines=%d "
            "methods=%s warnings=%d",
            ident,
            reader_seconds,
            len(document.pages),
            sum(len(page.lines) for page in document.pages),
            sorted({page.source_method for page in document.pages}),
            len(getattr(document, "warnings", [])),
        )

        update_job(ident, status="extracting")
        inference_started = time.monotonic()
        profile = extract_profile(document)
        inference_seconds = time.monotonic() - inference_started
        total_seconds = time.monotonic() - started_at

        logger.info(
            "Extraction complete: id=%s pages=%d reader=%.3fs "
            "inference_and_postprocess=%.3fs total=%.3fs methods=%s",
            ident,
            len(document.pages),
            reader_seconds,
            inference_seconds,
            total_seconds,
            sorted({page.source_method for page in document.pages}),
        )

        complete_job(
            ident,
            profile.model_dump(mode="json"),
            round(total_seconds, 2),
            round(reader_seconds, 3),
            round(inference_seconds, 3),
        )
    except Exception:
        logger.exception("Extraction failed: id=%s", ident)
        update_job(
            ident,
            status="failed",
            error="Extraction failed. Check the backend terminal for details.",
            seconds=round(time.monotonic() - started_at, 2),
        )
    finally:
        shutil.rmtree(folder, ignore_errors=True)



def shutdown() -> None:
    executor.shutdown(
        wait=False,
        cancel_futures=True,
    )
