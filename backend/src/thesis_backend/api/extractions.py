import logging
import shutil
from pathlib import Path
from typing import Literal
from threading import BoundedSemaphore
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Form, HTTPException, Query, UploadFile
from fastapi.responses import Response
from pydantic import ValidationError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from thesis_backend.api.auth import require_recruitment_staff
from thesis_backend.api.originals import stream_original
from thesis_backend.database.session import get_db
from thesis_backend.models import User

from thesis_backend.services import object_storage
from thesis_backend.config import settings
from thesis_backend.schemas.extraction import CvProfile
from thesis_backend.services import extraction as extraction_service

router = APIRouter(
    prefix="/extractions",
    tags=["extractions"]
)

MAX_BYTES = 25 * 1024 * 1024
preview_slot = BoundedSemaphore(1)
logger = logging.getLogger(__name__)


@router.get("")
def list_jobs():
    return extraction_service.list_jobs()


@router.get("/library")
def list_library(
    q: str | None = None,
    status: Literal["needs_review", "failed", "processing"] | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
):
    return extraction_service.library_page(db, q, status, page, page_size)


@router.post("", status_code=202)
async def upload(file: UploadFile):
    return await queue_upload(file)


@router.post("/preview", response_model=CvProfile)
async def preview(file: UploadFile):
    if not preview_slot.acquire(blocking=False):
        await file.close()
        raise HTTPException(429, "AI is reading another CV. Try again shortly.")
    try:
        source, _ = await stage_file(file, uuid4().hex)
        try:
            return await run_in_threadpool(extraction_service.suggest_profile, source)
        except extraction_service.EmptyDocumentError as error:
            raise HTTPException(422, str(error)) from error
        except Exception as error:
            logger.exception("AI CV preview failed")
            raise HTTPException(502, "AI extraction failed. Try again or enter the details manually.") from error
        finally:
            shutil.rmtree(source.parent, ignore_errors=True)
    finally:
        preview_slot.release()


@router.post("/import", status_code=201)
async def import_cv(
    file: UploadFile,
    profile: str = Form(),
    candidate_id: str | None = Form(default=None),
    actor: User = Depends(require_recruitment_staff),
):
    try:
        details = CvProfile.model_validate_json(profile)
    except ValidationError as error:
        await file.close()
        raise HTTPException(422, "The CV details are invalid. Review the form and try again.") from error

    ident = uuid4().hex
    source, size = await stage_file(file, ident)
    try:
        return await persist_upload(
            file.filename, ident, source, size, candidate_id,
            profile=details.model_dump(mode="json"), actor_id=actor.id,
        )
    finally:
        shutil.rmtree(source.parent, ignore_errors=True)


async def queue_upload(file: UploadFile, candidate_id: str | None = None):
    ident = uuid4().hex
    source, size = await stage_file(file, ident)
    try:
        return await persist_upload(file.filename, ident, source, size, candidate_id)
    except BaseException:
        shutil.rmtree(source.parent, ignore_errors=True)
        raise


async def stage_file(file: UploadFile, ident: str) -> tuple[Path, int]:
    folder = settings.data_dir / ident
    try:
        suffix = Path(file.filename or "").suffix.lower()
        if suffix not in {".pdf", ".txt", ".md"}:
            raise HTTPException(415, "Choose a PDF, TXT or Markdown file.")
        folder.mkdir(parents=True)
        source = folder / f"original{suffix}"
        size = 0
        with source.open("wb") as handle:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_BYTES:
                    raise HTTPException(413, "Maximum file size is 25 MB.")
                handle.write(chunk)
        if not size:
            raise HTTPException(400, "The file is empty.")
        if suffix == ".pdf":
            with source.open("rb") as handle:
                if b"%PDF-" not in handle.read(1024):
                    raise HTTPException(400, "This file does not look like a PDF.")
        else:
            try:
                source.read_text(encoding="utf-8-sig")
            except UnicodeError as error:
                raise HTTPException(400, "Text files must use UTF-8 encoding.") from error
        return source, size
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    finally:
        await file.close()


async def persist_upload(
    filename: str,
    ident: str,
    source: Path,
    size: int,
    candidate_id: str | None,
    *,
    profile: dict | None = None,
    actor_id: str | None = None,
) -> dict:
    try:
        job = await run_in_threadpool(
            extraction_service.store_upload,
            ident=ident,
            filename=Path(filename).name,
            object_key=f"extractions/{ident}/{source.name}",
            content_type="application/pdf" if source.suffix == ".pdf" else "text/plain",
            file_size=size,
            source=source,
            candidate_id=candidate_id,
            profile=profile,
            actor_id=actor_id,
        )
    except extraction_service.DuplicateDocumentError as error:
        raise HTTPException(409, detail={
            "message": "This exact CV file has already been uploaded.",
            "document_id": error.document_id,
            "candidate_id": error.candidate_id,
        }) from error
    except object_storage.StorageUnavailableError as error:
        raise HTTPException(503, str(error)) from error
    except extraction_service.CandidateUnavailableError as error:
        raise HTTPException(409, "The candidate changed. Reload before uploading.") from error

    if job is None:
        raise HTTPException(429, "The extraction queue is full. Please try again shortly.")
    return job


@router.get("/{ident}")
def get_job(ident: str):
    try:
        UUID(ident)
    except ValueError:
        raise HTTPException(404, 'Extraction not found.')
    job = extraction_service.get_job(ident)

    if job is None:
        raise HTTPException(404, "Extraction not found.",)
    return job


@router.patch("/{ident}/profile")
def update_profile(ident: str, profile: CvProfile, actor: User = Depends(require_recruitment_staff)):
    try:
        UUID(ident)
    except ValueError:
        raise HTTPException(404, "Extraction not found.")

    job = extraction_service.get_job(ident)
    if job is None:
        raise HTTPException(404, "Extraction not found.")
    if job["status"] != "complete":
        raise HTTPException(409, "Only completed extractions can be edited.")

    try:
        return extraction_service.update_candidate_profile(
            ident,
            profile.model_dump(mode="json"),
            actor_id=actor.id,
        )
    except ValueError as error:
        raise HTTPException(409, str(error))


@router.delete("/{ident}", status_code=204)
def delete_job(ident: str):
    try:
        UUID(ident)
    except ValueError:
        raise HTTPException(404, "Extraction not found.")

    job = extraction_service.get_job(ident)
    if job is None:
        raise HTTPException(404, "Extraction not found.")
    if job["status"] in extraction_service.ACTIVE_STATUSES:
        raise HTTPException(409, "Wait for extraction to finish before deleting it.")
    if job.get("candidate_id") is not None:
        raise HTTPException(
            409,
            "This CV belongs to a candidate. Archive the candidate instead.",
        )

    object_key, _ = extraction_service.get_file_info(ident)
    object_storage.remove_file(object_key)
    extraction_service.remove_job(ident, delete_document=True)
    shutil.rmtree(settings.data_dir / ident, ignore_errors=True)
    return Response(status_code=204)


@router.get("/{ident}/original")
def original(ident: str):
    file_info = extraction_service.get_file_info(ident)

    if file_info is None:
        raise HTTPException(404, "Extraction not found.")

    object_key, filename = file_info
    media_type = (
        "application/pdf"
        if filename.lower().endswith(".pdf")
        else "text/plain"
    )

    return stream_original(object_key, filename, media_type)
