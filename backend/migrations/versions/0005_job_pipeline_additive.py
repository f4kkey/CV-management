"""Add configurable job pipeline data alongside legacy stages.

Revision ID: 0005_job_pipeline_additive
Revises: 0004_application_management
"""
from datetime import datetime, timezone
from typing import Sequence, Union
from uuid import uuid4

from alembic import op
import sqlalchemy as sa


revision: str = "0005_job_pipeline_additive"
down_revision: Union[str, Sequence[str], None] = "0004_application_management"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


DEFAULT_STAGES = (
    ("new", "Application Review", "active", True),
    ("screening", "Screening", "active", False),
    ("shortlisted", "Shortlisted", "active", False),
    ("interview", "Interview", "active", False),
    ("offered", "Offer", "offer", False),
)
REASONS = (
    ("rej-qualifications", "Required qualifications not met", "rejected"),
    ("rej-experience", "Experience mismatch", "rejected"),
    ("rej-position-filled", "Position filled", "rejected"),
    ("rej-other", "Other", "rejected"),
    ("withdrew-personal", "Candidate withdrew", "withdrawn"),
    ("withdrew-accepted", "Accepted another offer", "withdrawn"),
    ("withdrew-no-response", "No longer responding", "withdrawn"),
    ("withdrew-other", "Other", "withdrawn"),
)


def _id() -> str:
    return uuid4().hex


