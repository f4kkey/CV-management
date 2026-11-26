from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from thesis_backend.database.session import Base
from thesis_backend.models.common import TimestampMixin, new_id

if TYPE_CHECKING:
    from thesis_backend.models.application import Application
    from thesis_backend.models.job import Job


class JobStage(TimestampMixin, Base):
    __tablename__ = "job_stages"
    __table_args__ = (
        UniqueConstraint("job_id", "normalized_name", name="uq_job_stage_name"),
        CheckConstraint("kind IN ('active', 'offer')", name="ck_job_stages_kind"),
        CheckConstraint("position >= 0", name="ck_job_stages_position"),
        CheckConstraint("length(trim(name)) > 0", name="ck_job_stages_name_not_blank"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    job_id: Mapped[str] = mapped_column(
        ForeignKey("jobs.id", ondelete="RESTRICT"),
        index=True,
    )
    name: Mapped[str] = mapped_column(String(120))
    normalized_name: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(20), default="active")
    position: Mapped[int] = mapped_column(default=0)
    is_initial: Mapped[bool] = mapped_column(Boolean, default=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True)

    job: Mapped["Job"] = relationship(back_populates="stages")
    applications: Mapped[list["Application"]] = relationship(
        back_populates="current_stage"
    )
