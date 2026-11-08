from thesis_backend.schemas.extraction import SourceDocument, SourceLine, SourcePage
from thesis_backend.services.extraction_tasks import build_tasks
from thesis_backend.services.model_client import extraction_schema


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
    tasks = build_tasks(make_document(), extraction_schema(), "document")
    assert len(tasks) == 9
    assert all(len(task.indexed_lines) == 3 for task in tasks)


def test_sections_mode_limits_skill_task_to_skill_section():
    tasks = build_tasks(make_document(), extraction_schema(), "sections")
    skill = next(task for task in tasks if task.name == "skills")
    assert [line.text for _, line in skill.indexed_lines] == ["Skills", "Python"]
