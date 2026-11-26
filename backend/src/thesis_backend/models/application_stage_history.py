from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from thesis_backend.database.session import Base
from thesis_backend.models.common import new_id, utc_now

if TYPE_CHECKING:
    from thesis_backend.models.application import Application


class ApplicationStageHistory(Base):
    __tablename__ = "application_stage_history"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ('created', 'moved', 'rejected', 'withdrawn', 'hired', 'reopened')",
            name="ck_application_history_event_type",
        ),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    application_id: Mapped[str] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), index=True
    )
    event_type: Mapped[str] = mapped_column(String(20))
    from_stage_id: Mapped[str | None] = mapped_column(
        ForeignKey("job_stages.id", ondelete="SET NULL")
    )
    to_stage_id: Mapped[str | None] = mapped_column(
        ForeignKey("job_stages.id", ondelete="SET NULL")
    )
    from_stage_name: Mapped[str | None] = mapped_column("from_stage", String(120))
    to_stage_name: Mapped[str] = mapped_column("to_stage", String(120))
    from_status: Mapped[str | None] = mapped_column(String(20))
    to_status: Mapped[str] = mapped_column(String(20))
    disposition_reason_id: Mapped[str | None] = mapped_column(
        ForeignKey("disposition_reasons.id", ondelete="SET NULL")
    )
    disposition_reason_name: Mapped[str | None] = mapped_column(String(120))
    note: Mapped[str | None] = mapped_column(Text)
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    application: Mapped["Application"] = relationship(back_populates="stage_history")
