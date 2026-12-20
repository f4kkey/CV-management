import re
import unicodedata
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import Text, and_, cast, func, or_, select
from sqlalchemy.orm import Session, selectinload

from thesis_backend.models import (
    Application,
    Candidate,
    CandidateNote,
    CandidateProfileRevision,
    CVDocument,
)
from thesis_backend.schemas.extraction import CvProfile


class CandidateNotFoundError(LookupError):
    pass


class ProfileVersionConflictError(RuntimeError):
    pass


class CandidateHasApplicationsError(RuntimeError):
    pass


def normalize_spaces(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).split())


def normalize_email(value: str | None) -> str | None:
    return normalize_spaces(value).casefold() if value else None


def normalize_phone(value: str | None) -> str | None:
    digits = re.sub(r"\D", "", value or "")
    return digits or None


def profile_dict(profile: CvProfile | dict[str, Any]) -> dict[str, Any]:
    validated = profile if isinstance(profile, CvProfile) else CvProfile.model_validate(profile)
    return validated.model_dump(mode="json")


def summary_values(profile: dict[str, Any]) -> dict[str, Any]:
    personal = profile.get("personal_information") or {}
    experiences = profile.get("work_experience") or []
    current = next(
        (item for item in experiences if item.get("is_current")),
        experiences[0] if experiences else {},
    )
    emails = personal.get("emails") or []
    phones = personal.get("phones") or []
    return {
        "full_name": personal.get("full_name"),
        "primary_email": emails[0].strip() if emails else None,
        "primary_phone": phones[0].strip() if phones else None,
        "location": personal.get("location"),
        "current_position": current.get("job_title"),
        "total_experience": None,
    }


def create_candidate(
    db: Session,
    profile: CvProfile | dict[str, Any],
    source: str,
    source_document_id: str | None = None,
) -> Candidate:
    data = profile_dict(profile)
    candidate = Candidate(
        **summary_values(data),
        profile=data,
        profile_source=source,
        profile_version=1,
    )
    db.add(candidate)
    db.flush()
    actor_id = db.info.get("actor_id")
    db.add(
        CandidateProfileRevision(
            candidate_id=candidate.id,
            version=1,
            source=source,
            source_document_id=source_document_id,
            profile=data,
            actor_id=actor_id,
            actor_kind="user" if actor_id else "system",
        )
    )
    return candidate


def update_profile(
    db: Session,
    candidate_id: str,
    profile: CvProfile | dict[str, Any],
    expected_version: int,
    source: str = "recruiter",
    source_document_id: str | None = None,
) -> Candidate:
    candidate = db.scalar(
        select(Candidate)
        .where(Candidate.id == candidate_id)
        .with_for_update()
    )
    if candidate is None:
        raise CandidateNotFoundError(candidate_id)
    if candidate.profile_version != expected_version:
        raise ProfileVersionConflictError(candidate_id)

    data = profile_dict(profile)
    version = candidate.profile_version + 1
    for field, value in summary_values(data).items():
        setattr(candidate, field, value)
    candidate.profile = data
    candidate.profile_source = source
    candidate.profile_version = version
    actor_id = db.info.get("actor_id")
    db.add(
        CandidateProfileRevision(
            candidate_id=candidate.id,
            version=version,
            source=source,
            source_document_id=source_document_id,
            profile=data,
            actor_id=actor_id,
            actor_kind="user" if actor_id else "system",
        )
    )
    db.flush()
    return candidate


def get_candidate(db: Session, candidate_id: str, *, lock: bool = False) -> Candidate | None:
    statement = (
        select(Candidate)
        .where(Candidate.id == candidate_id)
        .options(
            selectinload(Candidate.documents).selectinload(CVDocument.extraction_jobs),
            selectinload(Candidate.notes),
            selectinload(Candidate.profile_revisions),
        )
    )
    if lock:
        statement = statement.with_for_update(of=Candidate).execution_options(populate_existing=True)
    return db.scalar(statement)


def delete_candidate(db: Session, candidate: Candidate) -> None:
    if db.scalar(select(Application.id).where(Application.candidate_id == candidate.id).limit(1)):
        raise CandidateHasApplicationsError(candidate.id)

    for document in candidate.documents:
        document.candidate = None
        document.candidate_match_status = "unassigned"
        document.candidate_match_ids = []

    possible_matches = db.scalars(
        select(CVDocument).where(CVDocument.candidate_match_status == "needs_review")
    ).all()
    for document in possible_matches:
        match_ids = document.candidate_match_ids or []
        if candidate.id not in match_ids:
            continue
        document.candidate_match_ids = [item for item in match_ids if item != candidate.id]
        if not document.candidate_match_ids:
            document.candidate_match_status = "unassigned"

    db.delete(candidate)
    db.flush()


