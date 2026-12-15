"""Remove candidate tags and profile merging."""
from alembic import op
import sqlalchemy as sa


revision = "0012_remove_candidate_features"
down_revision = "0011_history_actors"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        bind.execute(sa.text(
            "LOCK TABLE candidate_tags, candidates, applications IN ACCESS EXCLUSIVE MODE"
        ))
    checks = (
        ("SELECT 1 FROM candidate_tags LIMIT 1", "candidate tags"),
        (
            "SELECT 1 FROM candidates WHERE merged_into_id IS NOT NULL "
            "OR merged_at IS NOT NULL OR merged_by_id IS NOT NULL LIMIT 1",
            "candidate merge history",
        ),
        (
            "SELECT 1 FROM applications WHERE superseded_by_application_id IS NOT NULL LIMIT 1",
            "applications retained after a merge",
        ),
    )
    for statement, data in checks:
        if bind.execute(sa.text(statement)).first():
            raise RuntimeError(f"Migration would discard {data}.")

    op.drop_table("candidate_tags")
    op.drop_index("ix_candidates_merged_into_id", table_name="candidates")
    with op.batch_alter_table("candidates") as batch:
        batch.drop_constraint("ck_candidates_merge_state", type_="check")
        batch.drop_constraint("fk_candidates_merged_into", type_="foreignkey")
        batch.drop_constraint("fk_candidates_merged_by_id", type_="foreignkey")
        batch.drop_column("merged_into_id")
        batch.drop_column("merged_at")
        batch.drop_column("merged_by_id")

    op.drop_index("uq_application_candidate_job", table_name="applications")
    op.drop_index("ix_applications_superseded_by_application_id", table_name="applications")
    with op.batch_alter_table("applications") as batch:
        batch.drop_constraint("ck_applications_not_self_superseded", type_="check")
        batch.drop_constraint("fk_applications_superseded_by", type_="foreignkey")
        batch.drop_column("superseded_by_application_id")
        batch.create_unique_constraint("uq_application_candidate_job", ["candidate_id", "job_id"])


def downgrade() -> None:
    with op.batch_alter_table("applications") as batch:
        batch.drop_constraint("uq_application_candidate_job", type_="unique")
        batch.add_column(sa.Column("superseded_by_application_id", sa.String(32)))
        batch.create_foreign_key(
            "fk_applications_superseded_by", "applications",
            ["superseded_by_application_id"], ["id"], ondelete="RESTRICT",
        )
        batch.create_check_constraint(
            "ck_applications_not_self_superseded", "superseded_by_application_id <> id",
        )
    op.create_index(
        "ix_applications_superseded_by_application_id", "applications",
        ["superseded_by_application_id"],
    )
    current_application = sa.text("superseded_by_application_id IS NULL")
    op.create_index(
        "uq_application_candidate_job", "applications", ["candidate_id", "job_id"],
        unique=True, postgresql_where=current_application, sqlite_where=current_application,
    )

    with op.batch_alter_table("candidates") as batch:
        batch.add_column(sa.Column("merged_into_id", sa.String(32)))
        batch.add_column(sa.Column("merged_at", sa.DateTime(timezone=True)))
        batch.add_column(sa.Column("merged_by_id", sa.String(32)))
        batch.create_foreign_key(
            "fk_candidates_merged_into", "candidates", ["merged_into_id"], ["id"],
            ondelete="RESTRICT",
        )
        batch.create_foreign_key(
            "fk_candidates_merged_by_id", "users", ["merged_by_id"], ["id"], ondelete="RESTRICT",
        )
        batch.create_check_constraint(
            "ck_candidates_merge_state",
            "(merged_into_id IS NULL AND merged_at IS NULL) OR "
            "(merged_into_id <> id AND merged_into_id IS NOT NULL "
            "AND merged_at IS NOT NULL AND archived_at IS NOT NULL)",
        )
    op.create_index("ix_candidates_merged_into_id", "candidates", ["merged_into_id"])

    op.create_table(
        "candidate_tags",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column(
            "candidate_id", sa.String(32), sa.ForeignKey("candidates.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(50), nullable=False),
        sa.Column("normalized_name", sa.String(50), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("candidate_id", "normalized_name", name="uq_candidate_tag_normalized_name"),
    )
    op.create_index("ix_candidate_tags_candidate_id", "candidate_tags", ["candidate_id"])
