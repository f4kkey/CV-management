from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from thesis_backend.schemas.extraction import CvProfile


class DomainModel(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="forbid")


class AuditUser(DomainModel):
    id: str
    username: str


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


class CandidateJobApplication(DomainModel):
    id: str
    stage_id: str
    stage_name: str
    status: str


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
    application_count: int = 0
    active_application_count: int = 0
    skills: list[str] = Field(default_factory=list)
    job_application: CandidateJobApplication | None = None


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
    actor: AuditUser | None
    actor_kind: Literal["user", "system", "unknown"]


class CandidateNoteCreate(DomainModel):
    body: str = Field(min_length=1, max_length=5000)


class CandidateNoteRead(CandidateNoteCreate):
    id: str
    candidate_id: str
    created_at: datetime
    updated_at: datetime
    created_by: AuditUser | None
    updated_by: AuditUser | None


class CandidateDocumentRead(CVDocumentRead):
    source_url: str
    extraction_id: str | None = None
    extraction_status: str | None = None
    extraction_seconds: float | None = None


class CandidateDetail(CandidateRead):
    documents: list[CandidateDocumentRead] = Field(default_factory=list)
    notes: list[CandidateNoteRead] = Field(default_factory=list)


class DocumentAssignment(DomainModel):
    candidate_id: str


JobStatus = Literal["draft", "open", "paused", "closed", "archived"]
RequirementCategory = Literal[
    "skill",
    "work_experience",
    "education",
    "language",
    "certification",
    "location",
    "availability",
    "custom",
]


class JobFields(DomainModel):
    title: str = Field(min_length=1, max_length=255)
    department: str | None = Field(default=None, max_length=255)
    description: str = Field(default="", max_length=20000)
    location: str | None = Field(default=None, max_length=255)
    employment_type: str | None = Field(default=None, max_length=50)
    minimum_experience: float | None = Field(default=None, ge=0)
    maximum_experience: float | None = Field(default=None, ge=0)

    @field_validator("title", "department", "location", "employment_type")
    @classmethod
    def clean_text(cls, value: str | None):
        if value is None:
            return None
        cleaned = " ".join(value.split())
        if not cleaned:
            raise ValueError("Value cannot be blank.")
        return cleaned

    @model_validator(mode="after")
    def valid_experience_range(self):
        if (
            self.minimum_experience is not None
            and self.maximum_experience is not None
            and self.maximum_experience < self.minimum_experience
        ):
            raise ValueError("Maximum experience cannot be below minimum experience.")
        return self


class JobUpdate(DomainModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    department: str | None = Field(default=None, max_length=255)
    description: str | None = Field(default=None, max_length=20000)
    location: str | None = Field(default=None, max_length=255)
    employment_type: str | None = Field(default=None, max_length=50)
    minimum_experience: float | None = Field(default=None, ge=0)
    maximum_experience: float | None = Field(default=None, ge=0)

    @field_validator("title", "department", "location", "employment_type")
    @classmethod
    def clean_text(cls, value: str | None):
        if value is None:
            return None
        cleaned = " ".join(value.split())
        if not cleaned:
            raise ValueError("Value cannot be blank.")
        return cleaned

    @model_validator(mode="after")
    def required_fields_are_not_null(self):
        if "title" in self.model_fields_set and self.title is None:
            raise ValueError("Title cannot be null.")
        if "description" in self.model_fields_set and self.description is None:
            raise ValueError("Description cannot be null.")
        return self


class JobRequirementCreate(DomainModel):
    category: RequirementCategory
    label: str = Field(min_length=1, max_length=255)
    description: str = Field(default="", max_length=5000)
    required: bool = False
    position: int = Field(default=0, ge=0)

    @field_validator("label")
    @classmethod
    def clean_text(cls, value: str):
        cleaned = " ".join(value.split())
        if not cleaned:
            raise ValueError("Value cannot be blank.")
        return cleaned


class JobCreate(JobFields):
    requirements: list[JobRequirementCreate] = Field(default_factory=list, max_length=100)


class JobRequirementUpdate(JobRequirementCreate):
    pass


class JobRequirementRead(JobRequirementCreate):
    id: str
    job_id: str
    created_at: datetime
    updated_at: datetime


class JobStageCount(DomainModel):
    id: str
    name: str
    count: int


class JobSummary(JobFields):
    id: str
    status: JobStatus
    requirement_count: int
    application_count: int = 0
    active_application_count: int = 0
    hired_count: int = 0
    stage_counts: list[JobStageCount] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
    archived_at: datetime | None


class JobRead(JobSummary):
    requirements: list[JobRequirementRead] = Field(default_factory=list)


class JobPage(DomainModel):
    items: list[JobSummary]
    page: int
    page_size: int
    total: int


class RequirementOrder(DomainModel):
    requirement_ids: list[str]

    @field_validator("requirement_ids")
    @classmethod
    def unique_ids(cls, value: list[str]):
        if len(value) != len(set(value)):
            raise ValueError("Requirement IDs must be unique.")
        return value


JobStageKind = Literal["active", "offer"]
ApplicationStatus = Literal["active", "hired", "rejected", "withdrawn"]


class JobStageCreate(DomainModel):
    name: str = Field(min_length=1, max_length=120)
    kind: JobStageKind = "active"

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str):
        cleaned = " ".join(value.split())
        if not cleaned:
            raise ValueError("Stage name cannot be blank.")
        return cleaned


class JobStageUpdate(DomainModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str | None):
        if value is None:
            return None
        cleaned = " ".join(value.split())
        if not cleaned:
            raise ValueError("Stage name cannot be blank.")
        return cleaned


