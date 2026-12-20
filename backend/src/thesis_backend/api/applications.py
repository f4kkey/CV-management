from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from thesis_backend.database.session import get_db
from thesis_backend.models import Candidate, Job
from thesis_backend.schemas.domain import (
    ApplicationBulkOutcome,
    ApplicationBulkStageChange,
    ApplicationCreate,
    ApplicationHire,
    ApplicationOutcome,
    ApplicationPage,
    ApplicationRead,
    ApplicationReopen,
    ApplicationStageChange,
    ApplicationStageHistoryRead,
    ApplicationUpdate,
    DispositionReasonRead,
    JobApplicationBulkCreate,
    JobApplicationCreate,
    ManualJobApplicationCreate,
)
from thesis_backend.services import applications as application_service


router = APIRouter(prefix="/applications", tags=["applications"])
job_router = APIRouter(prefix="/jobs", tags=["applications"])
candidate_router = APIRouter(prefix="/candidates", tags=["applications"])
reason_router = APIRouter(prefix="/disposition-reasons", tags=["applications"])


def require_application(db: Session, application_id: str, *, lock: bool = False):
    try:
        return application_service.require_application(db, application_id, lock=lock)
    except application_service.ApplicationNotFoundError:
        raise HTTPException(404, "Application not found.")


def commit_or_error(db: Session, action):
    try:
        result = action()
        db.commit()
        return result
    except application_service.DuplicateApplicationError as error:
        db.rollback()
        raise HTTPException(409, detail={
            "code": "duplicate_application",
            "application_id": error.application_id,
            "message": str(error),
        }) from error
    except application_service.ExistingCandidateError as error:
        db.rollback()
        raise HTTPException(409, detail={
            "code": "existing_candidate",
            "candidate_ids": error.candidate_ids,
            "message": str(error),
        }) from error
    except application_service.ApplicationCvConflictError as error:
        db.rollback()
        raise HTTPException(409, detail={"code": "cv_changed", "message": str(error)}) from error
    except application_service.ApplicationConflictError as error:
        db.rollback()
        raise HTTPException(409, str(error))
    except application_service.ApplicationStorageError as error:
        db.rollback()
        raise HTTPException(503, str(error)) from error
    except ValueError as error:
        db.rollback()
        raise HTTPException(404, str(error))
    except IntegrityError:
        db.rollback()
        raise


def page_payload(items, total: int, page: int, page_size: int):
    return {
        "items": [application_service.application_payload(item) for item in items],
        "page": page,
        "page_size": page_size,
        "total": total,
    }


def list_for(
    db: Session,
    *,
    job_id: str | None = None,
    candidate_id: str | None = None,
    stage_id: str | None,
    status: str | None,
    q: str | None,
    source: str | None,
    sort: str,
    direction: str,
    page: int,
    page_size: int,
):
    items, total = application_service.list_applications(
        db,
        job_id=job_id,
        candidate_id=candidate_id,
        stage_id=stage_id,
        status=status,
        q=q,
        source=source,
        sort=sort,
        direction=direction,
        page=page,
        page_size=page_size,
    )
    return page_payload(items, total, page, page_size)


@router.get("", response_model=ApplicationPage)
def list_all_applications(
    job_id: str | None = None,
    stage_id: str | None = None,
    status: Literal["active", "hired", "rejected", "withdrawn"] | None = None,
    q: str | None = None,
    source: str | None = Query(default=None, max_length=100),
    sort: Literal["stage_changed_at", "applied_at", "stage", "status"] = "stage_changed_at",
    direction: Literal["asc", "desc"] = "desc",
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
):
    return list_for(
        db,
        job_id=job_id,
        stage_id=stage_id,
        status=status,
        q=q,
        source=source,
        sort=sort,
        direction=direction,
        page=page,
        page_size=page_size,
    )


@job_router.post("/{job_id}/applications/bulk-add", status_code=201)
def bulk_add_candidates(
    job_id: str, payload: JobApplicationBulkCreate, db: Session = Depends(get_db),
):
    return commit_or_error(
        db, lambda: application_service.bulk_create_applications(db, job_id, payload.candidates),
    )


@job_router.post("/{job_id}/applications/bulk-stage", response_model=dict[str, int])
def bulk_change_stage(
    job_id: str, payload: ApplicationBulkStageChange, db: Session = Depends(get_db),
):
    try:
        return commit_or_error(
            db,
            lambda: application_service.bulk_change_stage(
                db, job_id, payload.application_ids, payload.stage_id,
                payload.expected_stage_ids,
            ),
        )
    except application_service.ApplicationNotFoundError as error:
        db.rollback()
        raise HTTPException(404, "A selected application no longer exists.") from error


@job_router.post("/{job_id}/applications/bulk-outcome", response_model=dict[str, int])
def bulk_complete_applications(
    job_id: str, payload: ApplicationBulkOutcome, db: Session = Depends(get_db),
):
    try:
        return commit_or_error(
            db,
            lambda: application_service.bulk_complete_applications(
                db, job_id, payload.application_ids, payload.expected_stage_ids,
                payload.outcome, payload.reason_id,
            ),
        )
    except application_service.ApplicationNotFoundError as error:
        db.rollback()
        raise HTTPException(404, "A selected application no longer exists.") from error


