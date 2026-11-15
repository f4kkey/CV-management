"""Build the document-adapter extraction tasks."""

import copy
from dataclasses import dataclass

from thesis_backend.schemas.extraction import SourceDocument, SourceLine


@dataclass(frozen=True)
class ExtractionTask:
    name: str
    section_id: str
    fields: tuple[str, ...]
    indexed_lines: tuple[tuple[int, SourceLine], ...]
    schema: dict
    max_tokens: int


DOCUMENT_TASK_FIELDS = {
    "basic_profile": (
        "first_name",
        "last_name",
        "date_of_birth",
        "email",
        "phone",
        "desired_position",
        "address",
        "about_line_range",
        "skills",
        "languages",
        "certificates",
        "job_expectations_line_range",
        "min_salary",
        "max_salary",
        "ready_to_relocation",
        "work_modes",
        "employment_types",
        "employment_durations",
        "hobbies",
    ),
    "experiences": (
        "experiences",
        "job_experience",
    ),
    "educations": (
        "educations",
    ),
    "projects": (
        "projects",
    ),
}

TOKEN_LIMIT = 1024


def source_lines(document: SourceDocument) -> list[SourceLine]:
    return [
        line
        for page in document.pages
        for line in sorted(page.lines, key=lambda item: item.reading_order)
    ]


def select_schema(complete_schema: dict, fields: tuple[str, ...]) -> dict:
    properties = complete_schema["properties"]
    return {
        "type": "object",
        "properties": {
            field: copy.deepcopy(properties[field])
            for field in fields
            if field in properties
        },
        "additionalProperties": False,
    }


def build_document_tasks(
    document: SourceDocument,
    complete_schema: dict,
) -> list[ExtractionTask]:
    indexed = tuple(enumerate(source_lines(document), start=1))
    if not indexed:
        return []

    tasks = [
        ExtractionTask(
            name=name,
            section_id="full-document",
            fields=fields,
            indexed_lines=indexed,
            schema=select_schema(complete_schema, fields),
            max_tokens=TOKEN_LIMIT,
        )
        for name, fields in DOCUMENT_TASK_FIELDS.items()
    ]

    assigned = [
        field
        for task in tasks
        for field in task.fields
    ]
    expected = set(complete_schema["properties"])

    if len(assigned) != len(set(assigned)):
        raise ValueError("A schema field is assigned to multiple tasks")

    missing = expected - set(assigned)
    extra = set(assigned) - expected
    if missing or extra:
        raise ValueError(
            f"Task/schema mismatch: missing={sorted(missing)}, "
            f"extra={sorted(extra)}"
        )

    return tasks

def build_tasks(
    document: SourceDocument,
    complete_schema: dict,
    mode: str,
) -> list[ExtractionTask]:
    if mode != "document":
        raise ValueError(
            "The trained CV adapter supports document mode only"
        )

    return build_document_tasks(document, complete_schema)
