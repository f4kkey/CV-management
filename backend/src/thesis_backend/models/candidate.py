from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import DateTime, Float, JSON, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from thesis_backend.database.session import Base
from thesis_backend.models.common import TimestampMixin, new_id

if TYPE_CHECKING:
    from thesis_backend.models.application import Application
    from thesis_backend.models.candidate_note import CandidateNote
    from thesis_backend.models.candidate_profile_revision import CandidateProfileRevision
    from thesis_backend.models.candidate_tag import CandidateTag
    from thesis_backend.models.cv_document import CVDocument


class Candidate(TimestampMixin, Base):
    __tablename__ = "candidates"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    full_name: Mapped[str | None] = mapped_column(String(255))
    primary_email: Mapped[str | None] = mapped_column(String(320), index=True)
    primary_phone: Mapped[str | None] = mapped_column(String(50), index=True)
    location: Mapped[str | None] = mapped_column(String(255))
    current_position: Mapped[str | None] = mapped_column(String(255))
    total_experience: Mapped[float | None] = mapped_column(Float)
    profile: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    profile_source: Mapped[str | None] = mapped_column(String(32))
    profile_version: Mapped[int] = mapped_column(default=1)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    documents: Mapped[list["CVDocument"]] = relationship(back_populates="candidate")
    applications: Mapped[list["Application"]] = relationship(back_populates="candidate")
    profile_revisions: Mapped[list["CandidateProfileRevision"]] = relationship(
        back_populates="candidate",
        cascade="all, delete-orphan",
        order_by="CandidateProfileRevision.version",
    )
    notes: Mapped[list["CandidateNote"]] = relationship(
        back_populates="candidate",
        cascade="all, delete-orphan",
    )
    tags: Mapped[list["CandidateTag"]] = relationship(
        back_populates="candidate",
        cascade="all, delete-orphan",
    )

