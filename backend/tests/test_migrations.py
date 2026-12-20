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
        "application_stage_history",
        "job_stages",
        "disposition_reasons",
    }
    application_columns = {item["name"] for item in inspect(engine).get_columns("applications")}
    assert {
        "cv_document_id",
        "applied_at",
        "stage_changed_at",
        "status_changed_at",
        "current_stage_id",
        "status",
        "disposition_reason_id",
    } <= application_columns
    assert "stage" not in application_columns
    assert "superseded_by_application_id" not in application_columns
    assert "candidate_tags" not in inspect(engine).get_table_names()
    assert not {"merged_into_id", "merged_at", "merged_by_id"} & {
        item["name"] for item in inspect(engine).get_columns("candidates")
    }
    assert {"candidate_id", "job_id"} in [
        set(item["column_names"]) for item in inspect(engine).get_unique_constraints("applications")
    ]
    job_indexes = {item["name"] for item in inspect(engine).get_indexes("jobs")}
    assert {"ix_jobs_title", "ix_jobs_department", "ix_jobs_location"} <= job_indexes
    requirement_checks = {
        item["name"] for item in inspect(engine).get_check_constraints("job_requirements")
    }
    assert "ck_requirements_type" in requirement_checks
    engine.dispose()


def test_pipeline_migrations_round_trip(database_path):
    config = alembic_config(database_path)
    command.upgrade(config, "head")
    command.downgrade(config, "0004_application_management")
    engine = create_engine(f"sqlite:///{database_path.as_posix()}")
    assert "stage" in {
        item["name"] for item in inspect(engine).get_columns("applications")
    }
    assert "job_stages" not in inspect(engine).get_table_names()
    engine.dispose()

    command.upgrade(config, "head")
    engine = create_engine(f"sqlite:///{database_path.as_posix()}")
    assert "job_stages" in inspect(engine).get_table_names()
    assert "stage" not in {
        item["name"] for item in inspect(engine).get_columns("applications")
    }
    engine.dispose()


def test_pipeline_migration_preserves_applications_and_history(database_path):
    config = alembic_config(database_path)
    command.upgrade(config, "0004_application_management")
    engine = create_engine(f"sqlite:///{database_path.as_posix()}")
    now = "2026-11-25 00:00:00"
    with engine.begin() as connection:
        for candidate_id, name in (("c" * 32, "Active"), ("d" * 32, "Rejected")):
            connection.execute(text("""
                INSERT INTO candidates
                    (id, full_name, profile_version, created_at, updated_at)
                VALUES (:id, :name, 1, :now, :now)
            """), {"id": candidate_id, "name": name, "now": now})
        connection.execute(text("""
            INSERT INTO jobs
                (id, title, description, status, created_at, updated_at)
            VALUES (:id, 'Backend Engineer', '', 'open', :now, :now)
        """), {"id": "j" * 32, "now": now})
        applications = (
            ("a" * 32, "c" * 32, "interview"),
            ("b" * 32, "d" * 32, "rejected"),
        )
        for application_id, candidate_id, stage_name in applications:
            connection.execute(text("""
                INSERT INTO applications
                    (id, candidate_id, job_id, stage, applied_at, stage_changed_at,
                     created_at, updated_at)
                VALUES (:id, :candidate, :job, :stage, :now, :now, :now, :now)
            """), {
                "id": application_id,
                "candidate": candidate_id,
                "job": "j" * 32,
                "stage": stage_name,
                "now": now,
            })
        for history_id, application_id, previous, current in (
            ("h" * 32, "a" * 32, None, "interview"),
            ("i" * 32, "b" * 32, None, "new"),
            ("k" * 32, "b" * 32, "new", "interview"),
            ("l" * 32, "b" * 32, "interview", "rejected"),
        ):
            connection.execute(text("""
                INSERT INTO application_stage_history
                    (id, application_id, from_stage, to_stage, changed_at)
                VALUES (:id, :application, :previous, :current, :now)
            """), {
                "id": history_id,
                "application": application_id,
                "previous": previous,
                "current": current,
                "now": now,
            })
    command.upgrade(config, "0013_simplify_job_requirements")
    with engine.begin() as connection:
        connection.execute(text("UPDATE applications SET manual_priority = 4"))
    with pytest.raises(RuntimeError, match="Export existing application priorities"):
        command.upgrade(config, "head")
    with engine.begin() as connection:
        assert connection.scalar(text("SELECT COUNT(manual_priority) FROM applications")) == 2
        connection.execute(text("UPDATE applications SET manual_priority = NULL"))
    command.upgrade(config, "head")
    assert "manual_priority" not in {
        column["name"] for column in inspect(engine).get_columns("applications")
    }
    with engine.connect() as connection:
        rows = connection.execute(text("""
            SELECT applications.id, applications.status, job_stages.name AS stage_name
            FROM applications
            JOIN job_stages ON job_stages.id = applications.current_stage_id
            ORDER BY applications.id
        """)).mappings().all()
        history_count = connection.scalar(
            text("SELECT COUNT(*) FROM application_stage_history")
        )
        stage_count = connection.scalar(text("SELECT COUNT(*) FROM job_stages"))
    assert rows == [
        {"id": "a" * 32, "status": "active", "stage_name": "Interview"},
        {"id": "b" * 32, "status": "rejected", "stage_name": "Interview"},
    ]
    assert history_count == 4
    assert stage_count == 5
    with engine.connect() as connection:
        assert connection.scalar(text(
            "SELECT COUNT(*) FROM application_stage_history "
            "WHERE from_cv_document_id IS NULL AND to_cv_document_id IS NULL"
        )) == history_count
        assert connection.scalar(text(
            "SELECT COUNT(*) FROM applications WHERE cv_document_id IS NULL"
        )) == len(applications)
    engine.dispose()

    command.downgrade(config, "0004_application_management")
    engine = create_engine(f"sqlite:///{database_path.as_posix()}")
    with engine.connect() as connection:
        legacy = connection.execute(
            text("SELECT id, stage FROM applications ORDER BY id")
        ).mappings().all()
        history_count = connection.scalar(
            text("SELECT COUNT(*) FROM application_stage_history")
        )
    assert legacy == [
        {"id": "a" * 32, "stage": "interview"},
        {"id": "b" * 32, "stage": "rejected"},
    ]
    assert history_count == 4
    engine.dispose()

    command.upgrade(config, "head")
    engine = create_engine(f"sqlite:///{database_path.as_posix()}")
    assert "job_stages" in inspect(engine).get_table_names()
    assert "stage" not in {
        item["name"] for item in inspect(engine).get_columns("applications")
    }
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



