"""Make the configurable job pipeline authoritative.

Revision ID: 0006_job_pipeline_cleanup
Revises: 0005_job_pipeline_additive
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0006_job_pipeline_cleanup"
down_revision: Union[str, Sequence[str], None] = "0005_job_pipeline_additive"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("applications") as batch:
        batch.alter_column("current_stage_id", existing_type=sa.String(32), nullable=False)
        batch.alter_column("status", existing_type=sa.String(20), nullable=False)
        batch.alter_column("status_changed_at", existing_type=sa.DateTime(timezone=True), nullable=False)
        batch.create_check_constraint(
            "ck_applications_status",
            "status IN ('active', 'hired', 'rejected', 'withdrawn')",
        )
        batch.drop_constraint("ck_applications_stage", type_="check")
        batch.drop_index("ix_applications_stage")
        batch.drop_column("stage")
    op.create_index(
        "ix_applications_job_status_stage",
        "applications",
        ["job_id", "status", "current_stage_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_applications_job_status_stage", table_name="applications")
    with op.batch_alter_table("applications") as batch:
        batch.add_column(sa.Column("stage", sa.String(20)))

    bind = op.get_bind()
    metadata = sa.MetaData()
    applications = sa.Table("applications", metadata, autoload_with=bind)
    stages = sa.Table("job_stages", metadata, autoload_with=bind)
    stage_codes = {
        "application review": "new",
        "screening": "screening",
        "shortlisted": "shortlisted",
        "interview": "interview",
        "offer": "offered",
    }
    rows = bind.execute(
        sa.select(
            applications.c.id,
            applications.c.status,
            stages.c.normalized_name,
        ).join(stages, applications.c.current_stage_id == stages.c.id)
    ).mappings()
    for row in rows:
        legacy = row["status"] if row["status"] != "active" else stage_codes.get(
            row["normalized_name"], "new"
        )
        bind.execute(
            applications.update().where(applications.c.id == row["id"]).values(stage=legacy)
        )

    with op.batch_alter_table("applications") as batch:
        batch.alter_column("stage", existing_type=sa.String(20), nullable=False)
        batch.create_check_constraint(
            "ck_applications_stage",
            "stage IN ('new', 'screening', 'shortlisted', 'interview', "
            "'offered', 'hired', 'rejected', 'withdrawn')",
        )
        batch.create_index("ix_applications_stage", ["stage"])
        batch.drop_constraint("ck_applications_status", type_="check")
