import hashlib
import logging
import shutil
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Lock

from thesis_backend.config import settings
from thesis_backend.services.document_reader import extract_document

from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import Session, selectinload

from thesis_backend.models import Candidate, CVDocument, ExtractionJob
from thesis_backend.schemas.extraction import CvProfile, SourceDocument
from thesis_backend.database.session import SessionLocal
from thesis_backend.services import candidates as candidate_service
from thesis_backend.services import object_storage
from thesis_backend.services.model_client import extract_profile
from thesis_backend.services.vision_extraction import InvalidVisionDocumentError, extract_pdf_profile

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
        "document_id": document.id,
        "document_profile": document.profile,
        "status": job.status,
        "source_url": f"/api/extractions/{job.id}/original",
        "candidate_id": document.candidate_id,
        "candidate_name": document.candidate.full_name if document.candidate else None,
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

class CandidateUnavailableError(ValueError):
    pass


class DuplicateDocumentError(ValueError):
    def __init__(self, document: CVDocument):
        self.document_id = document.id
        self.candidate_id = document.candidate_id


def store_upload(
    ident: str,
    filename: str,
    object_key: str,
    content_type: str,
    file_size: int,
    source: Path,
    candidate_id: str | None = None,
    *,
    profile: dict | None = None,
    actor_id: str | None = None,
) -> dict | None:
    sha256 = source_hash(source)
    with queue_lock:
        with SessionLocal() as db:
            db.info["actor_id"] = actor_id
            if db.get_bind().dialect.name == "postgresql":
                # The key serializes competing uploads across API workers.
                lock_key = int.from_bytes(bytes.fromhex(sha256)[:8], "big", signed=True)
                db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": lock_key})
            duplicate = db.scalar(select(CVDocument).where(
                CVDocument.sha256 == sha256,
            ).order_by(CVDocument.created_at, CVDocument.id).limit(1))
            if duplicate is not None:
                raise DuplicateDocumentError(duplicate)
            if candidate_id is not None:
                candidate = db.scalar(
                    select(Candidate).where(Candidate.id == candidate_id).with_for_update()
                )
                if candidate is None or candidate.archived_at is not None:
                    raise CandidateUnavailableError(candidate_id)
            if profile is None:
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
            job = ExtractionJob(
                id=ident, document=document, status="queued" if profile is None else "complete",
            )
            db.add(document)
            db.flush()
            if profile is not None:
                assign_document_profile(db, document, profile, source="manual")
                db.flush()
            result = job_to_dict(job)
            try:
                object_storage.store_original(source, object_key, content_type)
                db.commit()
            except Exception:
                try:
                    object_storage.remove_file(object_key)
                except object_storage.ACCESS_ERRORS:
                    logger.exception("Unable to clean up object for failed upload %s", ident)
                raise

    if profile is not None:
        return result

    try:
        start_job(ident, source)
    except RuntimeError:
        logger.exception("Unable to schedule extraction %s", ident)
        error = "Unable to start extraction."
        update_job(ident, status="failed", error=error)
        result.update(status="failed", error=error)
        shutil.rmtree(source.parent, ignore_errors=True)
    return result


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


def library_page(
    db: Session, q: str | None, status: str | None, page: int, page_size: int,
) -> dict:
    latest_id = (
        select(ExtractionJob.id)
        .where(ExtractionJob.document_id == CVDocument.id)
        .order_by(ExtractionJob.created_at.desc(), ExtractionJob.id.desc())
        .limit(1)
        .correlate(CVDocument)
        .scalar_subquery()
    )
    files = (
        select(
            ExtractionJob.id,
            CVDocument.filename,
            CVDocument.candidate_id,
            Candidate.full_name.label("candidate_name"),
            CVDocument.candidate_match_status,
            ExtractionJob.status,
        )
        .select_from(CVDocument)
        .join(ExtractionJob, ExtractionJob.id == latest_id)
        .outerjoin(Candidate, Candidate.id == CVDocument.candidate_id)
    )
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        files = files.where(or_(
            CVDocument.filename.ilike(pattern),
            Candidate.full_name.ilike(pattern),
            Candidate.primary_email.ilike(pattern),
        ))
    if status == "needs_review":
        files = files.where(CVDocument.candidate_match_status == "needs_review")
    elif status == "failed":
        files = files.where(ExtractionJob.status == "failed")
    elif status == "processing":
        files = files.where(ExtractionJob.status.in_(ACTIVE_STATUSES))
    total = db.scalar(select(func.count()).select_from(files.subquery())) or 0
    items = db.execute(
        files.order_by(CVDocument.created_at.desc(), CVDocument.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).mappings()
    return {"items": [dict(item) for item in items], "total": total, "page": page, "page_size": page_size}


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


def update_candidate_profile(ident: str, profile: dict, *, actor_id: str) -> dict:
    with SessionLocal() as db:
        db.info["actor_id"] = actor_id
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


def assign_document_profile(db: Session, document: CVDocument, profile: dict, *, source: str) -> None:
    document.profile = profile
    if document.candidate_id is not None:
        document.candidate_match_status = "assigned"
        document.candidate_match_ids = []
        return
    matches = candidate_service.find_contact_matches(db, profile)
    if matches:
        document.candidate_match_status = "needs_review"
        document.candidate_match_ids = [item.id for item in matches]
        return
    document.candidate = candidate_service.create_candidate(
        db, profile, source=source, source_document_id=document.id,
    )
    document.candidate_match_status = "assigned"
    document.candidate_match_ids = []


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

        assign_document_profile(db, job.document, profile, source="extraction")
        job.status = "complete"
        job.seconds = seconds
        job.reader_seconds = reader_seconds
        job.model_seconds = model_seconds
        db.commit()


def start_job(ident: str, source: Path) -> None:
    executor.submit(process, ident, source)


class EmptyDocumentError(ValueError):
    pass


def read_document(source: Path) -> SourceDocument:
    document = extract_document(source, ocr_dpi=settings.ocr_dpi)
    if not any(page.lines for page in document.pages):
        raise EmptyDocumentError("The reader found no usable text in this file.")
    return document


def extract_file(
    source: Path, *, on_model_start: Callable[[], None] | None = None,
) -> tuple[CvProfile, float, float]:
    if source.suffix.lower() == ".pdf" and settings.extraction_model_provider != "vllm":
        try:
            return extract_pdf_profile(source, on_model_start=on_model_start)
        except InvalidVisionDocumentError as error:
            raise EmptyDocumentError(str(error)) from error

    started = time.monotonic()
    document = read_document(source)
    reader_seconds = time.monotonic() - started
    if on_model_start:
        on_model_start()
    started = time.monotonic()
    profile = extract_profile(document)
    return profile, reader_seconds, time.monotonic() - started


def suggest_profile(source: Path) -> CvProfile:
    profile, _, _ = extract_file(source)
    return profile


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
        profile, reader_seconds, inference_seconds = extract_file(
            source, on_model_start=lambda: update_job(ident, status="extracting"),
        )
        total_seconds = time.monotonic() - started_at

        logger.info(
            "Extraction complete: id=%s reader=%.3fs inference_and_postprocess=%.3fs total=%.3fs",
            ident, reader_seconds, inference_seconds, total_seconds,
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
