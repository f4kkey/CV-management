from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload
from minio.error import MinioException
from urllib3.exceptions import HTTPError

from thesis_backend.models import (
    Application,
    ApplicationStageHistory,
    Candidate,
    CVDocument,
    DispositionReason,
    Job,
    JobStage,
)
from thesis_backend.schemas.domain import (
    ApplicationCreate,
    ApplicationUpdate,
    JobApplicationCreate,
    ManualJobApplicationCreate,
)
from thesis_backend.services import candidates as candidate_service
from thesis_backend.services import object_storage
from thesis_backend.services.extraction import ACTIVE_STATUSES


TERMINAL_STATUSES = {"hired", "rejected", "withdrawn"}


class ApplicationNotFoundError(LookupError):
    pass


class ApplicationConflictError(RuntimeError):
    pass


class ApplicationCvConflictError(ApplicationConflictError):
    pass


class ApplicationStorageError(RuntimeError):
    pass


class ExistingCandidateError(ApplicationConflictError):
    def __init__(self, candidate_ids: list[str]):
        super().__init__("An existing candidate has this email or phone. Select the candidate before adding the application.")
        self.candidate_ids = candidate_ids


class DuplicateApplicationError(ApplicationConflictError):
    def __init__(self, application_id: str):
        super().__init__("This candidate already has an application for this job.")
        self.application_id = application_id


def query_options():
    return (
        selectinload(Application.candidate),
        selectinload(Application.job),
        selectinload(Application.cv_document),
        selectinload(Application.current_stage),
        selectinload(Application.disposition_reason),
        selectinload(Application.stage_history),
    )


def get_application(
    db: Session, application_id: str, *, lock: bool = False
) -> Application | None:
    statement = (
        select(Application)
        .where(Application.id == application_id)
        .options(*query_options())
    )
    if lock:
        statement = statement.with_for_update(of=Application)
    return db.scalar(statement)


def require_application(
    db: Session, application_id: str, *, lock: bool = False
) -> Application:
    application = get_application(db, application_id, lock=lock)
    if application is None:
        raise ApplicationNotFoundError(application_id)
    return application


def require_candidate(db: Session, candidate_id: str) -> Candidate:
    candidate = db.scalar(select(Candidate).where(Candidate.id == candidate_id).with_for_update())
    if candidate is None:
        raise ValueError("Candidate not found.")
    if candidate.archived_at is not None:
        raise ApplicationConflictError("Archived candidates cannot be added to jobs.")
    return candidate


def require_job(db: Session, job_id: str) -> Job:
    job = db.get(Job, job_id)
    if job is None:
        raise ValueError("Job not found.")
    return job


def require_open_job(db: Session, job_id: str) -> Job:
    job = require_job(db, job_id)
    if job.status != "open":
        raise ApplicationConflictError("Applications can only be added to open jobs.")
    return job


def ensure_processable(application: Application) -> None:
    if application.job.status not in {"open", "paused"}:
        raise ApplicationConflictError(
            "Applications can only be processed while the job is open or paused."
        )


def require_candidate_document(
    db: Session, candidate_id: str, document_id: str
) -> CVDocument:
    document = db.get(CVDocument, document_id)
    if document is None:
        raise ValueError("CV document not found.")
    if document.candidate_id != candidate_id:
        raise ApplicationConflictError("The selected CV does not belong to this candidate.")
    return document


def require_available_cv(document: CVDocument) -> None:
    latest = max(document.extraction_jobs, key=lambda job: job.created_at, default=None)
    if latest is not None and latest.status in ACTIVE_STATUSES:
        raise ApplicationConflictError("The selected CV is still being processed.")
    try:
        exists = object_storage.file_exists(document.object_key)
    except (MinioException, HTTPError) as error:
        raise ApplicationStorageError("Could not verify the original CV. Try again.") from error
    if not exists:
        raise ApplicationConflictError("The original file for this CV is missing.")


