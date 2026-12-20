"""Remove the retired application priority field."""

from alembic import op
import sqlalchemy as sa

revision = "0014_remove_application_priority"
down_revision = "0013_simplify_job_requirements"
branch_labels = None
depends_on = None


def upgrade() -> None:
    connection = op.get_bind()
    if connection.dialect.name == "postgresql":
        connection.execute(sa.text("LOCK TABLE applications IN ACCESS EXCLUSIVE MODE"))
    if connection.scalar(sa.text("SELECT COUNT(manual_priority) FROM applications")):
        raise RuntimeError("Export existing application priorities before removing the field.")
    with op.batch_alter_table("applications") as batch:
        batch.drop_constraint("ck_applications_manual_priority", type_="check")
        batch.drop_column("manual_priority")


def downgrade() -> None:
    with op.batch_alter_table("applications") as batch:
        batch.add_column(sa.Column("manual_priority", sa.Integer(), nullable=True))
        batch.create_check_constraint(
            "ck_applications_manual_priority",
            "manual_priority IS NULL OR manual_priority BETWEEN 1 AND 5",
        )
