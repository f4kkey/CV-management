from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from thesis_backend.database.session import get_db
from thesis_backend.models import JobRequirement
from thesis_backend.schemas.domain import (
    JobCreate,
    JobPage,
    JobRead,
    JobRequirementCreate,
    JobRequirementRead,
    JobRequirementUpdate,
    JobStageCreate,
    JobStageOrder,
    JobStageRead,
    JobStageUpdate,
    JobUpdate,
    RequirementOrder,
)
from thesis_backend.services import jobs as job_service


router = APIRouter(prefix="/jobs", tags=["jobs"])


def require_job(db: Session, job_id: str):
    try:
        return job_service.require_job(db, job_id)
    except job_service.JobNotFoundError:
        raise HTTPException(404, "Job not found.")


def commit_or_error(db: Session, action):
    try:
        result = action()
        db.commit()
        return result
    except job_service.DuplicateRequirementError:
        db.rollback()
        raise HTTPException(409, "This job already has that requirement.")
    except job_service.DuplicateStageError:
        db.rollback()
        raise HTTPException(409, "This job already has a stage with that name.")
    except job_service.StageConflictError as error:
        db.rollback()
        raise HTTPException(409, str(error))
    except job_service.JobStateError as error:
        db.rollback()
        raise HTTPException(409, str(error))
    except ValueError as error:
        db.rollback()
        raise HTTPException(422, str(error))


def find_requirement(job, requirement_id: str):
    requirement = next((item for item in job.requirements if item.id == requirement_id), None)
    if requirement is None:
        raise HTTPException(404, "Requirement not found.")
    return requirement


def find_stage(job, stage_id: str):
    try:
        return job_service.require_stage(job, stage_id)
    except LookupError:
        raise HTTPException(404, "Stage not found.")


@router.get("", response_model=JobPage)
def list_jobs(
    q: str | None = None,
    status: Literal["draft", "open", "paused", "closed", "archived"] | None = None,
    department: str | None = None,
    location: str | None = None,
    employment_type: str | None = None,
    sort: Literal["updated_at", "created_at", "title", "status"] = "updated_at",
    direction: Literal["asc", "desc"] = "desc",
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
):
    items, total = job_service.list_jobs(
        db,
        q=q,
        status=status,
        department=department,
        location=location,
        employment_type=employment_type,
        sort=sort,
        direction=direction,
        page=page,
        page_size=page_size,
    )
    return {
        "items": [job_service.job_payload(item) for item in items],
        "page": page,
        "page_size": page_size,
        "total": total,
    }


@router.post("", response_model=JobRead, status_code=201)
def create_job(payload: JobCreate, db: Session = Depends(get_db)):
    job = job_service.create_job(db, payload)
    db.commit()
    return job_service.job_payload(require_job(db, job.id), detail=True)


@router.get("/{job_id}", response_model=JobRead)
def get_job(job_id: str, db: Session = Depends(get_db)):
    return job_service.job_payload(require_job(db, job_id), detail=True)


@router.get("/{job_id}/stages", response_model=list[JobStageRead])
def list_stages(job_id: str, db: Session = Depends(get_db)):
    job = require_job(db, job_id)
    return [
        job_service.stage_payload(job, stage)
        for stage in sorted(job.stages, key=lambda item: (item.position, item.id))
        if stage.active
    ]


@router.post("/{job_id}/stages", response_model=JobStageRead, status_code=201)
def create_stage(
    job_id: str,
    payload: JobStageCreate,
    db: Session = Depends(get_db),
):
    job = require_job(db, job_id)
    stage = commit_or_error(db, lambda: job_service.create_stage(db, job, payload))
    refreshed = require_job(db, job_id)
    return job_service.stage_payload(refreshed, find_stage(refreshed, stage.id))


@router.patch("/{job_id}/stages/{stage_id}", response_model=JobStageRead)
def update_stage(
    job_id: str,
    stage_id: str,
    payload: JobStageUpdate,
    db: Session = Depends(get_db),
):
    job = require_job(db, job_id)
    stage = find_stage(job, stage_id)
    commit_or_error(db, lambda: job_service.update_stage(db, job, stage, payload))
    refreshed = require_job(db, job_id)
    return job_service.stage_payload(refreshed, find_stage(refreshed, stage_id))


