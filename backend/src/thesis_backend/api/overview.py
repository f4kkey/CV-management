from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from thesis_backend.database.session import get_db
from thesis_backend.models import Application, CVDocument, Job, JobStage

router = APIRouter(prefix="/overview", tags=["overview"])


@router.get("")
def get_overview(db: Session = Depends(get_db)):
    count = func.count(Application.id)
    intake = db.execute(
        select(
            Job.id.label("job_id"),
            Job.title,
            JobStage.id.label("stage_id"),
            JobStage.name.label("stage_name"),
            count.label("count"),
        )
        .select_from(Application)
        .join(Job, Job.id == Application.job_id)
        .join(JobStage, JobStage.id == Application.current_stage_id)
        .where(
            Job.status == "open",
            Application.status == "active",
            JobStage.active.is_(True),
            JobStage.is_initial.is_(True),
        )
        .group_by(Job.id, Job.title, JobStage.id, JobStage.name)
        .order_by(Job.title, Job.id)
    ).mappings()
    identity_reviews = db.scalar(
        select(func.count(CVDocument.id))
        .where(CVDocument.candidate_match_status == "needs_review")
    ) or 0
    return {"intake": [dict(row) for row in intake], "identity_reviews": identity_reviews}
