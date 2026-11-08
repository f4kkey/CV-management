from pydantic import BaseModel, ConfigDict, Field


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Address(StrictModel):
    country_name: str = ""
    region_name: str = ""


class AdapterSkill(StrictModel):
    skill_name: str = ""
    level: int | None = None


class AdapterExperience(StrictModel):
    company_name: str = ""
    job: str = ""
    date_from: str = ""
    date_to: str | None = None
    description: str = ""
    country_name: str = ""


class AdapterEducation(StrictModel):
    name: str = ""
    degree: str = ""
    location: str = ""
    programme: str = ""
    date_from: str = ""
    date_to: str = ""
    country_name: str = ""


class AdapterLanguage(StrictModel):
    language_name: str = ""
    level: int | None = None


class AdapterCertificate(StrictModel):
    certificate_name: str = ""
    certificate_programme: str | None = None
    issuing_date: str = ""
    expiring_date: str | None = None


class AdapterProject(StrictModel):
    title: str = ""
    summary: str = ""
    used_technologies: list[str] = Field(default_factory=list)
    role: str = ""
    industries: list[str] = Field(default_factory=list)


class AdapterProfile(StrictModel):
    first_name: str = ""
    last_name: str = ""
    date_of_birth: str | None = None
    email: str = ""
    phone: str = ""
    desired_position: str = ""
    about: str | None = None
    job_experience: int | None = None
    job_expectations: str | None = None
    min_salary: int | None = None
    max_salary: int | None = None
    ready_to_relocation: bool | None = None
    work_modes: list[str] = Field(default_factory=list)
    employment_types: list[str] = Field(default_factory=list)
    employment_durations: list[str] = Field(default_factory=list)
    hobbies: str | None = None
    address: Address = Field(default_factory=Address)
    skills: list[AdapterSkill] = Field(default_factory=list)
    experiences: list[AdapterExperience] = Field(default_factory=list)
    educations: list[AdapterEducation] = Field(default_factory=list)
    languages: list[AdapterLanguage] = Field(default_factory=list)
    certificates: list[AdapterCertificate] = Field(default_factory=list)
    projects: list[AdapterProject] = Field(default_factory=list)