@router.put("/{job_id}/stages/order", response_model=list[JobStageRead])
def reorder_stages(
    job_id: str,
    payload: JobStageOrder,
    db: Session = Depends(get_db),
):
    job = require_job(db, job_id)
    commit_or_error(db, lambda: job_service.reorder_stages(job, payload.stage_ids))
    return list_stages(job_id, db)


@router.delete("/{job_id}/stages/{stage_id}", status_code=204)
def deactivate_stage(job_id: str, stage_id: str, db: Session = Depends(get_db)):
    job = require_job(db, job_id)
    stage = find_stage(job, stage_id)
    commit_or_error(db, lambda: job_service.deactivate_stage(db, job, stage))


@router.patch("/{job_id}", response_model=JobRead)
def update_job(job_id: str, payload: JobUpdate, db: Session = Depends(get_db)):
    job = require_job(db, job_id)
    commit_or_error(db, lambda: job_service.update_job(db, job, payload))
    return job_service.job_payload(require_job(db, job_id), detail=True)


def status_action(job_id: str, status: str, db: Session):
    job = require_job(db, job_id)
    commit_or_error(db, lambda: job_service.change_status(job, status))
    return job_service.job_payload(require_job(db, job_id), detail=True)


@router.post("/{job_id}/open", response_model=JobRead)
def open_job(job_id: str, db: Session = Depends(get_db)):
    return status_action(job_id, "open", db)


@router.post("/{job_id}/pause", response_model=JobRead)
def pause_job(job_id: str, db: Session = Depends(get_db)):
    return status_action(job_id, "paused", db)


@router.post("/{job_id}/close", response_model=JobRead)
def close_job(job_id: str, db: Session = Depends(get_db)):
    return status_action(job_id, "closed", db)


@router.post("/{job_id}/archive", response_model=JobRead)
def archive_job(job_id: str, db: Session = Depends(get_db)):
    job = require_job(db, job_id)
    commit_or_error(db, lambda: job_service.archive_job(job))
    return job_service.job_payload(require_job(db, job_id), detail=True)


@router.post("/{job_id}/restore", response_model=JobRead)
def restore_job(job_id: str, db: Session = Depends(get_db)):
    job = require_job(db, job_id)
    commit_or_error(db, lambda: job_service.restore_job(job))
    return job_service.job_payload(require_job(db, job_id), detail=True)


@router.post(
    "/{job_id}/requirements",
    response_model=JobRequirementRead,
    status_code=201,
)
def create_requirement(
    job_id: str,
    payload: JobRequirementCreate,
    db: Session = Depends(get_db),
):
    job = require_job(db, job_id)
    requirement = commit_or_error(
        db,
        lambda: job_service.create_requirement(db, job, payload),
    )
    refreshed = db.get(JobRequirement, requirement.id)
    data = job_service.requirement_payload(refreshed)
    data["normalized_weight"] = next(
        item["normalized_weight"]
        for item in job_service.job_payload(require_job(db, job_id), detail=True)["requirements"]
        if item["id"] == requirement.id
    )
    return data


@router.patch(
    "/{job_id}/requirements/{requirement_id}",
    response_model=JobRequirementRead,
)
def update_requirement(
    job_id: str,
    requirement_id: str,
    payload: JobRequirementUpdate,
    db: Session = Depends(get_db),
):
    job = require_job(db, job_id)
    requirement = find_requirement(job, requirement_id)
    commit_or_error(
        db,
        lambda: job_service.update_requirement(db, job, requirement, payload),
    )
    return next(
        item
        for item in job_service.job_payload(require_job(db, job_id), detail=True)["requirements"]
        if item["id"] == requirement_id
    )


@router.delete("/{job_id}/requirements/{requirement_id}", status_code=204)
def delete_requirement(
    job_id: str,
    requirement_id: str,
    db: Session = Depends(get_db),
):
    job = require_job(db, job_id)
    requirement = find_requirement(job, requirement_id)
    commit_or_error(
        db,
        lambda: job_service.delete_requirement(db, job, requirement),
    )


@router.put("/{job_id}/requirements/order", response_model=JobRead)
def reorder_requirements(
    job_id: str,
    payload: RequirementOrder,
    db: Session = Depends(get_db),
):
    job = require_job(db, job_id)
    commit_or_error(
        db,
        lambda: job_service.reorder_requirements(job, payload.requirement_ids),
    )
    return job_service.job_payload(require_job(db, job_id), detail=True)
