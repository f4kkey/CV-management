from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from thesis_backend.api.extractions import queue_upload
from thesis_backend.api.originals import stream_original
from thesis_backend.database.session import get_db
from thesis_backend.models import CandidateNote, CVDocument
from thesis_backend.schemas.domain import (
    CandidateCreate,
    CandidateDetail,
    CandidateDocumentRead,
    CandidateNoteCreate,
    CandidateNoteRead,
    CandidatePage,
    CandidateProfileRevisionRead,
    CandidateProfileUpdate,
    DocumentAssignment,
)
from thesis_backend.services import candidates as candidate_service


router = APIRouter(prefix="/candidates", tags=["candidates"])
document_router = APIRouter(prefix="/documents", tags=["documents"])


def require_candidate(db: Session, candidate_id: str, *, edit: bool = False):
    candidate = candidate_service.get_candidate(db, candidate_id, lock=edit)
    if candidate is None:
        raise HTTPException(404, "Candidate not found.")
    return candidate


def document_data(document: CVDocument) -> dict:
    latest = max(
        document.extraction_jobs,
        key=lambda item: item.created_at,
        default=None,
    )
    return {
        "id": document.id,
        "candidate_id": document.candidate_id,
        "filename": document.filename,
        "content_type": document.content_type,
        "file_size": document.file_size,
        "sha256": document.sha256,
        "profile": document.profile,
        "candidate_match_status": document.candidate_match_status,
        "candidate_match_ids": document.candidate_match_ids,
        "created_at": document.created_at,
        "updated_at": document.updated_at,
        "source_url": f"/api/documents/{document.id}/original",
        "extraction_id": latest.id if latest else None,
        "extraction_status": latest.status if latest else None,
        "extraction_seconds": latest.seconds if latest else None,
    }


def detail_data(candidate) -> dict:
    return {
        "id": candidate.id,
        "full_name": candidate.full_name,
        "primary_email": candidate.primary_email,
        "primary_phone": candidate.primary_phone,
        "location": candidate.location,
        "current_position": candidate.current_position,
        "total_experience": candidate.total_experience,
        "profile": candidate.profile,
        "profile_source": candidate.profile_source,
        "profile_version": candidate.profile_version,
        "created_at": candidate.created_at,
        "updated_at": candidate.updated_at,
        "archived_at": candidate.archived_at,
        "documents": [document_data(item) for item in candidate.documents],
        "notes": sorted(candidate.notes, key=lambda item: item.created_at, reverse=True),
    }


@router.get("", response_model=CandidatePage)
def list_candidates(
    q: str | None = None,
    skill: str | None = None,
    location: str | None = None,
    archived: bool = False,
    job_id: str | None = None,
    stage_id: str | None = None,
    for_job_id: str | None = None,
    sort: Literal["updated_at", "created_at", "full_name", "current_position"] = "updated_at",
    direction: Literal["asc", "desc"] = "desc",
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
):
    if stage_id and not job_id:
        raise HTTPException(422, "Choose a job to filter by stage.")
    items, total = candidate_service.list_candidates(
        db,
        q=q,
        skill=skill,
        location=location,
        archived=archived,
        sort=sort,
        direction=direction,
        page=page,
        page_size=page_size,
        job_id=job_id,
        stage_id=stage_id,
        for_job_id=for_job_id,
    )
    return {
        "items": [candidate_service.candidate_summary(item, job_id or for_job_id) for item in items],
        "page": page,
        "page_size": page_size,
        "total": total,
    }


@router.post("", response_model=CandidateDetail, status_code=201)
def create_candidate(payload: CandidateCreate, db: Session = Depends(get_db)):
    candidate = candidate_service.create_candidate(db, payload.profile, source="manual")
    db.commit()
    return detail_data(require_candidate(db, candidate.id))


@router.get("/{candidate_id}", response_model=CandidateDetail)
def get_candidate(candidate_id: str, db: Session = Depends(get_db)):
    return detail_data(require_candidate(db, candidate_id))


@router.delete("/{candidate_id}", status_code=204)
def delete_candidate(candidate_id: str, db: Session = Depends(get_db)):
    candidate = require_candidate(db, candidate_id, edit=True)
    try:
        candidate_service.delete_candidate(db, candidate)
        db.commit()
    except candidate_service.CandidateHasApplicationsError:
        db.rollback()
        raise HTTPException(
            409,
            "Remove this candidate from all job applications before deleting.",
        )
    return Response(status_code=204)


@router.patch("/{candidate_id}/profile", response_model=CandidateDetail)
def update_candidate_profile(
    candidate_id: str,
    payload: CandidateProfileUpdate,
    db: Session = Depends(get_db),
):
    try:
        candidate_service.update_profile(
            db,
            candidate_id,
            payload.profile,
            payload.profile_version,
        )
        db.commit()
    except candidate_service.CandidateNotFoundError:
        raise HTTPException(404, "Candidate not found.")
    except candidate_service.ProfileVersionConflictError:
        db.rollback()
        raise HTTPException(
            409,
            "This candidate changed after you opened it. Reload before saving.",
        )
    return detail_data(require_candidate(db, candidate_id))


@router.post("/{candidate_id}/archive", response_model=CandidateDetail)
def archive_candidate(candidate_id: str, db: Session = Depends(get_db)):
    candidate = require_candidate(db, candidate_id, edit=True)
    candidate_service.archive_candidate(db, candidate)
    db.commit()
    return detail_data(require_candidate(db, candidate_id))


@router.post("/{candidate_id}/restore", response_model=CandidateDetail)
def restore_candidate(candidate_id: str, db: Session = Depends(get_db)):
    candidate = require_candidate(db, candidate_id, edit=True)
    candidate_service.restore_candidate(db, candidate)
    db.commit()
    return detail_data(require_candidate(db, candidate_id))


