from typing import TYPE_CHECKING, Any

from sqlalchemy import CheckConstraint, ForeignKey, JSON, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from thesis_backend.database.session import Base
from thesis_backend.models.common import TimestampMixin, new_id

if TYPE_CHECKING:
    from thesis_backend.models.application import Application
    from thesis_backend.models.candidate import Candidate
    from thesis_backend.models.extraction_job import ExtractionJob


class CVDocument(TimestampMixin, Base):
    __tablename__ = "cv_documents"
    __table_args__ = (
        CheckConstraint(
            "candidate_match_status IN ('assigned', 'unassigned', 'needs_review')",
            name="ck_cv_documents_match_status",
        ),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    candidate_id: Mapped[str | None] = mapped_column(
        ForeignKey("candidates.id", ondelete="SET NULL"),
        index=True,
    )
    filename: Mapped[str] = mapped_column(String(255))
    object_key: Mapped[str] = mapped_column(String(500), unique=True)
    content_type: Mapped[str] = mapped_column(String(100))
    file_size: Mapped[int] = mapped_column(default=0)
    sha256: Mapped[str | None] = mapped_column(String(64), index=True)
    reader_object_key: Mapped[str | None] = mapped_column(String(500))
    profile: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    candidate_match_status: Mapped[str] = mapped_column(String(20), default="unassigned")
    candidate_match_ids: Mapped[list[str]] = mapped_column(JSON, default=list)

    candidate: Mapped["Candidate | None"] = relationship(back_populates="documents")
    applications: Mapped[list["Application"]] = relationship(back_populates="cv_document")
    extraction_jobs: Mapped[list["ExtractionJob"]] = relationship(
        back_populates="document",
        cascade="all, delete-orphan",
    )

