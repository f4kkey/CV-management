from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, JSON, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from thesis_backend.database.session import Base
from thesis_backend.models.common import new_id, utc_now

if TYPE_CHECKING:
    from thesis_backend.models.auth import User
    from thesis_backend.models.candidate import Candidate
    from thesis_backend.models.cv_document import CVDocument


class CandidateProfileRevision(Base):
    __tablename__ = "candidate_profile_revisions"
    __table_args__ = (
        CheckConstraint(
            "(actor_id IS NOT NULL AND actor_kind = 'user') OR "
            "(actor_id IS NULL AND actor_kind IN ('system', 'unknown'))",
            name="ck_candidate_profile_revisions_actor_kind",
        ),
        UniqueConstraint(
            "candidate_id",
            "version",
            name="uq_candidate_profile_revision_version",
        ),
        CheckConstraint("version > 0", name="ck_candidate_profile_revision_version"),
        CheckConstraint(
            "source IN ('extraction', 'recruiter', 'manual', 'document_adoption')",
            name="ck_candidate_profile_revision_source",
        ),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    candidate_id: Mapped[str] = mapped_column(
        ForeignKey("candidates.id", ondelete="CASCADE"),
        index=True,
    )
    version: Mapped[int]
    source: Mapped[str] = mapped_column(String(32))
    source_document_id: Mapped[str | None] = mapped_column(
        ForeignKey("cv_documents.id", ondelete="SET NULL"),
        index=True,
    )
    profile: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
    )

    actor_kind: Mapped[str] = mapped_column(String(10), default="unknown", server_default="unknown")
    actor_id: Mapped[str | None] = mapped_column(
        ForeignKey("users.id", name="fk_candidate_profile_revisions_actor_id", ondelete="RESTRICT"),
    )
    actor: Mapped["User | None"] = relationship(foreign_keys=[actor_id], lazy="joined")

    candidate: Mapped["Candidate"] = relationship(back_populates="profile_revisions")
    source_document: Mapped["CVDocument | None"] = relationship()

