"""Remove the obsolete pointer to a persisted CV reader artifact."""

from alembic import op
import sqlalchemy as sa

revision = "0015_drop_reader_object_key"
down_revision = "0014_remove_application_priority"
branch_labels = None
depends_on = None


def upgrade() -> None:
    connection = op.get_bind()
    if connection.dialect.name == "postgresql":
        connection.execute(sa.text("LOCK TABLE cv_documents IN ACCESS EXCLUSIVE MODE"))

    if connection.scalar(sa.text(
        "SELECT EXISTS (SELECT 1 FROM cv_documents WHERE reader_object_key IS NOT NULL)"
    )):
        raise RuntimeError(
            "CV reader artifacts are still referenced. Preserve those references before removing the field."
        )

    with op.batch_alter_table("cv_documents") as batch:
        batch.drop_column("reader_object_key")


def downgrade() -> None:
    op.add_column("cv_documents", sa.Column("reader_object_key", sa.String(500), nullable=True))