def list_candidates(
    db: Session,
    *,
    q: str | None,
    skill: str | None,
    location: str | None,
    archived: bool,
    sort: str,
    direction: str,
    page: int,
    page_size: int,
    job_id: str | None = None,
    stage_id: str | None = None,
    for_job_id: str | None = None,
) -> tuple[list[Candidate], int]:
    conditions = [
        Candidate.archived_at.is_not(None)
        if archived
        else Candidate.archived_at.is_(None)
    ]
    if q:
        pattern = f"%{normalize_spaces(q)}%"
        conditions.append(
            or_(
                Candidate.full_name.ilike(pattern),
                Candidate.primary_email.ilike(pattern),
                Candidate.primary_phone.ilike(pattern),
                Candidate.current_position.ilike(pattern),
                Candidate.location.ilike(pattern),
                cast(Candidate.profile, Text).ilike(pattern),
            )
        )
    if skill:
        conditions.append(cast(Candidate.profile, Text).ilike(f"%{normalize_spaces(skill)}%"))
    if location:
        conditions.append(Candidate.location.ilike(f"%{normalize_spaces(location)}%"))
    if job_id:
        application_conditions = [Application.job_id == job_id]
        if stage_id:
            application_conditions.append(Application.current_stage_id == stage_id)
        conditions.append(Candidate.applications.any(and_(*application_conditions)))
    applications = selectinload(Candidate.applications)
    if job_id or for_job_id:
        applications = applications.selectinload(Application.current_stage)

    sort_columns = {
        "updated_at": Candidate.updated_at,
        "created_at": Candidate.created_at,
        "full_name": Candidate.full_name,
        "current_position": Candidate.current_position,
    }
    order = sort_columns[sort]
    order = order.asc() if direction == "asc" else order.desc()

    total = db.scalar(
        select(func.count(Candidate.id)).where(*conditions)
    ) or 0
    items = db.scalars(
        select(Candidate)
        .where(*conditions)
        .options(
            selectinload(Candidate.documents),
            applications,
        )
        .order_by(order, Candidate.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return list(items), total


def candidate_skills(candidate: Candidate, limit: int = 8) -> list[str]:
    profile = candidate.profile or {}
    names = []
    for skill in profile.get("skills") or []:
        name = skill.get("raw_name") if isinstance(skill, dict) else str(skill)
        if name and name not in names:
            names.append(name)
    return names[:limit]


def candidate_summary(candidate: Candidate, job_id: str | None = None) -> dict[str, Any]:
    application = next((item for item in candidate.applications if item.job_id == job_id), None)
    return {
        "id": candidate.id,
        "full_name": candidate.full_name,
        "primary_email": candidate.primary_email,
        "primary_phone": candidate.primary_phone,
        "location": candidate.location,
        "current_position": candidate.current_position,
        "total_experience": candidate.total_experience,
        "profile_version": candidate.profile_version,
        "archived_at": candidate.archived_at,
        "created_at": candidate.created_at,
        "updated_at": candidate.updated_at,
        "document_count": len(candidate.documents),
        "application_count": len(candidate.applications),
        "active_application_count": sum(
            item.status == "active" for item in candidate.applications
        ),
        "skills": candidate_skills(candidate),
        "job_application": {
            "id": application.id,
            "stage_id": application.current_stage_id,
            "stage_name": application.current_stage.name,
            "status": application.status,
        } if application else None,
    }


def find_contact_matches(
    db: Session,
    profile: CvProfile | dict[str, Any],
    exclude_candidate_id: str | None = None,
) -> list[Candidate]:
    data = profile_dict(profile)
    personal = data.get("personal_information") or {}
    emails = {normalize_email(value) for value in personal.get("emails") or []}
    phones = {normalize_phone(value) for value in personal.get("phones") or []}
    emails.discard(None)
    phones.discard(None)
    if not emails and not phones:
        return []
    candidates = db.scalars(select(Candidate).where(Candidate.archived_at.is_(None)))
    return [
        candidate for candidate in candidates
        if candidate.id != exclude_candidate_id and (
            normalize_email(candidate.primary_email) in emails
            or normalize_phone(candidate.primary_phone) in phones
        )
    ]



def archive_candidate(db: Session, candidate: Candidate) -> None:
    candidate.archived_at = datetime.now(timezone.utc)
    db.flush()


def restore_candidate(db: Session, candidate: Candidate) -> None:
    candidate.archived_at = None
    db.flush()


def adopt_document_profile(
    db: Session,
    candidate: Candidate,
    document: CVDocument,
) -> Candidate:
    if document.profile is None:
        raise ValueError("The selected document has no extracted profile.")
    if document.candidate_id not in {None, candidate.id}:
        raise ValueError("The document belongs to another candidate.")
    document.candidate = candidate
    document.candidate_match_status = "assigned"
    document.candidate_match_ids = []
    return update_profile(
        db,
        candidate.id,
        document.profile,
        candidate.profile_version,
        source="document_adoption",
        source_document_id=document.id,
    )


def add_note(db: Session, candidate: Candidate, body: str) -> CandidateNote:
    normalized = normalize_spaces(body)
    if not normalized:
        raise ValueError("A note cannot be empty.")
    actor_id = db.info.get("actor_id")
    note = CandidateNote(candidate=candidate, body=normalized, created_by_id=actor_id)
    db.add(note)
    db.flush()
    return note
