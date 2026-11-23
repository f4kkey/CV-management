from typing import TYPE_CHECKING, Any

from sqlalchemy import CheckConstraint, Float, ForeignKey, JSON, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from thesis_backend.database.session import Base
from thesis_backend.models.common import TimestampMixin, new_id

if TYPE_CHECKING:
    from thesis_backend.models.application import Application


class RankingResult(TimestampMixin, Base):
    __tablename__ = "ranking_results"
    __table_args__ = (
        CheckConstraint(
            "overall_score BETWEEN 0 AND 100",
            name="ck_ranking_results_score",
        ),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    application_id: Mapped[str] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"),
        index=True,
    )
    method: Mapped[str] = mapped_column(String(50))
    model_name: Mapped[str | None] = mapped_column(String(255))
    model_version: Mapped[str | None] = mapped_column(String(255))
    overall_score: Mapped[float] = mapped_column(Float)
    component_scores: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    matched_requirements: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    missing_requirements: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    evidence: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)

    application: Mapped["Application"] = relationship(back_populates="ranking_results")