def require_stage(
    db: Session, application: Application, stage_id: str
) -> JobStage:
    stage = db.get(JobStage, stage_id)
    if stage is None:
        raise ValueError("Stage not found.")
    if stage.job_id != application.job_id:
        raise ApplicationConflictError("The selected stage belongs to another job.")
    if not stage.active:
        raise ApplicationConflictError("The selected stage is inactive.")
    return stage


def require_reason(
    db: Session, reason_id: str, outcome: str
) -> DispositionReason:
    reason = db.get(DispositionReason, reason_id)
    if reason is None:
        raise ValueError("Disposition reason not found.")
    if not reason.active or reason.outcome != outcome:
        raise ApplicationConflictError(
            f"The selected reason cannot be used for {outcome} applications."
        )
    return reason


def clean_note(note: str | None) -> str | None:
    return " ".join(note.split()) if note else None


def add_history(
    db: Session,
    application: Application,
    *,
    event_type: str,
    from_stage: JobStage | None,
    to_stage: JobStage,
    from_status: str | None,
    to_status: str,
    note: str | None,
    changed_at: datetime,
    reason: DispositionReason | None = None,
    from_cv: CVDocument | None = None,
    to_cv: CVDocument | None = None,
) -> None:
    actor_id = db.info.get("actor_id")
    db.add(
        ApplicationStageHistory(
            application=application,
            event_type=event_type,
            from_stage_id=from_stage.id if from_stage else None,
            to_stage_id=to_stage.id,
            from_stage_name=from_stage.name if from_stage else None,
            to_stage_name=to_stage.name,
            from_status=from_status,
            to_status=to_status,
            disposition_reason_id=reason.id if reason else None,
            disposition_reason_name=reason.name if reason else None,
            from_cv_document_id=from_cv.id if from_cv else None,
            from_cv_filename=from_cv.filename if from_cv else None,
            to_cv_document_id=to_cv.id if to_cv else None,
            to_cv_filename=to_cv.filename if to_cv else None,
            note=clean_note(note),
            changed_at=changed_at,
            actor_id=actor_id,
            actor_kind="user" if actor_id else "system",
        )
    )


def initial_stage(db: Session, job_id: str) -> JobStage:
    stage = db.scalar(
        select(JobStage).where(
            JobStage.job_id == job_id,
            JobStage.active.is_(True),
            JobStage.is_initial.is_(True),
        )
    )
    if stage is None:
        raise ApplicationConflictError("This job does not have an active initial stage.")
    return stage


def existing_application_id(db: Session, candidate_id: str, job_id: str) -> str | None:
    return db.scalar(
        select(Application.id).where(
            Application.candidate_id == candidate_id,
            Application.job_id == job_id,
        )
    )


def create_application(db: Session, payload: ApplicationCreate) -> Application:
    candidate = require_candidate(db, payload.candidate_id)
    duplicate = existing_application_id(db, payload.candidate_id, payload.job_id)
    if duplicate:
        raise DuplicateApplicationError(duplicate)
    job = require_open_job(db, payload.job_id)
    document = (
        require_candidate_document(db, candidate.id, payload.cv_document_id)
        if payload.cv_document_id else None
    )
    stage = initial_stage(db, job.id)
    now = datetime.now(timezone.utc)
    application = Application(
        candidate=candidate,
        job=job,
        cv_document=document,
        current_stage=stage,
        status="active",
        source=clean_note(payload.source),
        applied_at=now,
        stage_changed_at=now,
        status_changed_at=now,
    )
    db.add(application)
    db.flush()
    add_history(
        db,
        application,
        event_type="created",
        from_stage=None,
        to_stage=stage,
        from_status=None,
        to_status="active",
        note="Application created",
        changed_at=now,
    )
    db.flush()
    return application


