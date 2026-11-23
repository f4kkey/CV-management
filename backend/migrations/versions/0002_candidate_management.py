"""Candidate management records and profile history.

Revision ID: 0002_candidate_management
Revises: 0001_stage_1
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0002_candidate_management"
down_revision: Union[str, Sequence[str], None] = "0001_stage_1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("candidates") as batch:
        batch.add_column(
            sa.Column(
                "profile_version",
                sa.Integer(),
                nullable=False,
                server_default="1",
            )
        )

    with op.batch_alter_table("cv_documents") as batch:
        batch.add_column(
            sa.Column(
                "candidate_match_status",
                sa.String(20),
                nullable=False,
                server_default="unassigned",
            )
        )
        batch.add_column(
            sa.Column(
                "candidate_match_ids",
                sa.JSON(),
                nullable=False,
                server_default="[]",
            )
        )
        batch.create_check_constraint(
            "ck_cv_documents_match_status",
            "candidate_match_status IN ('assigned', 'unassigned', 'needs_review')",
        )

    op.create_table(
        "candidate_profile_revisions",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column(
            "candidate_id",
            sa.String(32),
            sa.ForeignKey("candidates.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("source", sa.String(32), nullable=False),
        sa.Column(
            "source_document_id",
            sa.String(32),
            sa.ForeignKey("cv_documents.id", ondelete="SET NULL"),
        ),
        sa.Column("profile", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "candidate_id",
            "version",
            name="uq_candidate_profile_revision_version",
        ),
        sa.CheckConstraint(
            "version > 0",
            name="ck_candidate_profile_revision_version",
        ),
        sa.CheckConstraint(
            "source IN ('extraction', 'recruiter', 'manual', 'document_adoption')",
            name="ck_candidate_profile_revision_source",
        ),
    )
    op.create_index(
        "ix_candidate_profile_revisions_candidate_id",
        "candidate_profile_revisions",
        ["candidate_id"],
    )
    op.create_index(
        "ix_candidate_profile_revisions_source_document_id",
        "candidate_profile_revisions",
        ["source_document_id"],
    )

    op.create_table(
        "candidate_notes",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column(
            "candidate_id",
            sa.String(32),
            sa.ForeignKey("candidates.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "length(trim(body)) > 0",
            name="ck_candidate_notes_body",
        ),
    )
    op.create_index(
        "ix_candidate_notes_candidate_id",
        "candidate_notes",
        ["candidate_id"],
    )

    op.create_table(
        "candidate_tags",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column(
            "candidate_id",
            sa.String(32),
            sa.ForeignKey("candidates.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(50), nullable=False),
        sa.Column("normalized_name", sa.String(50), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "candidate_id",
            "normalized_name",
            name="uq_candidate_tag_normalized_name",
        ),
    )
    op.create_index(
        "ix_candidate_tags_candidate_id",
        "candidate_tags",
        ["candidate_id"],
    )

    bind = op.get_bind()
    metadata = sa.MetaData()
    candidates = sa.Table("candidates", metadata, autoload_with=bind)
    documents = sa.Table("cv_documents", metadata, autoload_with=bind)
    revisions = sa.Table(
        "candidate_profile_revisions",
        metadata,
        autoload_with=bind,
    )

    document_rows = bind.execute(
        sa.select(documents.c.id, documents.c.candidate_id, documents.c.created_at)
        .order_by(documents.c.created_at, documents.c.id)
    ).mappings()
    first_document_by_candidate: dict[str, str] = {}
    for document in document_rows:
        if document["candidate_id"]:
            first_document_by_candidate.setdefault(
                document["candidate_id"],
                document["id"],
            )

    for candidate in bind.execute(sa.select(candidates)).mappings():
        if candidate.get("profile") is None:
            continue
        source_document_id = first_document_by_candidate.get(candidate["id"])
        bind.execute(
            revisions.insert().values(
                id=candidate["id"],
                candidate_id=candidate["id"],
                version=1,
                source="extraction" if source_document_id else "manual",
                source_document_id=source_document_id,
                profile=candidate["profile"],
                created_at=candidate["created_at"],
            )
        )

    bind.execute(
        documents.update()
        .where(documents.c.candidate_id.is_not(None))
        .values(candidate_match_status="assigned")
    )

    with op.batch_alter_table("candidates") as batch:
        batch.alter_column(
            "profile_version",
            existing_type=sa.Integer(),
            server_default=None,
        )
    with op.batch_alter_table("cv_documents") as batch:
        batch.alter_column(
            "candidate_match_status",
            existing_type=sa.String(20),
            server_default=None,
        )
        batch.alter_column(
            "candidate_match_ids",
            existing_type=sa.JSON(),
            server_default=None,
        )


def downgrade() -> None:
    op.drop_table("candidate_tags")
    op.drop_table("candidate_notes")
    op.drop_table("candidate_profile_revisions")
    with op.batch_alter_table("cv_documents") as batch:
        batch.drop_constraint("ck_cv_documents_match_status", type_="check")
        batch.drop_column("candidate_match_ids")
        batch.drop_column("candidate_match_status")
    with op.batch_alter_table("candidates") as batch:
        batch.drop_column("profile_version")