def test_requirement_migration_preserves_description_and_required(database_path):
    config = alembic_config(database_path)
    command.upgrade(config, "0012_remove_candidate_features")
    engine = create_engine(f"sqlite:///{database_path.as_posix()}")
    with engine.begin() as connection:
        connection.execute(text("""
            INSERT INTO jobs (id, title, description, status, created_at, updated_at)
            VALUES ('job', 'Developer', '', 'open', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
        """))
        connection.execute(text("""
            INSERT INTO job_requirements (
                id, job_id, requirement_type, value, importance, required, position,
                created_at, updated_at
            ) VALUES ('req', 'job', 'skill', :value, 5, 1, 2, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
        """), {"value": json.dumps({
            "label": "Python", "description": "Build APIs", "target_value": "Advanced",
            "minimum_value": 2, "evidence_policy": "cv",
        })})

    command.upgrade(config, "head")
    assert not {"value", "importance"} & {
        item["name"] for item in inspect(engine).get_columns("job_requirements")
    }
    with engine.connect() as connection:
        requirement = connection.execute(text(
            "SELECT id, job_id, label, description, required, position FROM job_requirements"
        )).one()
        assert tuple(requirement) == ("req", "job", "Python", "Build APIs", 1, 2)
    engine.dispose()


def test_reader_object_key_migration_preserves_files_and_blocks_legacy_references(database_path):
    config = alembic_config(database_path)
    previous = "0014_remove_application_priority"
    command.upgrade(config, previous)
    engine = create_engine(f"sqlite:///{database_path.as_posix()}")
    with engine.begin() as connection:
        connection.execute(text("""
            INSERT INTO cv_documents (
                id, filename, object_key, content_type, file_size, profile,
                candidate_match_status, candidate_match_ids, reader_object_key, created_at, updated_at
            ) VALUES (
                'cv', 'resume.pdf', 'originals/cv.pdf', 'application/pdf', 42, :profile,
                'unassigned', '[]', 'reader/cv.json', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
            )
        """), {"profile": json.dumps({"summary": "Reviewed CV"})})
        connection.execute(text("""
            INSERT INTO extraction_jobs (id, document_id, status, created_at, updated_at)
            VALUES ('extract', 'cv', 'complete', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
        """))

    with pytest.raises(RuntimeError, match="CV reader artifacts are still referenced"):
        command.upgrade(config, "head")
    with engine.begin() as connection:
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == previous
        assert connection.scalar(text("SELECT reader_object_key FROM cv_documents")) == "reader/cv.json"
        connection.execute(text("UPDATE cv_documents SET reader_object_key = NULL WHERE id = 'cv'"))

    command.upgrade(config, "head")
    assert "reader_object_key" not in {item["name"] for item in inspect(engine).get_columns("cv_documents")}
    with engine.connect() as connection:
        document = connection.execute(text("SELECT object_key, profile FROM cv_documents")).one()
        assert document.object_key == "originals/cv.pdf"
        assert json.loads(document.profile) == {"summary": "Reviewed CV"}
        assert connection.scalar(text("""
            SELECT d.filename FROM extraction_jobs AS e
            JOIN cv_documents AS d ON d.id = e.document_id WHERE e.id = 'extract'
        """)) == "resume.pdf"

    command.downgrade(config, previous)
    with engine.connect() as connection:
        assert connection.execute(text("SELECT object_key, reader_object_key FROM cv_documents")).one() == (
            "originals/cv.pdf", None,
        )
    engine.dispose()
