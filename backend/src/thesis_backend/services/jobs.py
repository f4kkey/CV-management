from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from thesis_backend.models import Job, JobRequirement
from thesis_backend.schemas.domain import (
    JobCreate,
    JobRequirementCreate,
    JobUpdate,
)


class JobNotFoundError(LookupError):
    pass


class JobStateError(RuntimeError):
    pass


class DuplicateRequirementError(RuntimeError):
    pass


def get_job(db: Session, job_id: str) -> Job | None:
    return db.scalar(
        select(Job)
        .where(Job.id == job_id)
        .options(selectinload(Job.requirements), selectinload(Job.applications))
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
        .options(selectinload(Job.requirements))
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
        "created_at": job.created_at,
        "updated_at": job.updated_at,
        "archived_at": job.archived_at,
    }
    if detail:
        result["requirements"] = requirements
    return result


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
