"""Build small, section-specific model requests from reader output."""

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


def build_tasks(document: SourceDocument, complete_schema: dict) -> list[ExtractionTask]:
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
        tasks.append(
            ExtractionTask(
                name=section,
                section_id=section_id,
                fields=fields,
                indexed_lines=tuple(group_lines),
                schema=select_schema(complete_schema, fields),
                max_tokens=TOKEN_LIMITS[section],
            )
        )

    unsectioned = tuple(
        (number, line)
        for number, line in indexed[first_section_index:]
        if line.section is None
    )
    if unsectioned:
        fields = ("work_experience", "education")
        tasks.append(
            ExtractionTask(
                name="core_unsectioned",
                section_id="unsectioned-core",
                fields=fields,
                indexed_lines=unsectioned,
                schema=select_schema(complete_schema, fields),
                max_tokens=TOKEN_LIMITS["core_unsectioned"],
            )
        )

    return tasks
