import json
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text


BACKEND = Path(__file__).resolve().parents[1]


@pytest.fixture
def database_path():
    folder = BACKEND / "tests" / ".migration_data"
    folder.mkdir(exist_ok=True)
    database = folder / f"{uuid4().hex}.db"
    yield database
    database.unlink(missing_ok=True)


def alembic_config(database: Path) -> Config:
    config = Config(str(BACKEND / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{database.as_posix()}")
    return config


def test_fresh_migration_creates_domain_schema(database_path):
    database = database_path
    command.upgrade(alembic_config(database), "head")
    engine = create_engine(f"sqlite:///{database.as_posix()}")
    assert set(inspect(engine).get_table_names()) >= {
        "applications",
        "candidates",
        "cv_documents",
        "extraction_jobs",
        "job_requirements",
        "jobs",
        "ranking_results",
        "candidate_profile_revisions",
        "candidate_notes",
        "candidate_tags",
    }
    job_indexes = {item["name"] for item in inspect(engine).get_indexes("jobs")}
    assert {"ix_jobs_title", "ix_jobs_department", "ix_jobs_location"} <= job_indexes
    requirement_checks = {
        item["name"] for item in inspect(engine).get_check_constraints("job_requirements")
    }
    assert "ck_requirements_type" in requirement_checks
    engine.dispose()


def test_migration_preserves_legacy_extraction(database_path):
    database = database_path
    engine = create_engine(f"sqlite:///{database.as_posix()}")
    profile = {"personal_information": {"full_name": "Jessica Claire"}}
    with engine.begin() as connection:
        connection.execute(
            text(
                """
                CREATE TABLE extraction_jobs (
                    id VARCHAR(32) PRIMARY KEY,
                    filename VARCHAR(255) NOT NULL,
                    object_key VARCHAR(500) NOT NULL,
                    status VARCHAR(20) NOT NULL,
                    profile JSON,
                    error TEXT,
                    seconds FLOAT,
                    created_at DATETIME NOT NULL,
                    updated_at DATETIME NOT NULL
                )
                """
            )
        )
        connection.execute(
            text("CREATE INDEX ix_extraction_jobs_status ON extraction_jobs (status)")
        )
        connection.execute(
            text(
                """
                INSERT INTO extraction_jobs
                    (id, filename, object_key, status, profile, created_at, updated_at)
                VALUES
                    (:id, :filename, :object_key, 'complete', :profile,
                     '2026-01-01 00:00:00', '2026-01-01 00:00:00')
                """
            ),
            {
                "id": "a" * 32,
                "filename": "candidate.pdf",
                "object_key": "extractions/a/original.pdf",
                "profile": json.dumps(profile),
            },
        )
    engine.dispose()

    command.upgrade(alembic_config(database), "head")

    engine = create_engine(f"sqlite:///{database.as_posix()}")
    with engine.connect() as connection:
        document = connection.execute(
            text(
                "SELECT id, filename, object_key, profile "
                "FROM cv_documents WHERE id = :id"
            ),
            {"id": "a" * 32},
        ).mappings().one()
        extraction = connection.execute(
            text("SELECT document_id, status FROM extraction_jobs WHERE id = :id"),
            {"id": "a" * 32},
        ).mappings().one()
        candidate = connection.execute(
            text("SELECT full_name, profile_source, profile_version FROM candidates WHERE id = :id"),
            {"id": "a" * 32},
        ).mappings().one()
        revision = connection.execute(
            text(
                "SELECT candidate_id, version, source, source_document_id "
                "FROM candidate_profile_revisions WHERE candidate_id = :id"
            ),
            {"id": "a" * 32},
        ).mappings().one()

    stored_profile = document["profile"]
    if isinstance(stored_profile, str):
        stored_profile = json.loads(stored_profile)
    assert document["filename"] == "candidate.pdf"
    assert document["object_key"] == "extractions/a/original.pdf"
    assert stored_profile == profile
    assert extraction == {"document_id": "a" * 32, "status": "complete"}
    assert candidate == {
        "full_name": "Jessica Claire",
        "profile_source": "extraction",
        "profile_version": 1,
    }
    assert revision == {
        "candidate_id": "a" * 32,
        "version": 1,
        "source": "extraction",
        "source_document_id": "a" * 32,
    }
    engine.dispose()

