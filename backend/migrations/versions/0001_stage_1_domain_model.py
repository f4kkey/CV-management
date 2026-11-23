"""Stage 1 recruitment domain model.

Revision ID: 0001_stage_1
Revises:
"""
from datetime import datetime, timezone
import json
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0001_stage_1"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    ]


def _create_domain_tables() -> None:
    op.create_table(
        "candidates",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("full_name", sa.String(255)),
        sa.Column("primary_email", sa.String(320)),
        sa.Column("primary_phone", sa.String(50)),
        sa.Column("location", sa.String(255)),
        sa.Column("current_position", sa.String(255)),
        sa.Column("total_experience", sa.Float()),
        sa.Column("profile", sa.JSON()),
        sa.Column("profile_source", sa.String(32)),
        sa.Column("archived_at", sa.DateTime(timezone=True)),
        *_timestamps(),
    )
    op.create_index("ix_candidates_primary_email", "candidates", ["primary_email"])
    op.create_index("ix_candidates_primary_phone", "candidates", ["primary_phone"])

    op.create_table(
        "cv_documents",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column(
            "candidate_id",
            sa.String(32),
            sa.ForeignKey("candidates.id", ondelete="SET NULL"),
        ),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("object_key", sa.String(500), nullable=False, unique=True),
        sa.Column("content_type", sa.String(100), nullable=False),
        sa.Column("file_size", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(64)),
        sa.Column("reader_object_key", sa.String(500)),
        sa.Column("profile", sa.JSON()),
        *_timestamps(),
    )
    op.create_index("ix_cv_documents_candidate_id", "cv_documents", ["candidate_id"])
    op.create_index("ix_cv_documents_sha256", "cv_documents", ["sha256"])

    op.create_table(
        "jobs",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("department", sa.String(255)),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("location", sa.String(255)),
        sa.Column("employment_type", sa.String(50)),
        sa.Column("minimum_experience", sa.Float()),
        sa.Column("maximum_experience", sa.Float()),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True)),
        *_timestamps(),
        sa.CheckConstraint(
            "status IN ('draft', 'open', 'paused', 'closed', 'archived')",
            name="ck_jobs_status",
        ),
        sa.CheckConstraint("length(trim(title)) > 0", name="ck_jobs_title_not_blank"),
    )
    op.create_index("ix_jobs_status", "jobs", ["status"])

    op.create_table(
        "job_requirements",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column(
            "job_id",
            sa.String(32),
            sa.ForeignKey("jobs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("requirement_type", sa.String(50), nullable=False),
        sa.Column("value", sa.JSON(), nullable=False),
        sa.Column("importance", sa.Integer(), nullable=False),
        sa.Column("required", sa.Boolean(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        *_timestamps(),
        sa.CheckConstraint(
            "importance BETWEEN 1 AND 5",
            name="ck_requirements_importance",
        ),
        sa.CheckConstraint("position >= 0", name="ck_requirements_position"),
    )
    op.create_index("ix_job_requirements_job_id", "job_requirements", ["job_id"])

    op.create_table(
        "applications",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column(
            "candidate_id",
            sa.String(32),
            sa.ForeignKey("candidates.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "job_id",
            sa.String(32),
            sa.ForeignKey("jobs.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("stage", sa.String(20), nullable=False),
        sa.Column("source", sa.String(100)),
        sa.Column("manual_priority", sa.Integer()),
        *_timestamps(),
        sa.UniqueConstraint(
            "candidate_id",
            "job_id",
            name="uq_application_candidate_job",
        ),
        sa.CheckConstraint(
            "stage IN ('new', 'screening', 'shortlisted', 'interview', "
            "'offered', 'hired', 'rejected', 'withdrawn')",
            name="ck_applications_stage",
        ),
    )
    op.create_index("ix_applications_candidate_id", "applications", ["candidate_id"])
    op.create_index("ix_applications_job_id", "applications", ["job_id"])
    op.create_index("ix_applications_stage", "applications", ["stage"])

    op.create_table(
        "ranking_results",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column(
            "application_id",
            sa.String(32),
            sa.ForeignKey("applications.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("method", sa.String(50), nullable=False),
        sa.Column("model_name", sa.String(255)),
        sa.Column("model_version", sa.String(255)),
        sa.Column("overall_score", sa.Float(), nullable=False),
        sa.Column("component_scores", sa.JSON(), nullable=False),
        sa.Column("matched_requirements", sa.JSON(), nullable=False),
        sa.Column("missing_requirements", sa.JSON(), nullable=False),
        sa.Column("evidence", sa.JSON(), nullable=False),
        *_timestamps(),
        sa.CheckConstraint(
            "overall_score BETWEEN 0 AND 100",
            name="ck_ranking_results_score",
        ),
    )
    op.create_index(
        "ix_ranking_results_application_id",
        "ranking_results",
        ["application_id"],
    )


def _create_extraction_table() -> None:
    op.create_table(
        "extraction_jobs",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column(
            "document_id",
            sa.String(32),
            sa.ForeignKey("cv_documents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("error", sa.Text()),
        sa.Column("seconds", sa.Float()),
        sa.Column("reader_seconds", sa.Float()),
        sa.Column("model_seconds", sa.Float()),
        sa.Column("model_name", sa.String(255)),
        sa.Column("model_version", sa.String(255)),
        *_timestamps(),
    )
    op.create_index("ix_extraction_jobs_document_id", "extraction_jobs", ["document_id"])
    op.create_index("ix_extraction_jobs_status", "extraction_jobs", ["status"])


def _upgrade_legacy_extractions() -> None:
    with op.batch_alter_table("extraction_jobs") as batch:
        batch.add_column(sa.Column("document_id", sa.String(32)))
        batch.add_column(sa.Column("reader_seconds", sa.Float()))
        batch.add_column(sa.Column("model_seconds", sa.Float()))
        batch.add_column(sa.Column("model_name", sa.String(255)))
        batch.add_column(sa.Column("model_version", sa.String(255)))
        batch.create_foreign_key(
            "fk_extraction_jobs_document_id",
            "cv_documents",
            ["document_id"],
            ["id"],
            ondelete="CASCADE",
        )
        batch.create_index("ix_extraction_jobs_document_id", ["document_id"])

    bind = op.get_bind()
    metadata = sa.MetaData()
    legacy = sa.Table("extraction_jobs", metadata, autoload_with=bind)
    candidates = sa.Table("candidates", metadata, autoload_with=bind)
    documents = sa.Table("cv_documents", metadata, autoload_with=bind)
    now = datetime.now(timezone.utc)

    for row in bind.execute(sa.select(legacy)).mappings():
        filename = row["filename"]
        suffix = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
        content_type = "application/pdf" if suffix == "pdf" else "text/plain"
        created_at = row.get("created_at") or now
        updated_at = row.get("updated_at") or created_at
        profile = row.get("profile")
        if isinstance(profile, str):
            profile = json.loads(profile)
        candidate_id = row["id"] if isinstance(profile, dict) else None
        if candidate_id:
            personal = profile.get("personal_information") or {}
            experiences = profile.get("work_experience") or []
            current = next(
                (item for item in experiences if item.get("is_current")),
                experiences[0] if experiences else {},
            )
            emails = personal.get("emails") or []
            phones = personal.get("phones") or []
            bind.execute(
                candidates.insert().values(
                    id=candidate_id,
                    full_name=personal.get("full_name"),
                    primary_email=emails[0] if emails else None,
                    primary_phone=phones[0] if phones else None,
                    location=personal.get("location"),
                    current_position=current.get("job_title"),
                    total_experience=None,
                    profile=profile,
                    profile_source="extraction",
                    archived_at=None,
                    created_at=created_at,
                    updated_at=updated_at,
                )
            )
        bind.execute(
            documents.insert().values(
                id=row["id"],
                candidate_id=candidate_id,
                filename=filename,
                object_key=row["object_key"],
                content_type=content_type,
                file_size=0,
                sha256=None,
                reader_object_key=None,
                profile=profile,
                created_at=created_at,
                updated_at=updated_at,
            )
        )
        bind.execute(
            legacy.update().where(legacy.c.id == row["id"]).values(document_id=row["id"])
        )

    with op.batch_alter_table("extraction_jobs") as batch:
        batch.alter_column("document_id", existing_type=sa.String(32), nullable=False)
        batch.drop_column("profile")
        batch.drop_column("object_key")
        batch.drop_column("filename")


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    legacy_extractions = "extraction_jobs" in inspector.get_table_names()
    _create_domain_tables()
    if legacy_extractions:
        _upgrade_legacy_extractions()
    else:
        _create_extraction_table()


def downgrade() -> None:
    bind = op.get_bind()
    metadata = sa.MetaData()
    jobs = sa.Table("extraction_jobs", metadata, autoload_with=bind)
    documents = sa.Table("cv_documents", metadata, autoload_with=bind)

    with op.batch_alter_table("extraction_jobs") as batch:
        batch.add_column(sa.Column("filename", sa.String(255)))
        batch.add_column(sa.Column("object_key", sa.String(500)))
        batch.add_column(sa.Column("profile", sa.JSON()))

    metadata = sa.MetaData()
    jobs = sa.Table("extraction_jobs", metadata, autoload_with=bind)
    documents = sa.Table("cv_documents", metadata, autoload_with=bind)
    for row in bind.execute(
        sa.select(jobs.c.id, jobs.c.document_id, documents.c.filename,
                  documents.c.object_key, documents.c.profile).join(
            documents, jobs.c.document_id == documents.c.id
        )
    ).mappings():
        bind.execute(
            jobs.update().where(jobs.c.id == row["id"]).values(
                filename=row["filename"],
                object_key=row["object_key"],
                profile=row["profile"],
            )
        )

    with op.batch_alter_table("extraction_jobs") as batch:
        batch.alter_column("filename", existing_type=sa.String(255), nullable=False)
        batch.alter_column("object_key", existing_type=sa.String(500), nullable=False)
        batch.drop_index("ix_extraction_jobs_document_id")
        batch.drop_column("model_version")
        batch.drop_column("model_name")
        batch.drop_column("model_seconds")
        batch.drop_column("reader_seconds")
        batch.drop_column("document_id")

    op.drop_table("ranking_results")
    op.drop_table("applications")
    op.drop_table("job_requirements")
    op.drop_table("jobs")
    op.drop_table("cv_documents")
    op.drop_table("candidates")

