"""Add application CV selection and stage history.

Revision ID: 0004_application_management
Revises: 0003_job_management
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0004_application_management"
down_revision: Union[str, Sequence[str], None] = "0003_job_management"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("applications") as batch:
        batch.add_column(sa.Column("cv_document_id", sa.String(32)))
        batch.add_column(sa.Column("applied_at", sa.DateTime(timezone=True)))
        batch.add_column(sa.Column("stage_changed_at", sa.DateTime(timezone=True)))
        batch.create_foreign_key(
            "fk_applications_cv_document_id",
            "cv_documents",
            ["cv_document_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch.create_check_constraint(
            "ck_applications_manual_priority",
            "manual_priority IS NULL OR manual_priority BETWEEN 1 AND 5",
        )

    op.execute(
        "UPDATE applications SET applied_at = created_at, "
        "stage_changed_at = updated_at"
    )
    with op.batch_alter_table("applications") as batch:
        batch.alter_column("applied_at", existing_type=sa.DateTime(timezone=True), nullable=False)
        batch.alter_column("stage_changed_at", existing_type=sa.DateTime(timezone=True), nullable=False)
    op.create_index("ix_applications_cv_document_id", "applications", ["cv_document_id"])

    op.create_table(
        "application_stage_history",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column(
            "application_id",
            sa.String(32),
            sa.ForeignKey("applications.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("from_stage", sa.String(20)),
        sa.Column("to_stage", sa.String(20), nullable=False),
        sa.Column("note", sa.Text()),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_application_stage_history_application_id",
        "application_stage_history",
        ["application_id"],
    )

    bind = op.get_bind()
    applications = sa.table(
        "applications",
        sa.column("id", sa.String),
        sa.column("stage", sa.String),
        sa.column("stage_changed_at", sa.DateTime(timezone=True)),
    )
    history = sa.table(
        "application_stage_history",
        sa.column("id", sa.String),
        sa.column("application_id", sa.String),
        sa.column("from_stage", sa.String),
        sa.column("to_stage", sa.String),
        sa.column("note", sa.Text),
        sa.column("changed_at", sa.DateTime(timezone=True)),
    )
    for row in bind.execute(sa.select(applications)).mappings():
        bind.execute(
            history.insert().values(
                id=row["id"],
                application_id=row["id"],
                from_stage=None,
                to_stage=row["stage"],
                note="Migrated application",
                changed_at=row["stage_changed_at"],
            )
        )


def downgrade() -> None:
    op.drop_table("application_stage_history")
    op.drop_index("ix_applications_cv_document_id", table_name="applications")
    with op.batch_alter_table("applications") as batch:
        batch.drop_constraint("ck_applications_manual_priority", type_="check")
        batch.drop_constraint("fk_applications_cv_document_id", type_="foreignkey")
        batch.drop_column("stage_changed_at")
        batch.drop_column("applied_at")
        batch.drop_column("cv_document_id")