@router.post("", response_model=ApplicationRead, status_code=201)
def create_application(payload: ApplicationCreate, db: Session = Depends(get_db)):
    try:
        application = commit_or_error(
            db, lambda: application_service.create_application(db, payload)
        )
    except IntegrityError as error:
        existing = application_service.existing_application_id(
            db, payload.candidate_id, payload.job_id
        )
        if existing is None:
            raise
        raise HTTPException(409, detail={
            "code": "duplicate_application",
            "application_id": existing,
            "message": "This candidate already has an application for this job.",
        }) from error
    return application_service.application_payload(
        require_application(db, application.id)
    )


@router.get("/{application_id}", response_model=ApplicationRead)
def get_application(application_id: str, db: Session = Depends(get_db)):
    return application_service.application_payload(require_application(db, application_id))


@router.patch("/{application_id}", response_model=ApplicationRead)
def update_application(
    application_id: str,
    payload: ApplicationUpdate,
    db: Session = Depends(get_db),
):
    application = require_application(db, application_id, lock=True)
    commit_or_error(
        db,
        lambda: application_service.update_application(db, application, payload),
    )
    return application_service.application_payload(require_application(db, application_id))


@router.post("/{application_id}/stage", response_model=ApplicationRead)
def change_stage(
    application_id: str,
    payload: ApplicationStageChange,
    db: Session = Depends(get_db),
):
    application = require_application(db, application_id, lock=True)
    commit_or_error(
        db,
        lambda: application_service.change_stage(
            db, application, payload.stage_id,
            expected_stage_id=payload.expected_stage_id, next_only=payload.next_only,
        ),
    )
    return application_service.application_payload(require_application(db, application_id))


def complete(
    application_id: str,
    outcome: str,
    reason_id: str | None,
    note: str | None,
    db: Session,
):
    application = require_application(db, application_id, lock=True)
    commit_or_error(
        db,
        lambda: application_service.complete_application(
            db, application, outcome, note, reason_id
        ),
    )
    return application_service.application_payload(require_application(db, application_id))


@router.post("/{application_id}/reject", response_model=ApplicationRead)
def reject_application(
    application_id: str,
    payload: ApplicationOutcome,
    db: Session = Depends(get_db),
):
    return complete(application_id, "rejected", payload.reason_id, payload.note, db)


@router.post("/{application_id}/withdraw", response_model=ApplicationRead)
def withdraw_application(
    application_id: str,
    payload: ApplicationOutcome,
    db: Session = Depends(get_db),
):
    return complete(application_id, "withdrawn", payload.reason_id, payload.note, db)


@router.post("/{application_id}/hire", response_model=ApplicationRead)
def hire_application(
    application_id: str,
    payload: ApplicationHire,
    db: Session = Depends(get_db),
):
    return complete(application_id, "hired", None, payload.note, db)


@router.post("/{application_id}/reopen", response_model=ApplicationRead)
def reopen_application(
    application_id: str,
    payload: ApplicationReopen,
    db: Session = Depends(get_db),
):
    application = require_application(db, application_id, lock=True)
    commit_or_error(
        db,
        lambda: application_service.reopen_application(
            db, application, payload.stage_id, payload.note
        ),
    )
    return application_service.application_payload(require_application(db, application_id))


@router.get(
    "/{application_id}/history", response_model=list[ApplicationStageHistoryRead]
)
def application_history(application_id: str, db: Session = Depends(get_db)):
    application = require_application(db, application_id)
    return [
        application_service.history_payload(item)
        for item in sorted(
            application.stage_history,
            key=lambda item: item.changed_at,
            reverse=True,
        )
    ]


@reason_router.get("", response_model=list[DispositionReasonRead])
def list_disposition_reasons(
    outcome: Literal["rejected", "withdrawn"] | None = None,
    db: Session = Depends(get_db),
):
    return [
        application_service.reason_payload(item)
        for item in application_service.list_reasons(db, outcome)
    ]


@job_router.get("/{job_id}/applications", response_model=ApplicationPage)
def list_job_applications(
    job_id: str,
    stage_id: str | None = None,
    status: Literal["active", "completed", "hired", "rejected", "withdrawn"] | None = None,
    q: str | None = None,
    source: str | None = Query(default=None, max_length=100),
    sort: Literal["stage_changed_at", "applied_at", "stage", "status"] = "stage_changed_at",
    direction: Literal["asc", "desc"] = "desc",
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
):
    if db.get(Job, job_id) is None:
        raise HTTPException(404, "Job not found.")
    return list_for(
        db,
        job_id=job_id,
        stage_id=stage_id,
        status=status,
        q=q,
        source=source,
        sort=sort,
        direction=direction,
        page=page,
        page_size=page_size,
    )


@job_router.post("/{job_id}/applications", response_model=ApplicationRead, status_code=201)
def create_job_application(
    job_id: str,
    payload: JobApplicationCreate | ManualJobApplicationCreate,
    db: Session = Depends(get_db),
):
    if isinstance(payload, ManualJobApplicationCreate):
        application = commit_or_error(
            db, lambda: application_service.create_manual_application(db, job_id, payload)
        )
        return application_service.application_payload(require_application(db, application.id))
    return create_application(
        ApplicationCreate(job_id=job_id, **payload.model_dump()), db
    )


@candidate_router.get("/{candidate_id}/applications", response_model=ApplicationPage)
def list_candidate_applications(
    candidate_id: str,
    job_id: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
):
    if db.get(Candidate, candidate_id) is None:
        raise HTTPException(404, "Candidate not found.")
    return list_for(
        db,
        candidate_id=candidate_id,
        job_id=job_id,
        stage_id=None,
        status=None,
        q=None,
        source=None,
        sort="stage_changed_at",
        direction="desc",
        page=page,
        page_size=page_size,
    )