class JobStageRead(DomainModel):
    id: str
    job_id: str
    name: str
    kind: JobStageKind
    position: int
    is_initial: bool
    active: bool
    application_count: int
    created_at: datetime
    updated_at: datetime


class JobStageOrder(DomainModel):
    stage_ids: list[str]

    @field_validator("stage_ids")
    @classmethod
    def unique_ids(cls, value: list[str]):
        if len(value) != len(set(value)):
            raise ValueError("Stage IDs must be unique.")
        return value


class DispositionReasonRead(DomainModel):
    id: str
    name: str
    outcome: Literal["rejected", "withdrawn"]


class ApplicationCreate(DomainModel):
    candidate_id: str
    job_id: str
    cv_document_id: str | None = None
    source: str | None = Field(default=None, max_length=100)


class JobApplicationCreate(DomainModel):
    candidate_id: str
    cv_document_id: str | None = None
    source: str | None = Field(default=None, max_length=100)


class JobApplicationBulkCreate(DomainModel):
    candidates: list[JobApplicationCreate] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def unique_candidates(self):
        if len({item.candidate_id for item in self.candidates}) != len(self.candidates):
            raise ValueError("Select each candidate once.")
        return self


class ManualJobApplicationCreate(DomainModel):
    full_name: str | None = Field(default=None, max_length=255)
    email: str | None = Field(default=None, max_length=254, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    phone: str | None = Field(default=None, max_length=50)
    source: str | None = Field(default=None, max_length=100)

    @field_validator("full_name", "email", "phone", mode="before")
    @classmethod
    def strip_contact(cls, value: str | None):
        return (value.strip() or None) if isinstance(value, str) else value

    @model_validator(mode="after")
    def require_name_or_email(self):
        if not self.full_name and not self.email:
            raise ValueError("Enter a name or email address.")
        return self


class ApplicationUpdate(DomainModel):
    cv_document_id: str | None = None
    expected_cv_document_id: str | None = None
    source: str | None = Field(default=None, max_length=100)

    @model_validator(mode="after")
    def cv_is_not_null(self):
        if "cv_document_id" in self.model_fields_set:
            if self.cv_document_id is None:
                raise ValueError("CV document cannot be null.")
            if "expected_cv_document_id" not in self.model_fields_set:
                raise ValueError("The current CV document ID must be provided, or null if none.")
        elif "expected_cv_document_id" in self.model_fields_set:
            raise ValueError("The expected CV document ID is only used when changing the CV.")
        return self


class ApplicationStageChange(DomainModel):
    stage_id: str
    expected_stage_id: str | None = None
    next_only: bool = False


class ApplicationBulkSelection(DomainModel):
    application_ids: list[str] = Field(min_length=1, max_length=100)
    expected_stage_ids: dict[str, str]

    @model_validator(mode="after")
    def validate_selection(self):
        selected = set(self.application_ids)
        if len(selected) != len(self.application_ids):
            raise ValueError("Select each application once.")
        if set(self.expected_stage_ids) != selected:
            raise ValueError("Provide the current stage of every selected application.")
        return self


class ApplicationBulkStageChange(ApplicationBulkSelection):
    stage_id: str


class ApplicationBulkOutcome(ApplicationBulkSelection):
    outcome: Literal["rejected", "withdrawn"]
    reason_id: str


class ApplicationReopen(DomainModel):
    stage_id: str
    note: str = Field(min_length=1, max_length=2000)


class ApplicationOutcome(DomainModel):
    reason_id: str
    note: str | None = Field(default=None, max_length=2000)


class ApplicationHire(DomainModel):
    note: str | None = Field(default=None, max_length=2000)


class ApplicationCandidateSummary(DomainModel):
    id: str
    full_name: str | None
    primary_email: str | None = None
    current_position: str | None
    location: str | None


class ApplicationJobSummary(DomainModel):
    id: str
    title: str
    status: JobStatus


class ApplicationDocumentSummary(DomainModel):
    id: str
    filename: str


class ApplicationStageSummary(DomainModel):
    id: str
    name: str
    kind: JobStageKind
    position: int
    is_initial: bool


class ApplicationReasonSummary(DomainModel):
    id: str
    name: str
    outcome: Literal["rejected", "withdrawn"]


class ApplicationRead(DomainModel):
    id: str
    candidate: ApplicationCandidateSummary
    job: ApplicationJobSummary
    cv_document: ApplicationDocumentSummary | None
    current_stage: ApplicationStageSummary
    status: ApplicationStatus
    disposition_reason: ApplicationReasonSummary | None
    source: str | None
    applied_at: datetime
    stage_changed_at: datetime
    status_changed_at: datetime
    created_at: datetime
    updated_at: datetime


class ApplicationPage(DomainModel):
    items: list[ApplicationRead]
    page: int
    page_size: int
    total: int


class ApplicationStageHistoryRead(DomainModel):
    id: str
    application_id: str
    event_type: Literal[
        "created", "moved", "rejected", "withdrawn", "hired", "reopened", "cv_changed"
    ]
    from_stage_id: str | None
    from_stage_name: str | None
    to_stage_id: str | None
    to_stage_name: str
    from_status: ApplicationStatus | None
    to_status: ApplicationStatus
    disposition_reason_id: str | None
    disposition_reason_name: str | None
    from_cv_document_id: str | None
    from_cv_filename: str | None
    to_cv_document_id: str | None
    to_cv_filename: str | None
    note: str | None
    changed_at: datetime
    actor: AuditUser | None
    actor_kind: Literal["user", "system", "unknown"]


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