def bulk_create_applications(
    db: Session, job_id: str, candidates: list[JobApplicationCreate]
) -> dict[str, int | str]:
    job = db.scalar(select(Job).where(Job.id == job_id).with_for_update(key_share=True))
    if job is None:
        raise ValueError("Job not found.")
    if job.status != "open":
        raise ApplicationConflictError("Applications can only be added to open jobs.")

    for item in sorted(candidates, key=lambda item: item.candidate_id):
        application = create_application(db, ApplicationCreate(job_id=job.id, **item.model_dump()))
        if application.cv_document is not None:
            require_available_cv(application.cv_document)

    return {"created_count": len(candidates), "stage_id": initial_stage(db, job.id).id}


def create_manual_application(
    db: Session, job_id: str, payload: ManualJobApplicationCreate
) -> Application:
    require_open_job(db, job_id)
    profile = {
        "personal_information": {
            "full_name": payload.full_name,
            "emails": [payload.email] if payload.email else [],
            "phones": [payload.phone] if payload.phone else [],
        },
    }
    matches = candidate_service.find_contact_matches(db, profile)
    if matches:
        raise ExistingCandidateError([candidate.id for candidate in matches])
    candidate = candidate_service.create_candidate(db, profile, source="recruiter")
    return create_application(
        db, ApplicationCreate(candidate_id=candidate.id, job_id=job_id, source=payload.source)
    )


def update_application(
    db: Session, application: Application, payload: ApplicationUpdate
) -> Application:
    fields = payload.model_fields_set
    if "cv_document_id" in fields:
        if application.cv_document_id != payload.expected_cv_document_id:
            raise ApplicationCvConflictError("The selected CV changed. Reload this application.")
        if application.cv_document_id != payload.cv_document_id:
            ensure_processable(application)
            if application.status != "active":
                raise ApplicationConflictError("Reopen this application before changing its CV.")
            document = require_candidate_document(
                db, application.candidate_id, payload.cv_document_id
            )
            require_available_cv(document)
            add_history(
                db,
                application,
                event_type="cv_changed",
                from_stage=application.current_stage,
                to_stage=application.current_stage,
                from_status=application.status,
                to_status=application.status,
                note=None,
                changed_at=datetime.now(timezone.utc),
                from_cv=application.cv_document,
                to_cv=document,
            )
            application.cv_document = document
    if "source" in fields:
        application.source = clean_note(payload.source)
    db.flush()
    return application


def selected_active_applications(
    db: Session, job_id: str, application_ids: list[str], expected_stage_ids: dict[str, str],
) -> list[Application]:
    job = require_job(db, job_id)
    if job.status not in {"open", "paused"}:
        raise ApplicationConflictError("Open or pause this job before processing applications.")
    applications = db.scalars(
        select(Application)
        .where(Application.id.in_(application_ids))
        .order_by(Application.id)
        .with_for_update(of=Application)
        .options(*query_options())
        .execution_options(populate_existing=True)
    ).all()
    if len(applications) != len(application_ids):
        raise ApplicationNotFoundError("A selected application no longer exists.")
    for application in applications:
        if application.job_id != job_id:
            raise ApplicationConflictError("Select applications from this job only.")
        if application.status != "active":
            raise ApplicationConflictError("Reopen completed applications before moving them.")
        if application.current_stage_id != expected_stage_ids[application.id]:
            raise ApplicationConflictError("An application has moved. Refresh and select it again.")
    return applications


def bulk_change_stage(
    db: Session, job_id: str, application_ids: list[str], stage_id: str,
    expected_stage_ids: dict[str, str],
) -> dict[str, int]:
    applications = selected_active_applications(db, job_id, application_ids, expected_stage_ids)
    require_stage(db, applications[0], stage_id)
    updated = 0
    for application in applications:
        if application.current_stage_id != stage_id:
            change_stage(db, application, stage_id)
            updated += 1
    return {"updated_count": updated, "unchanged_count": len(applications) - updated}


