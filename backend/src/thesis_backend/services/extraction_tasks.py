"""Build document-wide or section-specific vLLM extraction tasks."""

import copy
from dataclasses import dataclass

from thesis_backend.config import settings
from thesis_backend.schemas.extraction import SourceDocument, SourceLine


@dataclass(frozen=True)
class ExtractionTask:
    name: str
    section_id: str
    fields: tuple[str, ...]
    indexed_lines: tuple[tuple[int, SourceLine], ...]
    schema: dict
    max_tokens: int


SECTION_FIELDS = {
    "summary": ("summary_line_range",),
    "skills": ("skills",),
    "work_experience": ("work_experience",),
    "education": ("education",),
    "projects": ("projects",),
    "certifications": ("certifications",),
    "languages": ("languages",),
    "awards": ("awards",),
    "contact": ("personal_information",),
    "links": ("personal_information",),
}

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

TOKEN_LIMITS = {
    "contact": 256,
    "links": 256,
    "summary": 256,
    "skills": 384,
    "languages": 256,
    "awards": 384,
    "certifications": 512,
    "education": 768,
    "projects": 768,
    "work_experience": 1024,
    "core_unsectioned": 1024,
}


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


def chunk_lines(
    indexed_lines: list[tuple[int, SourceLine]],
) -> list[tuple[tuple[int, SourceLine], ...]]:
    maximum = settings.extraction_task_max_characters
    overlap = settings.extraction_task_overlap_lines
    if maximum <= 0:
        return [tuple(indexed_lines)]

    chunks = []
    current: list[tuple[int, SourceLine]] = []
    size = 0
    for item in indexed_lines:
        addition = len(item[1].text) + 16
        if current and size + addition > maximum:
            chunks.append(tuple(current))
            current = current[-overlap:] if overlap else []
            size = sum(len(line.text) + 16 for _, line in current)
        current.append(item)
        size += addition
    if current:
        chunks.append(tuple(current))
    return chunks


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
            max_tokens=TOKEN_LIMITS[name],
        )
        for name, fields in DOCUMENT_TASK_FIELDS.items()
    ]


def build_section_tasks(
    document: SourceDocument,
    complete_schema: dict,
) -> list[ExtractionTask]:
    indexed = list(enumerate(source_lines(document), start=1))
    tasks = []

    first_section_index = next(
        (
            index
            for index, (_number, line) in enumerate(indexed)
            if line.section is not None
        ),
        min(len(indexed), 12),
    )
    header_lines = tuple(indexed[:first_section_index])
    if header_lines:
        fields = ("personal_information",)
        tasks.append(
            ExtractionTask(
                name="contact",
                section_id="document-header",
                fields=fields,
                indexed_lines=header_lines,
                schema=select_schema(complete_schema, fields),
                max_tokens=TOKEN_LIMITS["contact"],
            )
        )

    groups: dict[tuple[str, str], list[tuple[int, SourceLine]]] = {}
    for number, line in indexed:
        if line.section is None:
            continue
        key = (line.section, line.section_id or f"{line.section}-{line.page}")
        groups.setdefault(key, []).append((number, line))

    for (section, section_id), group_lines in groups.items():
        fields = SECTION_FIELDS.get(section)
        if fields is None:
            continue
        for chunk_number, chunk in enumerate(chunk_lines(group_lines), start=1):
            tasks.append(
                ExtractionTask(
                    name=section,
                    section_id=f"{section_id}:chunk-{chunk_number}",
                    fields=fields,
                    indexed_lines=chunk,
                    schema=select_schema(complete_schema, fields),
                    max_tokens=TOKEN_LIMITS[section],
                )
            )

    unsectioned = [
        (number, line)
        for number, line in indexed[first_section_index:]
        if line.section is None
    ]
    if unsectioned:
        fields = ("work_experience", "education")
        for chunk_number, chunk in enumerate(chunk_lines(unsectioned), start=1):
            tasks.append(
                ExtractionTask(
                    name="core_unsectioned",
                    section_id=f"unsectioned-core:chunk-{chunk_number}",
                    fields=fields,
                    indexed_lines=chunk,
                    schema=select_schema(complete_schema, fields),
                    max_tokens=TOKEN_LIMITS["core_unsectioned"],
                )
            )
    return tasks


def build_tasks(
    document: SourceDocument,
    complete_schema: dict,
    mode: str,
) -> list[ExtractionTask]:
    if mode == "document":
        return build_document_tasks(document, complete_schema)
    if mode == "sections":
        return build_section_tasks(document, complete_schema)
    raise ValueError(f"Unknown extraction task mode: {mode}")
