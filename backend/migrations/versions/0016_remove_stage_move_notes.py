"""Remove notes from stage moves while preserving application history."""

from alembic import op
import sqlalchemy as sa

revision = "0016_remove_stage_move_notes"
down_revision = "0015_drop_reader_object_key"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute("LOCK TABLE application_stage_history IN ACCESS EXCLUSIVE MODE")
    op.execute(sa.text("UPDATE application_stage_history SET note = NULL WHERE event_type = 'moved' AND note IS NOT NULL"))
    with op.batch_alter_table("application_stage_history") as batch:
        batch.create_check_constraint("ck_application_history_move_has_no_note", "event_type <> 'moved' OR note IS NULL")


def downgrade() -> None:
    with op.batch_alter_table("application_stage_history") as batch:
        batch.drop_constraint("ck_application_history_move_has_no_note", type_="check")