def change_stage(
    db: Session,
    application: Application,
    stage_id: str,
    *,
    expected_stage_id: str | None = None,
    next_only: bool = False,
) -> Application:
    ensure_processable(application)
    if application.status != "active":
        raise ApplicationConflictError(
            "Reopen this terminal application before changing its stage."
        )
    stage = require_stage(db, application, stage_id)
    if expected_stage_id is not None and application.current_stage_id != expected_stage_id:
        raise ApplicationConflictError("This application has moved. Review its current step before continuing.")
    if next_only:
        from thesis_backend.services.jobs import active_stages

        stages = active_stages(application.job)
        transitions = {current.id: following.id for current, following in zip(stages, stages[1:])}
        if expected_stage_id is None or transitions.get(application.current_stage_id) != stage.id:
            raise ApplicationConflictError("The next step has changed. Refresh the pipeline and try again.")
    if application.current_stage_id == stage.id:
        return application
    now = datetime.now(timezone.utc)
    previous = application.current_stage
    application.current_stage = stage
    application.stage_changed_at = now
    add_history(
        db,
        application,
        event_type="moved",
        from_stage=previous,
        to_stage=stage,
        from_status="active",
        to_status="active",
        note=None,
        changed_at=now,
    )
    db.flush()
    return application


def complete_application(
    db: Session,
    application: Application,
    outcome: str,
    note: str | None,
    reason_id: str | None = None,
) -> Application:
    ensure_processable(application)
    if application.status != "active":
        raise ApplicationConflictError("Only active applications can be completed.")
    reason = None
    if outcome in {"rejected", "withdrawn"}:
        if not reason_id:
            raise ApplicationConflictError("Select a disposition reason.")
        reason = require_reason(db, reason_id, outcome)
    elif outcome == "hired":
        if application.current_stage.kind != "offer":
            raise ApplicationConflictError("Move the application to the offer stage first.")
    else:
        raise ValueError("Unsupported application outcome.")

    now = datetime.now(timezone.utc)
    application.status = outcome
    application.disposition_reason = reason
    application.status_changed_at = now
    add_history(
        db,
        application,
        event_type=outcome,
        from_stage=application.current_stage,
        to_stage=application.current_stage,
        from_status="active",
        to_status=outcome,
        reason=reason,
        note=note,
        changed_at=now,
    )
    db.flush()
    return application


def bulk_complete_applications(
    db: Session, job_id: str, application_ids: list[str], expected_stage_ids: dict[str, str],
    outcome: str, reason_id: str,
) -> dict[str, int]:
    applications = selected_active_applications(db, job_id, application_ids, expected_stage_ids)
    for application in applications:
        complete_application(db, application, outcome, None, reason_id)
    return {"updated_count": len(applications)}


def reopen_application(
    db: Session,
    application: Application,
    stage_id: str,
    note: str,
) -> Application:
    ensure_processable(application)
    if application.status not in TERMINAL_STATUSES:
        raise ApplicationConflictError("Only terminal applications need to be reopened.")
    stage = require_stage(db, application, stage_id)
    now = datetime.now(timezone.utc)
    previous_stage = application.current_stage
    previous_status = application.status
    previous_reason = application.disposition_reason
    application.current_stage = stage
    application.status = "active"
    application.disposition_reason = None
    application.stage_changed_at = now
    application.status_changed_at = now
    add_history(
        db,
        application,
        event_type="reopened",
        from_stage=previous_stage,
        to_stage=stage,
        from_status=previous_status,
        to_status="active",
        reason=previous_reason,
        note=note,
        changed_at=now,
    )
    db.flush()
    return application


def list_reasons(
    db: Session, outcome: str | None = None
) -> list[DispositionReason]:
    statement = select(DispositionReason).where(DispositionReason.active.is_(True))
    if outcome:
        statement = statement.where(DispositionReason.outcome == outcome)
    return list(
        db.scalars(statement.order_by(DispositionReason.outcome, DispositionReason.name))
    )


