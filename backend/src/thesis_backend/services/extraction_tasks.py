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
    "contact_header": (
        "first_name",
        "last_name",
        "date_of_birth",
        "email",
        "phone",
        "desired_position",
        "address",
    ),
    "about": ("about_line_range",),
    "experiences": ("experiences", "job_experience"),
    "educations": ("educations",),
    "skills": ("skills",),
    "projects": ("projects",),
    "certificates": ("certificates",),
    "languages": ("languages",),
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

    return [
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

def build_tasks(
    document: SourceDocument,
    complete_schema: dict,
    mode: str,
) -> list[ExtractionTask]:
    if mode != "document":
        raise ValueError(
            "The Qwen2.5 document adapter supports document mode only"
        )

    return build_document_tasks(document, complete_schema)