def upgrade() -> None:
    op.create_table(
        "job_stages",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("job_id", sa.String(32), sa.ForeignKey("jobs.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("normalized_name", sa.String(120), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("is_initial", sa.Boolean(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("job_id", "normalized_name", name="uq_job_stage_name"),
        sa.CheckConstraint("kind IN ('active', 'offer')", name="ck_job_stages_kind"),
        sa.CheckConstraint("position >= 0", name="ck_job_stages_position"),
        sa.CheckConstraint("length(trim(name)) > 0", name="ck_job_stages_name_not_blank"),
    )
    op.create_index("ix_job_stages_job_id", "job_stages", ["job_id"])

    op.create_table(
        "disposition_reasons",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("normalized_name", sa.String(120), nullable=False),
        sa.Column("outcome", sa.String(20), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("outcome", "normalized_name", name="uq_disposition_reason"),
        sa.CheckConstraint("outcome IN ('rejected', 'withdrawn')", name="ck_disposition_reasons_outcome"),
        sa.CheckConstraint("length(trim(name)) > 0", name="ck_disposition_reasons_name_not_blank"),
    )
    op.create_index("ix_disposition_reasons_outcome", "disposition_reasons", ["outcome"])

    with op.batch_alter_table("applications") as batch:
        batch.add_column(sa.Column("current_stage_id", sa.String(32)))
        batch.add_column(sa.Column("status", sa.String(20)))
        batch.add_column(sa.Column("disposition_reason_id", sa.String(32)))
        batch.add_column(sa.Column("status_changed_at", sa.DateTime(timezone=True)))
        batch.create_foreign_key(
            "fk_applications_current_stage_id", "job_stages", ["current_stage_id"], ["id"], ondelete="RESTRICT"
        )
        batch.create_foreign_key(
            "fk_applications_disposition_reason_id", "disposition_reasons", ["disposition_reason_id"], ["id"], ondelete="SET NULL"
        )
    op.create_index("ix_applications_current_stage_id", "applications", ["current_stage_id"])
    op.create_index("ix_applications_status", "applications", ["status"])
    op.create_index("ix_applications_disposition_reason_id", "applications", ["disposition_reason_id"])

    with op.batch_alter_table("application_stage_history") as batch:
        batch.add_column(sa.Column("event_type", sa.String(20)))
        batch.add_column(sa.Column("from_stage_id", sa.String(32)))
        batch.add_column(sa.Column("to_stage_id", sa.String(32)))
        batch.add_column(sa.Column("from_status", sa.String(20)))
        batch.add_column(sa.Column("to_status", sa.String(20)))
        batch.add_column(sa.Column("disposition_reason_id", sa.String(32)))
        batch.add_column(sa.Column("disposition_reason_name", sa.String(120)))
        batch.create_foreign_key(
            "fk_history_from_stage_id", "job_stages", ["from_stage_id"], ["id"], ondelete="SET NULL"
        )
        batch.create_foreign_key(
            "fk_history_to_stage_id", "job_stages", ["to_stage_id"], ["id"], ondelete="SET NULL"
        )
        batch.create_foreign_key(
            "fk_history_disposition_reason_id", "disposition_reasons", ["disposition_reason_id"], ["id"], ondelete="SET NULL"
        )

    bind = op.get_bind()
    metadata = sa.MetaData()
    jobs = sa.Table("jobs", metadata, autoload_with=bind)
    stages = sa.Table("job_stages", metadata, autoload_with=bind)
    reasons = sa.Table("disposition_reasons", metadata, autoload_with=bind)
    applications = sa.Table("applications", metadata, autoload_with=bind)
    history = sa.Table("application_stage_history", metadata, autoload_with=bind)
    now = datetime.now(timezone.utc)

    for reason_id, name, outcome in REASONS:
        bind.execute(reasons.insert().values(
            id=reason_id,
            name=name,
            normalized_name=" ".join(name.split()).casefold(),
            outcome=outcome,
            active=True,
            created_at=now,
            updated_at=now,
        ))

    stage_ids: dict[tuple[str, str], str] = {}
    for job_id in bind.execute(sa.select(jobs.c.id)).scalars():
        for position, (legacy, name, kind, initial) in enumerate(DEFAULT_STAGES):
            stage_id = _id()
            stage_ids[(job_id, legacy)] = stage_id
            bind.execute(stages.insert().values(
                id=stage_id,
                job_id=job_id,
                name=name,
                normalized_name=name.casefold(),
                kind=kind,
                position=position,
                is_initial=initial,
                active=True,
                created_at=now,
                updated_at=now,
            ))

    history_by_application: dict[str, list[dict]] = {}
    for row in bind.execute(sa.select(history).order_by(history.c.changed_at)).mappings():
        history_by_application.setdefault(row["application_id"], []).append(dict(row))

    current_by_application: dict[str, tuple[str, str, str]] = {}
    active_codes = {item[0] for item in DEFAULT_STAGES}
    display_names = {item[0]: item[1] for item in DEFAULT_STAGES}
    terminal = {"hired", "rejected", "withdrawn"}
    for row in bind.execute(sa.select(applications)).mappings():
        legacy = row["stage"]
        status = legacy if legacy in terminal else "active"
        current_code = legacy
        if legacy in terminal:
            visited = []
            for item in history_by_application.get(row["id"], []):
                if item["from_stage"] in active_codes:
                    visited.append(item["from_stage"])
                if item["to_stage"] in active_codes:
                    visited.append(item["to_stage"])
            if "offered" in visited:
                current_code = "offered"
            elif "interview" in visited:
                current_code = "interview"
            else:
                current_code = visited[-1] if visited else "new"
        stage_id = stage_ids[(row["job_id"], current_code)]
        changed_at = row["stage_changed_at"] or row["updated_at"] or now
        bind.execute(
            applications.update().where(applications.c.id == row["id"]).values(
                current_stage_id=stage_id,
                status=status,
                status_changed_at=changed_at,
            )
        )
        current_by_application[row["id"]] = (stage_id, current_code, status)

    for application_id, rows in history_by_application.items():
        application = bind.execute(
            sa.select(applications.c.job_id).where(applications.c.id == application_id)
        ).mappings().one()
        current_stage_id, current_code, current_status = current_by_application[application_id]
        for row in rows:
            old_from = row["from_stage"]
            old_to = row["to_stage"]
            event_type = "created" if old_from is None else (
                old_to if old_to in terminal else "moved"
            )
            from_code = old_from if old_from in active_codes else current_code
            to_code = old_to if old_to in active_codes else current_code
            from_stage_id = stage_ids.get((application["job_id"], from_code)) if old_from else None
            to_stage_id = stage_ids.get((application["job_id"], to_code), current_stage_id)
            from_status = None if old_from is None else "active"
            to_status = old_to if old_to in terminal else "active"
            bind.execute(
                history.update().where(history.c.id == row["id"]).values(
                    event_type=event_type,
                    from_stage_id=from_stage_id,
                    to_stage_id=to_stage_id,
                    from_stage=display_names.get(from_code) if old_from else None,
                    to_stage=display_names[to_code],
                    from_status=from_status,
                    to_status=to_status,
                )
            )

    missing = bind.scalar(sa.select(sa.func.count()).select_from(applications).where(
        sa.or_(applications.c.current_stage_id.is_(None), applications.c.status.is_(None))
    ))
    if missing:
        raise RuntimeError(f"Pipeline backfill left {missing} applications incomplete")

    with op.batch_alter_table("application_stage_history") as batch:
        batch.alter_column("event_type", existing_type=sa.String(20), nullable=False)
        batch.alter_column("to_status", existing_type=sa.String(20), nullable=False)
        batch.create_check_constraint(
            "ck_application_history_event_type",
            "event_type IN ('created', 'moved', 'rejected', 'withdrawn', 'hired', 'reopened')",
        )


def downgrade() -> None:
    with op.batch_alter_table("application_stage_history") as batch:
        batch.drop_constraint("ck_application_history_event_type", type_="check")
        batch.drop_constraint("fk_history_disposition_reason_id", type_="foreignkey")
        batch.drop_constraint("fk_history_to_stage_id", type_="foreignkey")
        batch.drop_constraint("fk_history_from_stage_id", type_="foreignkey")
        batch.drop_column("disposition_reason_name")
        batch.drop_column("disposition_reason_id")
        batch.drop_column("to_status")
        batch.drop_column("from_status")
        batch.drop_column("to_stage_id")
        batch.drop_column("from_stage_id")
        batch.drop_column("event_type")

    op.drop_index("ix_applications_disposition_reason_id", table_name="applications")
    op.drop_index("ix_applications_status", table_name="applications")
    op.drop_index("ix_applications_current_stage_id", table_name="applications")
    with op.batch_alter_table("applications") as batch:
        batch.drop_constraint("fk_applications_disposition_reason_id", type_="foreignkey")
        batch.drop_constraint("fk_applications_current_stage_id", type_="foreignkey")
        batch.drop_column("status_changed_at")
        batch.drop_column("disposition_reason_id")
        batch.drop_column("status")
        batch.drop_column("current_stage_id")

    op.drop_table("disposition_reasons")
    op.drop_table("job_stages")