def list_applications(
    db: Session,
    *,
    job_id: str | None = None,
    candidate_id: str | None = None,
    stage_id: str | None = None,
    status: str | None = None,
    q: str | None = None,
    source: str | None = None,
    sort: str = "stage_changed_at",
    direction: str = "desc",
    page: int = 1,
    page_size: int = 25,
) -> tuple[list[Application], int]:
    conditions = []
    if job_id:
        conditions.append(Application.job_id == job_id)
    if candidate_id:
        conditions.append(Application.candidate_id == candidate_id)
    if stage_id:
        conditions.append(Application.current_stage_id == stage_id)
    if status == "completed":
        conditions.append(Application.status.in_(TERMINAL_STATUSES))
    elif status:
        conditions.append(Application.status == status)
    if source and source.strip():
        conditions.append(Application.source.ilike(f"%{' '.join(source.split())}%"))
    statement = select(Application)
    count_statement = select(func.count(Application.id))
    if q:
        pattern = f"%{' '.join(q.split())}%"
        statement = statement.join(Application.candidate)
        count_statement = count_statement.join(Application.candidate)
        conditions.append(
            or_(
                Candidate.full_name.ilike(pattern),
                Candidate.primary_email.ilike(pattern),
                Candidate.current_position.ilike(pattern),
            )
        )
    if sort == "stage":
        statement = statement.join(Application.current_stage)
        order = JobStage.position
    else:
        order = {
            "stage_changed_at": Application.stage_changed_at,
            "applied_at": Application.applied_at,
            "status": Application.status,
        }[sort]
    order = order.asc() if direction == "asc" else order.desc()
    total = db.scalar(count_statement.where(*conditions)) or 0
    items = db.scalars(
        statement.where(*conditions)
        .options(*query_options())
        .order_by(order, Application.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return list(items), total


def stage_payload(stage: JobStage) -> dict[str, Any]:
    return {
        "id": stage.id,
        "name": stage.name,
        "kind": stage.kind,
        "position": stage.position,
        "is_initial": stage.is_initial,
    }


def reason_payload(reason: DispositionReason | None) -> dict[str, Any] | None:
    if reason is None:
        return None
    return {"id": reason.id, "name": reason.name, "outcome": reason.outcome}


def application_payload(application: Application) -> dict[str, Any]:
    document = application.cv_document
    return {
        "id": application.id,
        "candidate": {
            "id": application.candidate.id,
            "full_name": application.candidate.full_name,
            "primary_email": application.candidate.primary_email,
            "current_position": application.candidate.current_position,
            "location": application.candidate.location,
        },
        "job": {
            "id": application.job.id,
            "title": application.job.title,
            "status": application.job.status,
        },
        "cv_document": (
            {"id": document.id, "filename": document.filename} if document else None
        ),
        "current_stage": stage_payload(application.current_stage),
        "status": application.status,
        "disposition_reason": reason_payload(application.disposition_reason),
        "source": application.source,
        "applied_at": application.applied_at,
        "stage_changed_at": application.stage_changed_at,
        "status_changed_at": application.status_changed_at,
        "created_at": application.created_at,
        "updated_at": application.updated_at,
    }


def history_payload(item: ApplicationStageHistory) -> dict[str, Any]:
    return {
        "id": item.id,
        "application_id": item.application_id,
        "event_type": item.event_type,
        "from_stage_id": item.from_stage_id,
        "from_stage_name": item.from_stage_name,
        "to_stage_id": item.to_stage_id,
        "to_stage_name": item.to_stage_name,
        "from_status": item.from_status,
        "to_status": item.to_status,
        "disposition_reason_id": item.disposition_reason_id,
        "disposition_reason_name": item.disposition_reason_name,
        "from_cv_document_id": item.from_cv_document_id,
        "from_cv_filename": item.from_cv_filename,
        "to_cv_document_id": item.to_cv_document_id,
        "to_cv_filename": item.to_cv_filename,
        "note": item.note,
        "changed_at": item.changed_at,
        "actor": item.actor,
        "actor_kind": item.actor_kind,
    }
