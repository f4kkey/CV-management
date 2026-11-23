from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from thesis_backend.database.session import Base
from thesis_backend.models.common import TimestampMixin, new_id

if TYPE_CHECKING:
    from thesis_backend.models.candidate import Candidate
    from thesis_backend.models.job import Job
    from thesis_backend.models.ranking_result import RankingResult


class Application(TimestampMixin, Base):
    __tablename__ = "applications"
    __table_args__ = (
        UniqueConstraint("candidate_id", "job_id", name="uq_application_candidate_job"),
        CheckConstraint(
            "stage IN ('new', 'screening', 'shortlisted', 'interview', "
            "'offered', 'hired', 'rejected', 'withdrawn')",
            name="ck_applications_stage",
        ),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    candidate_id: Mapped[str] = mapped_column(
        ForeignKey("candidates.id", ondelete="RESTRICT"),
        index=True,
    )
    job_id: Mapped[str] = mapped_column(
        ForeignKey("jobs.id", ondelete="RESTRICT"),
        index=True,
    )
    stage: Mapped[str] = mapped_column(String(20), default="new", index=True)
    source: Mapped[str | None] = mapped_column(String(100))
    manual_priority: Mapped[int | None]

    candidate: Mapped["Candidate"] = relationship(back_populates="applications")
    job: Mapped["Job"] = relationship(back_populates="applications")
    ranking_results: Mapped[list["RankingResult"]] = relationship(
        back_populates="application",
        cascade="all, delete-orphan",
    )

