from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from thesis_backend.database.session import Base
from thesis_backend.models.common import new_id, utc_now

if TYPE_CHECKING:
    from thesis_backend.models.candidate import Candidate


class CandidateTag(Base):
    __tablename__ = "candidate_tags"
    __table_args__ = (
        UniqueConstraint(
            "candidate_id",
            "normalized_name",
            name="uq_candidate_tag_normalized_name",
        ),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    candidate_id: Mapped[str] = mapped_column(
        ForeignKey("candidates.id", ondelete="CASCADE"),
        index=True,
    )
    name: Mapped[str] = mapped_column(String(50))
    normalized_name: Mapped[str] = mapped_column(String(50))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
    )

    candidate: Mapped["Candidate"] = relationship(back_populates="tags")

