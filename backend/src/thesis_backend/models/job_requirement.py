from typing import TYPE_CHECKING, Any

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, JSON, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from thesis_backend.database.session import Base
from thesis_backend.models.common import TimestampMixin, new_id

if TYPE_CHECKING:
    from thesis_backend.models.job import Job


class JobRequirement(TimestampMixin, Base):
    __tablename__ = "job_requirements"
    __table_args__ = (
        CheckConstraint(
            "requirement_type IN ('skill', 'work_experience', 'education', "
            "'language', 'certification', 'location', 'availability', 'custom')",
            name="ck_requirements_type",
        ),
        CheckConstraint("importance BETWEEN 1 AND 5", name="ck_requirements_importance"),
        CheckConstraint("position >= 0", name="ck_requirements_position"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    job_id: Mapped[str] = mapped_column(
        ForeignKey("jobs.id", ondelete="CASCADE"),
        index=True,
    )
    requirement_type: Mapped[str] = mapped_column(String(50), index=True)
    value: Mapped[dict[str, Any] | list[Any] | str | int | float | bool] = mapped_column(JSON)
    importance: Mapped[int] = mapped_column(default=3)
    required: Mapped[bool] = mapped_column(Boolean, default=False)
    position: Mapped[int] = mapped_column(default=0)

    job: Mapped["Job"] = relationship(back_populates="requirements")

