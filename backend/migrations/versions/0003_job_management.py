"""Add indexes and validation for job management.

Revision ID: 0003_job_management
Revises: 0002_candidate_management
"""
from typing import Sequence, Union

from alembic import op


revision: str = "0003_job_management"
down_revision: Union[str, Sequence[str], None] = "0002_candidate_management"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_index("ix_jobs_title", "jobs", ["title"])
    op.create_index("ix_jobs_department", "jobs", ["department"])
    op.create_index("ix_jobs_location", "jobs", ["location"])
    op.create_index("ix_jobs_employment_type", "jobs", ["employment_type"])
    op.create_index(
        "ix_job_requirements_requirement_type",
        "job_requirements",
        ["requirement_type"],
    )
    with op.batch_alter_table("job_requirements") as batch:
        batch.create_check_constraint(
            "ck_requirements_type",
            "requirement_type IN ('skill', 'work_experience', 'education', "
            "'language', 'certification', 'location', 'availability', 'custom')",
        )


def downgrade() -> None:
    with op.batch_alter_table("job_requirements") as batch:
        batch.drop_constraint("ck_requirements_type", type_="check")
    op.drop_index(
        "ix_job_requirements_requirement_type",
        table_name="job_requirements",
    )
    op.drop_index("ix_jobs_employment_type", table_name="jobs")
    op.drop_index("ix_jobs_location", table_name="jobs")
    op.drop_index("ix_jobs_department", table_name="jobs")
    op.drop_index("ix_jobs_title", table_name="jobs")
