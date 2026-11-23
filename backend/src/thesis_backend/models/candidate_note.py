from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from thesis_backend.database.session import Base
from thesis_backend.models.common import TimestampMixin, new_id

if TYPE_CHECKING:
    from thesis_backend.models.candidate import Candidate


class CandidateNote(TimestampMixin, Base):
    __tablename__ = "candidate_notes"
    __table_args__ = (
        CheckConstraint("length(trim(body)) > 0", name="ck_candidate_notes_body"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    candidate_id: Mapped[str] = mapped_column(
        ForeignKey("candidates.id", ondelete="CASCADE"),
        index=True,
    )
    body: Mapped[str] = mapped_column(Text)

    candidate: Mapped["Candidate"] = relationship(back_populates="notes")

