from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from thesis_backend.models import Job, JobRequirement, JobStage
from thesis_backend.schemas.domain import (
    JobCreate,
    JobRequirementCreate,
    JobStageCreate,
    JobStageUpdate,
    JobUpdate,
)


DEFAULT_STAGES = (
    ("Application Review", "active", True),
    ("Screening", "active", False),
    ("Shortlisted", "active", False),
    ("Interview", "active", False),
    ("Offer", "offer", False),
)


class JobNotFoundError(LookupError):
    pass


class JobStateError(RuntimeError):
    pass


class DuplicateRequirementError(RuntimeError):
    pass


class DuplicateStageError(RuntimeError):
    pass


class StageConflictError(RuntimeError):
    pass


def get_job(db: Session, job_id: str) -> Job | None:
    return db.scalar(
        select(Job)
        .where(Job.id == job_id)
        .options(
            selectinload(Job.requirements),
            selectinload(Job.applications),
            selectinload(Job.stages),
        )
    )


def require_job(db: Session, job_id: str) -> Job:
    job = get_job(db, job_id)
    if job is None:
        raise JobNotFoundError(job_id)
    return job


def ensure_editable(job: Job) -> None:
    if job.status == "archived":
        raise JobStateError("Restore the archived job before editing it.")


def create_job(db: Session, payload: JobCreate) -> Job:
    job = Job(**payload.model_dump(), status="draft")
    db.add(job)
    db.flush()
    for position, (name, kind, is_initial) in enumerate(DEFAULT_STAGES):
        db.add(
            JobStage(
                job=job,
                name=name,
                normalized_name=normalize_stage_name(name),
                kind=kind,
                position=position,
                is_initial=is_initial,
                active=True,
            )
        )
    db.flush()
    return job


def update_job(db: Session, job: Job, payload: JobUpdate) -> Job:
    ensure_editable(job)
    values = payload.model_dump(exclude_unset=True)
    for field, value in values.items():
        setattr(job, field, value)
    minimum = job.minimum_experience
    maximum = job.maximum_experience
    if minimum is not None and maximum is not None and maximum < minimum:
        raise ValueError("Maximum experience cannot be below minimum experience.")
    db.flush()
    return job


