from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from thesis_backend.schemas.extraction import CvProfile


class DomainModel(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")


class CandidateRead(DomainModel):
    id: str
    full_name: str | None
    primary_email: str | None
    primary_phone: str | None
    location: str | None
    current_position: str | None
    total_experience: float | None
    profile: dict[str, Any] | None
    profile_source: str | None
    profile_version: int
    created_at: datetime
    updated_at: datetime
    archived_at: datetime | None


class CVDocumentRead(DomainModel):
    id: str
    candidate_id: str | None
    filename: str
    content_type: str
    file_size: int
    sha256: str | None
    profile: dict[str, Any] | None
    candidate_match_status: str
    candidate_match_ids: list[str]
    created_at: datetime
    updated_at: datetime


class CandidateCreate(DomainModel):
    profile: CvProfile = Field(default_factory=CvProfile)


class CandidateProfileUpdate(DomainModel):
    profile: CvProfile
    profile_version: int = Field(ge=1)


class CandidateSummary(DomainModel):
    id: str
    full_name: str | None
    primary_email: str | None
    primary_phone: str | None
    location: str | None
    current_position: str | None
    total_experience: float | None
    profile_version: int
    archived_at: datetime | None
    created_at: datetime
    updated_at: datetime
    document_count: int = 0
    skills: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)


class CandidatePage(DomainModel):
    items: list[CandidateSummary]
    page: int
    page_size: int
    total: int


class CandidateProfileRevisionRead(DomainModel):
    id: str
    candidate_id: str
    version: int
    source: str
    source_document_id: str | None
    profile: dict[str, Any]
    created_at: datetime


class CandidateNoteCreate(DomainModel):
    body: str = Field(min_length=1, max_length=5000)


class CandidateNoteRead(CandidateNoteCreate):
    id: str
    candidate_id: str
    created_at: datetime
    updated_at: datetime


class CandidateTagCreate(DomainModel):
    name: str = Field(min_length=1, max_length=50)


class CandidateTagRead(CandidateTagCreate):
    id: str
    candidate_id: str
    normalized_name: str
    created_at: datetime


class CandidateDocumentRead(CVDocumentRead):
    source_url: str
    extraction_id: str | None = None
    extraction_status: str | None = None
    extraction_seconds: float | None = None


class CandidateDetail(CandidateRead):
    documents: list[CandidateDocumentRead] = Field(default_factory=list)
    notes: list[CandidateNoteRead] = Field(default_factory=list)
    tags: list[CandidateTagRead] = Field(default_factory=list)


class DocumentAssignment(DomainModel):
    candidate_id: str


class JobCreate(DomainModel):
    title: str = Field(min_length=1, max_length=255)
    department: str | None = None
    description: str = ""
    location: str | None = None
    employment_type: str | None = None
    minimum_experience: float | None = Field(default=None, ge=0)
    maximum_experience: float | None = Field(default=None, ge=0)
    status: Literal["draft", "open", "paused", "closed", "archived"] = "draft"


class JobRead(JobCreate):
    id: str
    created_at: datetime
    updated_at: datetime
    archived_at: datetime | None


class JobRequirementCreate(DomainModel):
    requirement_type: str = Field(min_length=1, max_length=50)
    value: Any
    importance: int = Field(default=3, ge=1, le=5)
    required: bool = False
    position: int = Field(default=0, ge=0)


class JobRequirementRead(JobRequirementCreate):
    id: str
    job_id: str
    created_at: datetime
    updated_at: datetime


class ApplicationCreate(DomainModel):
    candidate_id: str
    job_id: str
    stage: Literal[
        "new",
        "screening",
        "shortlisted",
        "interview",
        "offered",
        "hired",
        "rejected",
        "withdrawn",
    ] = "new"
    source: str | None = None
    manual_priority: int | None = None


class ApplicationRead(ApplicationCreate):
    id: str
    created_at: datetime
    updated_at: datetime


class RankingResultRead(DomainModel):
    id: str
    application_id: str
    method: str
    model_name: str | None
    model_version: str | None
    overall_score: float
    component_scores: dict[str, Any]
    matched_requirements: list[dict[str, Any]]
    missing_requirements: list[dict[str, Any]]
    evidence: list[dict[str, Any]]
    created_at: datetime

