from pydantic import BaseModel, ConfigDict, Field
import copy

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
    
    
ARRAY_LIMITS = {
    "skills": 64,
    "experiences": 16,
    "educations": 10,
    "projects": 16,
    "certificates": 16,
    "languages": 12,
    "used_technologies": 32,
    "industries": 16,
    "work_modes": 8,
    "employment_types": 8,
    "employment_durations": 8,
}

LINE_RANGE = {
    "type": "array",
    "items": {"type": "integer", "minimum": 1},
    "minItems": 2,
    "maxItems": 2,
}


def adapter_extraction_schema() -> dict:
    original = AdapterProfile.model_json_schema()

    def convert(node: dict, field: str | None = None) -> dict:
        if "$ref" in node:
            definition_name = node["$ref"].split("/")[-1]
            return convert(original["$defs"][definition_name], field)

        if "anyOf" in node:
            return {
                "anyOf": [
                    convert(option, field)
                    for option in node["anyOf"]
                ]
            }

        if node.get("type") == "object":
            model_name = node.get("title")
            properties = {}

            for key, child in node.get("properties", {}).items():
                if (
                    model_name == "AdapterProfile"
                    and key in {"about", "job_expectations"}
                ):
                    properties[f"{key}_line_range"] = {
                        "anyOf": [
                            copy.deepcopy(LINE_RANGE),
                            {"type": "null"},
                        ]
                    }
                    continue

                if (
                    model_name == "AdapterExperience"
                    and key == "description"
                ):
                    properties["description_line_ranges"] = {
                        "type": "array",
                        "items": copy.deepcopy(LINE_RANGE),
                        "maxItems": 3,
                    }
                    continue

                if (
                    model_name == "AdapterProject"
                    and key == "summary"
                ):
                    properties["summary_line_range"] = copy.deepcopy(
                        LINE_RANGE
                    )
                    continue

                properties[key] = convert(child, key)

            return {
                "type": "object",
                "properties": properties,
                "additionalProperties": False,
            }

        if node.get("type") == "array":
            return {
                "type": "array",
                "items": convert(node["items"], field),
                "maxItems": ARRAY_LIMITS.get(field, 20),
            }

        if node.get("type") == "string":
            result = {
                "type": "string",
                "maxLength": 512,
            }
            if "enum" in node:
                result["enum"] = node["enum"]
            return result

        return {
            key: copy.deepcopy(value)
            for key, value in node.items()
            if key in {
                "type",
                "enum",
                "minimum",
                "maximum",
            }
        }

    return convert(original)
