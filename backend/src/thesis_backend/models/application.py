from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from thesis_backend.database.session import Base
from thesis_backend.models.common import TimestampMixin, new_id, utc_now

if TYPE_CHECKING:
    from thesis_backend.models.application_stage_history import ApplicationStageHistory
    from thesis_backend.models.candidate import Candidate
    from thesis_backend.models.cv_document import CVDocument
    from thesis_backend.models.disposition_reason import DispositionReason
    from thesis_backend.models.job import Job
    from thesis_backend.models.job_stage import JobStage
    from thesis_backend.models.ranking_result import RankingResult


class Application(TimestampMixin, Base):
    __tablename__ = "applications"
    __table_args__ = (
        UniqueConstraint("candidate_id", "job_id", name="uq_application_candidate_job"),
        CheckConstraint(
            "status IN ('active', 'hired', 'rejected', 'withdrawn')",
            name="ck_applications_status",
        ),
        CheckConstraint(
            "manual_priority IS NULL OR manual_priority BETWEEN 1 AND 5",
            name="ck_applications_manual_priority",
        ),
        Index(
            "ix_applications_job_status_stage",
            "job_id",
            "status",
            "current_stage_id",
        ),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    candidate_id: Mapped[str] = mapped_column(
        ForeignKey("candidates.id", ondelete="RESTRICT"), index=True
    )
    job_id: Mapped[str] = mapped_column(
        ForeignKey("jobs.id", ondelete="RESTRICT"), index=True
    )
    cv_document_id: Mapped[str | None] = mapped_column(
        ForeignKey("cv_documents.id", ondelete="SET NULL"), index=True
    )
    current_stage_id: Mapped[str] = mapped_column(
        ForeignKey("job_stages.id", ondelete="RESTRICT"), index=True
    )
    status: Mapped[str] = mapped_column(String(20), default="active", index=True)
    disposition_reason_id: Mapped[str | None] = mapped_column(
        ForeignKey("disposition_reasons.id", ondelete="SET NULL"), index=True
    )
    source: Mapped[str | None] = mapped_column(String(100))
    manual_priority: Mapped[int | None]
    applied_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    stage_changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    status_changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    candidate: Mapped["Candidate"] = relationship(back_populates="applications")
    job: Mapped["Job"] = relationship(back_populates="applications")
    cv_document: Mapped["CVDocument | None"] = relationship(back_populates="applications")
    current_stage: Mapped["JobStage"] = relationship(back_populates="applications")
    disposition_reason: Mapped["DispositionReason | None"] = relationship(
        back_populates="applications"
    )
    stage_history: Mapped[list["ApplicationStageHistory"]] = relationship(
        back_populates="application",
        cascade="all, delete-orphan",
        order_by="ApplicationStageHistory.changed_at",
    )
    ranking_results: Mapped[list["RankingResult"]] = relationship(
        back_populates="application", cascade="all, delete-orphan"
    )
