import pytest
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from thesis_backend.database.session import Base
from thesis_backend.models import (
    Application,
    Candidate,
    CVDocument,
    ExtractionJob,
    Job,
    JobRequirement,
    RankingResult,
)


@pytest.fixture
def session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as db:
        yield db
    engine.dispose()


def test_core_relationships(session):
    candidate = Candidate(full_name="Jessica Claire")
    first = CVDocument(
        candidate=candidate,
        filename="first.pdf",
        object_key="cv/first.pdf",
        content_type="application/pdf",
        file_size=100,
        sha256="a" * 64,
    )
    second = CVDocument(
        candidate=candidate,
        filename="second.pdf",
        object_key="cv/second.pdf",
        content_type="application/pdf",
        file_size=120,
        sha256="b" * 64,
    )
    first.extraction_jobs.extend(
        [ExtractionJob(status="complete"), ExtractionJob(status="failed")]
    )
    first_job = Job(title="Backend engineer", status="open")
    second_job = Job(title="Data engineer", status="open")
    session.add_all(
        [
            first,
            second,
            Application(candidate=candidate, job=first_job),
            Application(candidate=candidate, job=second_job),
        ]
    )
    session.commit()

    assert len(candidate.documents) == 2
    assert len(first.extraction_jobs) == 2
    assert len(candidate.applications) == 2


def test_candidate_job_pair_is_unique(session):
    candidate = Candidate(full_name="One candidate")
    job = Job(title="One job")
    session.add_all(
        [
            Application(candidate=candidate, job=job),
            Application(candidate=candidate, job=job),
        ]
    )
    with pytest.raises(IntegrityError):
        session.commit()


@pytest.mark.parametrize(
    "record",
    [
        JobRequirement(requirement_type="skill", value="Python", importance=6),
        RankingResult(method="baseline", overall_score=101),
    ],
)
def test_database_checks_reject_invalid_values(session, record):
    candidate = Candidate(full_name="Candidate")
    job = Job(title="Job")
    application = Application(candidate=candidate, job=job)
    if isinstance(record, JobRequirement):
        record.job = job
    else:
        record.application = application
    session.add(record)
    with pytest.raises(IntegrityError):
        session.commit()


def test_deleting_application_deletes_only_its_rankings(session):
    candidate = Candidate(full_name="Candidate")
    job = Job(title="Job")
    application = Application(candidate=candidate, job=job)
    application.ranking_results.append(
        RankingResult(method="baseline", overall_score=80)
    )
    session.add(application)
    session.commit()

    session.delete(application)
    session.commit()

    assert session.scalar(select(func.count(RankingResult.id))) == 0
    assert session.get(Candidate, candidate.id) is not None
    assert session.get(Job, job.id) is not None

