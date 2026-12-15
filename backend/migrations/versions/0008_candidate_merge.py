"""Preserve the source candidate and both applications after a reviewed merge."""
from alembic import op
import sqlalchemy as sa


revision = "0008_candidate_merge"
down_revision = "0007_application_cv_history"
branch_labels = None
depends_on = None

CANDIDATE_STATE = (
    "(merged_into_id IS NULL AND merged_at IS NULL) OR "
    "(merged_into_id <> id AND merged_into_id IS NOT NULL "
    "AND merged_at IS NOT NULL AND archived_at IS NOT NULL)"
)
CURRENT_APPLICATION = sa.text("superseded_by_application_id IS NULL")


def upgrade() -> None:
    with op.batch_alter_table("candidates") as batch:
        batch.add_column(sa.Column("merged_into_id", sa.String(32)))
        batch.add_column(sa.Column("merged_at", sa.DateTime(timezone=True)))
        batch.create_foreign_key(
            "fk_candidates_merged_into", "candidates",
            ["merged_into_id"], ["id"], ondelete="RESTRICT",
        )
        batch.create_check_constraint("ck_candidates_merge_state", CANDIDATE_STATE)
    op.create_index("ix_candidates_merged_into_id", "candidates", ["merged_into_id"])
    with op.batch_alter_table("applications") as batch:
        batch.add_column(sa.Column("superseded_by_application_id", sa.String(32)))
        batch.create_foreign_key(
            "fk_applications_superseded_by", "applications",
            ["superseded_by_application_id"], ["id"], ondelete="RESTRICT",
        )
        batch.create_check_constraint(
            "ck_applications_not_self_superseded", "superseded_by_application_id <> id"
        )
        batch.drop_constraint("uq_application_candidate_job", type_="unique")
    op.create_index(
        "ix_applications_superseded_by_application_id", "applications",
        ["superseded_by_application_id"],
    )
    op.create_index(
        "uq_application_candidate_job", "applications", ["candidate_id", "job_id"],
        unique=True, postgresql_where=CURRENT_APPLICATION, sqlite_where=CURRENT_APPLICATION,
    )


def downgrade() -> None:
    if op.get_bind().execute(sa.text(
        "SELECT 1 FROM candidates WHERE merged_into_id IS NOT NULL LIMIT 1"
    )).first():
        raise RuntimeError("Downgrade would discard candidate merge history.")
    op.drop_index("uq_application_candidate_job", table_name="applications")
    op.drop_index("ix_applications_superseded_by_application_id", table_name="applications")
    with op.batch_alter_table("applications") as batch:
        batch.drop_constraint("ck_applications_not_self_superseded", type_="check")
        batch.drop_constraint("fk_applications_superseded_by", type_="foreignkey")
        batch.drop_column("superseded_by_application_id")
        batch.create_unique_constraint("uq_application_candidate_job", ["candidate_id", "job_id"])
    op.drop_index("ix_candidates_merged_into_id", table_name="candidates")
    with op.batch_alter_table("candidates") as batch:
        batch.drop_constraint("ck_candidates_merge_state", type_="check")
        batch.drop_constraint("fk_candidates_merged_into", type_="foreignkey")
        batch.drop_column("merged_at")
        batch.drop_column("merged_into_id")
