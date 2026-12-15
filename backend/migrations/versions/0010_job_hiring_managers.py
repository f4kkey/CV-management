"""Relate hiring managers to the jobs they can access."""
from alembic import op
import sqlalchemy as sa


revision = "0010_job_hiring_managers"
down_revision = "0009_authentication"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "job_hiring_managers",
        sa.Column("job_id", sa.String(32), primary_key=True),
        sa.Column("user_id", sa.String(32), primary_key=True),
        sa.ForeignKeyConstraint(
            ["job_id"], ["jobs.id"], name="fk_job_hiring_managers_job", ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_job_hiring_managers_user", ondelete="CASCADE",
        ),
    )
    op.create_index("ix_job_hiring_managers_user_id", "job_hiring_managers", ["user_id"])


def downgrade() -> None:
    if op.get_bind().execute(sa.text("SELECT 1 FROM job_hiring_managers LIMIT 1")).first():
        raise RuntimeError("Downgrade would discard hiring manager assignments.")
    op.drop_table("job_hiring_managers")