@router.get(
    "/{candidate_id}/revisions",
    response_model=list[CandidateProfileRevisionRead],
)
def list_revisions(candidate_id: str, db: Session = Depends(get_db)):
    candidate = require_candidate(db, candidate_id)
    return sorted(candidate.profile_revisions, key=lambda item: item.version, reverse=True)


@router.get("/{candidate_id}/notes", response_model=list[CandidateNoteRead])
def list_notes(candidate_id: str, db: Session = Depends(get_db)):
    return sorted(
        require_candidate(db, candidate_id).notes,
        key=lambda item: item.created_at,
        reverse=True,
    )


@router.post("/{candidate_id}/notes", response_model=CandidateNoteRead, status_code=201)
def create_note(
    candidate_id: str,
    payload: CandidateNoteCreate,
    db: Session = Depends(get_db),
):
    try:
        note = candidate_service.add_note(db, require_candidate(db, candidate_id, edit=True), payload.body)
    except ValueError as error:
        raise HTTPException(422, str(error))
    db.commit()
    db.refresh(note)
    return note


@router.patch("/{candidate_id}/notes/{note_id}", response_model=CandidateNoteRead)
def update_note(
    candidate_id: str,
    note_id: str,
    payload: CandidateNoteCreate,
    db: Session = Depends(get_db),
):
    require_candidate(db, candidate_id, edit=True)
    note = db.scalar(
        select(CandidateNote).where(
            CandidateNote.id == note_id,
            CandidateNote.candidate_id == candidate_id,
        )
    )
    if note is None:
        raise HTTPException(404, "Note not found.")
    note.body = candidate_service.normalize_spaces(payload.body)
    if not note.body:
        raise HTTPException(422, "A note cannot be empty.")
    note.updated_by_id = db.info.get("actor_id")
    db.commit()
    db.refresh(note)
    return note


@router.delete("/{candidate_id}/notes/{note_id}", status_code=204)
def delete_note(candidate_id: str, note_id: str, db: Session = Depends(get_db)):
    require_candidate(db, candidate_id, edit=True)
    note = db.scalar(
        select(CandidateNote).where(
            CandidateNote.id == note_id,
            CandidateNote.candidate_id == candidate_id,
        )
    )
    if note is None:
        raise HTTPException(404, "Note not found.")
    db.delete(note)
    db.commit()


@router.get(
    "/{candidate_id}/documents",
    response_model=list[CandidateDocumentRead],
)
def list_documents(candidate_id: str, db: Session = Depends(get_db)):
    return [document_data(item) for item in require_candidate(db, candidate_id).documents]


@router.post("/{candidate_id}/documents", status_code=202)
async def upload_document(
    candidate_id: str,
    file: UploadFile = File(),
    db: Session = Depends(get_db),
):
    require_candidate(db, candidate_id)
    return await queue_upload(file, candidate_id=candidate_id)


@router.post(
    "/{candidate_id}/documents/{document_id}/adopt-profile",
    response_model=CandidateDetail,
)
def adopt_document(
    candidate_id: str,
    document_id: str,
    db: Session = Depends(get_db),
):
    candidate = require_candidate(db, candidate_id, edit=True)
    document = db.scalar(select(CVDocument).where(CVDocument.id == document_id).with_for_update())
    if document is None:
        raise HTTPException(404, "Document not found.")
    try:
        candidate_service.adopt_document_profile(db, candidate, document)
        db.commit()
    except ValueError as error:
        db.rollback()
        raise HTTPException(409, str(error))
    return detail_data(require_candidate(db, candidate_id))


@document_router.get("/{document_id}/original")
def original_document(document_id: str, db: Session = Depends(get_db)):
    document = db.get(CVDocument, document_id)
    if document is None:
        raise HTTPException(404, "Document not found.")
    return stream_original(document.object_key, document.filename, document.content_type)


@document_router.post("/{document_id}/assign", response_model=CandidateDetail)
def assign_document(
    document_id: str,
    payload: DocumentAssignment,
    db: Session = Depends(get_db),
):
    candidate = require_candidate(db, payload.candidate_id, edit=True)
    if candidate.archived_at is not None:
        raise HTTPException(409, "Restore this candidate before assigning a CV.")
    document = db.scalar(select(CVDocument).where(CVDocument.id == document_id).with_for_update())
    if document is None:
        raise HTTPException(404, "Document not found.")
    if document.candidate_id not in {None, candidate.id}:
        raise HTTPException(409, "Document already belongs to another candidate.")
    document.candidate = candidate
    document.candidate_match_status = "assigned"
    document.candidate_match_ids = []
    db.commit()
    return detail_data(require_candidate(db, candidate.id))


@document_router.post("/{document_id}/confirm-new-candidate", response_model=CandidateDetail)
def confirm_new_candidate(document_id: str, db: Session = Depends(get_db)):
    document = db.scalar(select(CVDocument).where(CVDocument.id == document_id).with_for_update())
    if document is None:
        raise HTTPException(404, "Document not found.")
    if document.candidate_id is not None:
        raise HTTPException(409, "Document already belongs to a candidate.")
    if document.profile is None:
        raise HTTPException(409, "Document has no extracted profile.")
    candidate = candidate_service.create_candidate(
        db,
        document.profile,
        source="extraction",
        source_document_id=document.id,
    )
    document.candidate = candidate
    document.candidate_match_status = "assigned"
    document.candidate_match_ids = []
    db.commit()
    return detail_data(require_candidate(db, candidate.id))

