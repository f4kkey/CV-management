import pytest

from thesis_backend.schemas.adapter_extraction import adapter_extraction_schema
from thesis_backend.schemas.extraction import SourceDocument, SourceLine, SourcePage
from thesis_backend.services.extraction_tasks import build_tasks


def make_document():
    lines = [
        SourceLine(
            line_id="P1-L001",
            page=1,
            text="JESSICA CLAIRE",
            source_method="test",
            original_order=0,
            reading_order=1,
        ),
        SourceLine(
            line_id="P1-L002",
            page=1,
            text="Skills",
            source_method="test",
            original_order=1,
            reading_order=2,
            section="skills",
            section_id="P1-L002",
        ),
        SourceLine(
            line_id="P1-L003",
            page=1,
            text="Python",
            source_method="test",
            original_order=2,
            reading_order=3,
            section="skills",
            section_id="P1-L002",
        ),
    ]
    return SourceDocument(
        pages=[
            SourcePage(
                page=1,
                width=300,
                height=500,
                source_method="test",
                lines=lines,
            )
        ]
    )


def test_document_mode_repeats_full_source_for_each_field_group():
    schema = adapter_extraction_schema()
    tasks = build_tasks(
        make_document(),
        schema,
        "document",
    )
    assert len(tasks) == 4
    assert all(len(task.indexed_lines) == 3 for task in tasks)
    assert {task.name for task in tasks} == {
        "basic_profile",
        "experiences",
        "educations",
        "projects",
    }
    assigned = [field for task in tasks for field in task.fields]
    assert len(assigned) == len(set(assigned))
    assert set(assigned) == set(schema["properties"])


def test_sections_mode_is_rejected_for_document_adapter():
    with pytest.raises(ValueError, match="supports document mode only"):
        build_tasks(
            make_document(),
            adapter_extraction_schema(),
            "sections",
        )
