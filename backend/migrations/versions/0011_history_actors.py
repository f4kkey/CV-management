"""Record users who changed candidate records and applications."""
from alembic import op
import sqlalchemy as sa


revision = "0011_history_actors"
down_revision = "0010_job_hiring_managers"
branch_labels = None
depends_on = None

ACTOR_COLUMNS = {"candidate_profile_revisions":["actor_id"],"candidate_notes":["created_by_id","updated_by_id"],"application_stage_history":["actor_id"],"candidates":["merged_by_id"]}


def upgrade() -> None:
    for table, columns in ACTOR_COLUMNS.items():
        with op.batch_alter_table(table) as batch:
            for column in columns:
                batch.add_column(sa.Column(column, sa.String(32)))
                batch.create_foreign_key(f"fk_{table}_{column}", "users", [column], ["id"], ondelete="RESTRICT")
            if "actor_id" in columns:
                batch.add_column(sa.Column("actor_kind", sa.String(10), nullable=False, server_default="unknown"))
                batch.create_check_constraint(
                    f"ck_{table}_actor_kind",
                    "(actor_id IS NOT NULL AND actor_kind = 'user') OR "
                    "(actor_id IS NULL AND actor_kind IN ('system', 'unknown'))",
                )


def downgrade() -> None:
    bind = op.get_bind()
    for table, columns in ACTOR_COLUMNS.items():
        for column in columns:
            if bind.execute(sa.text(f"SELECT 1 FROM {table} WHERE {column} IS NOT NULL LIMIT 1")).first():
                raise RuntimeError("Downgrade would discard audit actors.")
        if "actor_id" in columns and bind.execute(sa.text(
            f"SELECT 1 FROM {table} WHERE actor_kind <> 'unknown' LIMIT 1"
        )).first():
            raise RuntimeError("Downgrade would discard audit attribution.")
    for table, columns in ACTOR_COLUMNS.items():
        with op.batch_alter_table(table) as batch:
            if "actor_id" in columns:
                batch.drop_constraint(f"ck_{table}_actor_kind", type_="check")
                batch.drop_column("actor_kind")
            for column in columns:
                batch.drop_constraint(f"fk_{table}_{column}", type_="foreignkey")
                batch.drop_column(column)
