"""Record changes to the CV selected for an application."""

from alembic import op
import sqlalchemy as sa


revision = "0007_application_cv_history"
down_revision = "0006_job_pipeline_cleanup"
branch_labels = None
depends_on = None

EVENT_CONSTRAINT = "ck_application_history_event_type"
PREVIOUS_EVENTS = "'created', 'moved', 'rejected', 'withdrawn', 'hired', 'reopened'"


def upgrade() -> None:
    with op.batch_alter_table("application_stage_history") as batch:
        batch.drop_constraint(EVENT_CONSTRAINT, type_="check")
        batch.create_check_constraint(EVENT_CONSTRAINT, f"event_type IN ({PREVIOUS_EVENTS}, 'cv_changed')")
        batch.add_column(sa.Column("from_cv_document_id", sa.String(32)))
        batch.add_column(sa.Column("from_cv_filename", sa.String(255)))
        batch.add_column(sa.Column("to_cv_document_id", sa.String(32)))
        batch.add_column(sa.Column("to_cv_filename", sa.String(255)))


def downgrade() -> None:
    recorded_changes = op.get_bind().execute(sa.text(
        "SELECT 1 FROM application_stage_history WHERE event_type = 'cv_changed' LIMIT 1"
    )).first()
    if recorded_changes:
        raise RuntimeError("Downgrade would discard application CV history.")
    with op.batch_alter_table("application_stage_history") as batch:
        batch.drop_constraint(EVENT_CONSTRAINT, type_="check")
        batch.create_check_constraint(EVENT_CONSTRAINT, f"event_type IN ({PREVIOUS_EVENTS})")
        batch.drop_column("from_cv_document_id")
        batch.drop_column("from_cv_filename")
        batch.drop_column("to_cv_document_id")
        batch.drop_column("to_cv_filename")
