from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from thesis_backend.database.session import Base
from thesis_backend.models.common import TimestampMixin, new_id

if TYPE_CHECKING:
    from thesis_backend.models.application import Application


class DispositionReason(TimestampMixin, Base):
    __tablename__ = "disposition_reasons"
    __table_args__ = (
        UniqueConstraint("outcome", "normalized_name", name="uq_disposition_reason"),
        CheckConstraint(
            "outcome IN ('rejected', 'withdrawn')",
            name="ck_disposition_reasons_outcome",
        ),
        CheckConstraint(
            "length(trim(name)) > 0",
            name="ck_disposition_reasons_name_not_blank",
        ),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(120))
    normalized_name: Mapped[str] = mapped_column(String(120))
    outcome: Mapped[str] = mapped_column(String(20), index=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)

    applications: Mapped[list["Application"]] = relationship(
        back_populates="disposition_reason"
    )