def list_jobs(
    db: Session,
    *,
    q: str | None,
    status: str | None,
    department: str | None,
    location: str | None,
    employment_type: str | None,
    sort: str,
    direction: str,
    page: int,
    page_size: int,
) -> tuple[list[Job], int]:
    conditions = []
    if status:
        conditions.append(Job.status == status)
    else:
        conditions.append(Job.status != "archived")
    if q:
        pattern = f"%{' '.join(q.split())}%"
        conditions.append(
            or_(
                Job.title.ilike(pattern),
                Job.department.ilike(pattern),
                Job.description.ilike(pattern),
                Job.location.ilike(pattern),
            )
        )
    if department:
        conditions.append(Job.department.ilike(f"%{' '.join(department.split())}%"))
    if location:
        conditions.append(Job.location.ilike(f"%{' '.join(location.split())}%"))
    if employment_type:
        conditions.append(Job.employment_type == employment_type)

    columns = {
        "updated_at": Job.updated_at,
        "created_at": Job.created_at,
        "title": Job.title,
        "status": Job.status,
    }
    order = columns[sort]
    order = order.asc() if direction == "asc" else order.desc()
    total = db.scalar(select(func.count(Job.id)).where(*conditions)) or 0
    items = db.scalars(
        select(Job)
        .where(*conditions)
        .options(
            selectinload(Job.requirements),
            selectinload(Job.applications),
            selectinload(Job.stages),
        )
        .order_by(order, Job.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return list(items), total


def requirement_payload(requirement: JobRequirement) -> dict[str, Any]:
    value = requirement.value if isinstance(requirement.value, dict) else {"label": str(requirement.value)}
    return {
        "id": requirement.id,
        "job_id": requirement.job_id,
        "category": requirement.requirement_type,
        "label": value.get("label", ""),
        "description": value.get("description", ""),
        "required": requirement.required,
        "weight": requirement.importance,
        "minimum_value": value.get("minimum_value"),
        "target_value": value.get("target_value"),
        "evidence_policy": value.get("evidence_policy", "profile"),
        "position": requirement.position,
        "created_at": requirement.created_at,
        "updated_at": requirement.updated_at,
    }


def job_payload(job: Job, *, detail: bool = False) -> dict[str, Any]:
    ordered = sorted(job.requirements, key=lambda item: (item.position, item.id))
    total_weight = sum(item.importance for item in ordered) or 1
    requirements = [
        {
            **requirement_payload(item),
            "normalized_weight": item.importance / total_weight,
        }
        for item in ordered
    ]
    active_applications = [item for item in job.applications if item.status == "active"]
    ordered_stages = sorted(
        (stage for stage in job.stages if stage.active),
        key=lambda item: (item.position, item.id),
    )
    result = {
        "id": job.id,
        "title": job.title,
        "department": job.department,
        "description": job.description,
        "location": job.location,
        "employment_type": job.employment_type,
        "minimum_experience": job.minimum_experience,
        "maximum_experience": job.maximum_experience,
        "status": job.status,
        "requirement_count": len(ordered),
        "application_count": len(job.applications),
        "active_application_count": len(active_applications),
        "hired_count": sum(item.status == "hired" for item in job.applications),
        "stage_counts": [
            {
                "id": stage.id,
                "name": stage.name,
                "count": sum(item.current_stage_id == stage.id for item in active_applications),
            }
            for stage in ordered_stages
        ],
        "created_at": job.created_at,
        "updated_at": job.updated_at,
        "archived_at": job.archived_at,
    }
    if detail:
        result["requirements"] = requirements
    return result


def normalize_stage_name(value: str) -> str:
    return " ".join(value.split()).casefold()


def active_stages(job: Job) -> list[JobStage]:
    return sorted(
        (stage for stage in job.stages if stage.active),
        key=lambda stage: (stage.position, stage.id),
    )


def stage_payload(job: Job, stage: JobStage) -> dict[str, Any]:
    return {
        "id": stage.id,
        "job_id": stage.job_id,
        "name": stage.name,
        "kind": stage.kind,
        "position": stage.position,
        "is_initial": stage.is_initial,
        "active": stage.active,
        "application_count": sum(
            item.current_stage_id == stage.id and item.status == "active"
            for item in job.applications
        ),
        "created_at": stage.created_at,
        "updated_at": stage.updated_at,
    }


def require_stage(job: Job, stage_id: str) -> JobStage:
    stage = next((item for item in job.stages if item.id == stage_id), None)
    if stage is None:
        raise LookupError("Stage not found.")
    return stage


def ensure_pipeline_editable(job: Job) -> None:
    if job.status not in {"draft", "open", "paused"}:
        raise JobStateError("Stages can only be edited for draft, open or paused jobs.")


def ensure_valid_pipeline(job: Job) -> None:
    stages = active_stages(job)
    if sum(stage.is_initial for stage in stages) != 1:
        raise JobStateError("The job needs exactly one active initial stage.")
    if sum(stage.kind == "offer" for stage in stages) != 1:
        raise JobStateError("The job needs exactly one active offer stage.")


def create_stage(db: Session, job: Job, payload: JobStageCreate) -> JobStage:
    ensure_pipeline_editable(job)
    normalized = normalize_stage_name(payload.name)
    if any(item.normalized_name == normalized for item in job.stages):
        raise DuplicateStageError(payload.name)
    if payload.kind == "offer" and any(
        item.active and item.kind == "offer" for item in job.stages
    ):
        raise StageConflictError("This job already has an offer stage.")
    stages = active_stages(job)
    stage = JobStage(
        job=job,
        name=" ".join(payload.name.split()),
        normalized_name=normalized,
        kind=payload.kind,
        position=len(stages),
        is_initial=False,
        active=True,
    )
    db.add(stage)
    db.flush()
    return stage


def update_stage(
    db: Session,
    job: Job,
    stage: JobStage,
    payload: JobStageUpdate,
) -> JobStage:
    ensure_pipeline_editable(job)
    if payload.name is not None:
        normalized = normalize_stage_name(payload.name)
        if any(
            item.id != stage.id and item.normalized_name == normalized
            for item in job.stages
        ):
            raise DuplicateStageError(payload.name)
        stage.name = " ".join(payload.name.split())
        stage.normalized_name = normalized
    db.flush()
    return stage


def reorder_stages(job: Job, stage_ids: list[str]) -> None:
    ensure_pipeline_editable(job)
    stages = active_stages(job)
    if len(stage_ids) != len(set(stage_ids)) or set(stage_ids) != {
        stage.id for stage in stages
    }:
        raise ValueError("Order must contain every active stage exactly once.")
    by_id = {stage.id: stage for stage in stages}
    for position, stage_id in enumerate(stage_ids):
        by_id[stage_id].position = position


def deactivate_stage(db: Session, job: Job, stage: JobStage) -> None:
    ensure_pipeline_editable(job)
    if stage.is_initial or stage.kind == "offer":
        raise StageConflictError("The initial and offer stages cannot be deactivated.")
    if any(
        item.current_stage_id == stage.id and item.status == "active"
        for item in job.applications
    ):
        raise StageConflictError("Move active applications before deactivating this stage.")
    stage.active = False
    remaining = [item for item in active_stages(job) if item.id != stage.id]
    for position, item in enumerate(remaining):
        item.position = position
    db.flush()


def requirement_value(payload: JobRequirementCreate) -> dict[str, Any]:
    return {
        "label": payload.label,
        "description": payload.description,
        "minimum_value": payload.minimum_value,
        "target_value": payload.target_value,
        "evidence_policy": payload.evidence_policy,
    }


def duplicate_requirement(
    job: Job,
    payload: JobRequirementCreate,
    exclude_id: str | None = None,
) -> bool:
    key = (payload.category, payload.label.casefold())
    return any(
        item.id != exclude_id
        and (item.requirement_type, requirement_payload(item)["label"].casefold()) == key
        for item in job.requirements
    )


def create_requirement(
    db: Session,
    job: Job,
    payload: JobRequirementCreate,
) -> JobRequirement:
    ensure_editable(job)
    if duplicate_requirement(job, payload):
        raise DuplicateRequirementError(payload.label)
    position = payload.position
    if not job.requirements and "position" not in payload.model_fields_set:
        position = 0
    elif "position" not in payload.model_fields_set:
        position = max(item.position for item in job.requirements) + 1
    requirement = JobRequirement(
        job=job,
        requirement_type=payload.category,
        value=requirement_value(payload),
        importance=payload.weight,
        required=payload.required,
        position=position,
    )
    db.add(requirement)
    db.flush()
    return requirement


def update_requirement(
    db: Session,
    job: Job,
    requirement: JobRequirement,
    payload: JobRequirementCreate,
) -> JobRequirement:
    ensure_editable(job)
    if duplicate_requirement(job, payload, requirement.id):
        raise DuplicateRequirementError(payload.label)
    requirement.requirement_type = payload.category
    requirement.value = requirement_value(payload)
    requirement.importance = payload.weight
    requirement.required = payload.required
    requirement.position = payload.position
    db.flush()
    return requirement


def delete_requirement(
    db: Session,
    job: Job,
    requirement: JobRequirement,
) -> None:
    ensure_editable(job)
    if job.status == "open" and len(job.requirements) == 1:
        raise JobStateError("An open job must keep at least one requirement.")
    db.delete(requirement)


def reorder_requirements(job: Job, requirement_ids: list[str]) -> None:
    ensure_editable(job)
    existing = {item.id: item for item in job.requirements}
    if set(existing) != set(requirement_ids):
        raise ValueError("Order must contain every requirement exactly once.")
    for position, requirement_id in enumerate(requirement_ids):
        existing[requirement_id].position = position


def change_status(job: Job, status: str) -> None:
    if status == "open" and not job.requirements:
        raise JobStateError("Add at least one requirement before opening the job.")
    if status == "open":
        ensure_valid_pipeline(job)
    if job.status == "archived" and status != "draft":
        raise JobStateError("Restore the job before changing its status.")
    job.status = status
    job.archived_at = None


def archive_job(job: Job) -> None:
    job.status = "archived"
    job.archived_at = datetime.now(timezone.utc)


def restore_job(job: Job) -> None:
    if job.status != "archived":
        raise JobStateError("Only archived jobs can be restored.")
    job.status = "draft"
    job.archived_at = None
