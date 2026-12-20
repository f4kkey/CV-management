from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from thesis_backend.api.auth import require_hiring_manager
from thesis_backend.api.originals import stream_original
from thesis_backend.database.session import get_db
from thesis_backend.models import Application, Candidate, CVDocument, Job, JobStage, User
from thesis_backend.models.auth import JobHiringManager

router = APIRouter(prefix="/review", tags=["hiring review"])


class AssignedJob(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    department: str | None
    location: str | None
    status: str


class ReviewStage(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    position: int
    active: bool
    application_count: int


class ReviewApplication(BaseModel):
    id: str
    candidate_name: str | None
    stage_id: str
    status: str
    cv_name: str | None
    cv_url: str | None


class ReviewPipeline(BaseModel):
    job: AssignedJob
    stages: list[ReviewStage]
    applications: list[ReviewApplication]
    page: int
    page_size: int
    total: int


def assigned_jobs(actor: User):
    return select(Job).join(JobHiringManager).where(JobHiringManager.user_id == actor.id)


def selected_cv():
    return and_(
        CVDocument.id == Application.cv_document_id,
        CVDocument.candidate_id == Application.candidate_id,
    )


@router.get("/jobs", response_model=list[AssignedJob])
def list_assigned_jobs(
    actor: User = Depends(require_hiring_manager), db: Session = Depends(get_db),
):
    return db.scalars(assigned_jobs(actor).order_by(Job.title, Job.id)).all()


@router.get("/jobs/{job_id}/pipeline", response_model=ReviewPipeline)
def view_pipeline(
    job_id: str, page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100),
    stage_id: str | None = None,
    status: Literal["active", "completed", "hired", "rejected", "withdrawn"] | None = None,
    actor: User = Depends(require_hiring_manager), db: Session = Depends(get_db),
):
    job = db.scalar(assigned_jobs(actor).where(Job.id == job_id))
    if job is None:
        raise HTTPException(404, "Job not found.")
    visible_applications = (
        select(Application.id, Candidate.full_name, Application.current_stage_id,
               Application.status, CVDocument.id.label("document_id"), CVDocument.filename)
        .join(JobHiringManager, JobHiringManager.job_id == Application.job_id)
        .join(Candidate, Candidate.id == Application.candidate_id)
        .outerjoin(CVDocument, selected_cv())
        .where(
            JobHiringManager.user_id == actor.id, Application.job_id == job_id,
        )
    )
    counts = dict(db.execute(select(Application.current_stage_id, func.count())
        .where(Application.job_id == job_id, Application.status == "active")
        .group_by(Application.current_stage_id)).all())
    if stage_id:
        visible_applications = visible_applications.where(Application.current_stage_id == stage_id)
    if status == "completed":
        visible_applications = visible_applications.where(Application.status != "active")
    elif status:
        visible_applications = visible_applications.where(Application.status == status)
    total = db.scalar(select(func.count()).select_from(visible_applications.subquery()))
    rows = db.execute(visible_applications.order_by(
        Application.stage_changed_at.desc(), Application.id,
    ).offset((page - 1) * page_size).limit(page_size)).all()
    stages = db.scalars(select(JobStage).join(
        JobHiringManager, JobHiringManager.job_id == JobStage.job_id,
    ).where(JobStage.job_id == job_id, JobHiringManager.user_id == actor.id)
      .order_by(JobStage.position, JobStage.id)).all()
    stages.sort(key=lambda stage: (0 if stage.is_initial else 2 if stage.kind == "offer" else 1,
                                  stage.position, stage.id))
    return {
        "job": job,
        "stages": [
            {"id": stage.id, "name": stage.name, "position": stage.position, "active": stage.active,
             "application_count": counts.get(stage.id, 0)}
            for stage in stages
        ],
        "page": page, "page_size": page_size, "total": total,
        "applications": [
            {
                "id": row.id, "candidate_name": row.full_name, "stage_id": row.current_stage_id,
                "status": row.status, "cv_name": row.filename,
                "cv_url": f"/api/review/applications/{row.id}/cv/{row.document_id}" if row.document_id else None,
            }
            for row in rows
        ],
    }


@router.get("/applications/{application_id}/cv/{document_id}", response_class=Response)
def download_selected_cv(
    application_id: str, document_id: str, actor: User = Depends(require_hiring_manager),
    db: Session = Depends(get_db),
):
    document = db.scalar(select(CVDocument).join(Application, selected_cv()).join(
        JobHiringManager, JobHiringManager.job_id == Application.job_id,
    ).where(
        JobHiringManager.user_id == actor.id, Application.id == application_id,
        CVDocument.id == document_id,
    ))
    if document is None:
        raise HTTPException(404, "CV not found.")
    return stream_original(document.object_key, document.filename, document.content_type)
