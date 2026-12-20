"""Keep the text and required flag of each recruiting criterion."""

from alembic import op
import sqlalchemy as sa


revision = "0013_simplify_job_requirements"
down_revision = "0012_remove_candidate_features"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("job_requirements", sa.Column("label", sa.String(255)))
    op.add_column("job_requirements", sa.Column("description", sa.Text()))
    requirements = sa.table(
        "job_requirements",
        sa.column("id", sa.String),
        sa.column("value", sa.JSON),
        sa.column("label", sa.String),
        sa.column("description", sa.Text),
    )
    connection = op.get_bind()
    rows = connection.execute(sa.select(requirements.c.id, requirements.c.value)).all()
    for requirement_id, value in rows:
        if isinstance(value, dict):
            label = value.get("label")
            description = value.get("description")
        else:
            label = value
            description = None
        connection.execute(
            requirements.update().where(requirements.c.id == requirement_id).values(
                label=str(label)[:255] if label is not None and str(label).strip() else "Untitled requirement",
                description=str(description) if description is not None else "",
            )
        )
    with op.batch_alter_table("job_requirements") as batch:
        batch.alter_column("label", existing_type=sa.String(255), nullable=False)
        batch.alter_column("description", existing_type=sa.Text(), nullable=False)
        batch.drop_constraint("ck_requirements_importance", type_="check")
        batch.drop_column("importance")
        batch.drop_column("value")


def downgrade() -> None:
    op.add_column("job_requirements", sa.Column("value", sa.JSON()))
    op.add_column(
        "job_requirements",
        sa.Column("importance", sa.Integer(), nullable=False, server_default="3"),
    )
    requirements = sa.table(
        "job_requirements",
        sa.column("id", sa.String),
        sa.column("value", sa.JSON),
        sa.column("label", sa.String),
        sa.column("description", sa.Text),
    )
    connection = op.get_bind()
    for row in connection.execute(sa.select(requirements)).all():
        connection.execute(
            requirements.update().where(requirements.c.id == row.id).values(
                value={"label": row.label, "description": row.description}
            )
        )
    with op.batch_alter_table("job_requirements") as batch:
        batch.alter_column("value", existing_type=sa.JSON(), nullable=False)
        batch.alter_column("importance", existing_type=sa.Integer(), server_default=None)
        batch.create_check_constraint("ck_requirements_importance", "importance BETWEEN 1 AND 5")
        batch.drop_column("label")
        batch.drop_column("description")
