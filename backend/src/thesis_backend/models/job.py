from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, Float, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from thesis_backend.database.session import Base
from thesis_backend.models.common import TimestampMixin, new_id

if TYPE_CHECKING:
    from thesis_backend.models.application import Application
    from thesis_backend.models.job_requirement import JobRequirement
    from thesis_backend.models.job_stage import JobStage


class Job(TimestampMixin, Base):
    __tablename__ = "jobs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'open', 'paused', 'closed', 'archived')",
            name="ck_jobs_status",
        ),
        CheckConstraint("length(trim(title)) > 0", name="ck_jobs_title_not_blank"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    title: Mapped[str] = mapped_column(String(255), index=True)
    department: Mapped[str | None] = mapped_column(String(255), index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    location: Mapped[str | None] = mapped_column(String(255), index=True)
    employment_type: Mapped[str | None] = mapped_column(String(50), index=True)
    minimum_experience: Mapped[float | None] = mapped_column(Float)
    maximum_experience: Mapped[float | None] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(20), default="draft", index=True)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    requirements: Mapped[list["JobRequirement"]] = relationship(
        back_populates="job",
        cascade="all, delete-orphan",
    )
    applications: Mapped[list["Application"]] = relationship(back_populates="job")
    stages: Mapped[list["JobStage"]] = relationship(
        back_populates="job",
        order_by="JobStage.position",
    )

