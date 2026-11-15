import json

from thesis_backend.schemas.extraction import SourceDocument, SourceLine, SourcePage
from thesis_backend.services.extraction_post_process import copy_profile


def source_line(number, text, section):
    return SourceLine(
        line_id=f"P1-L{number:03d}",
        page=1,
        text=text,
        source_method="native:plain_text",
        original_order=number - 1,
        reading_order=number,
        section=section,
        section_id=f"P1-{section}",
    )


def test_normalized_dates_survive_and_description_phrase_is_not_a_job():
    document = SourceDocument(
        pages=[
            SourcePage(
                page=1,
                width=0,
                height=0,
                source_method="native:plain_text",
                lines=[
                    source_line(1, "Experience", "work_experience"),
                    source_line(2, "Engineering Technician", "work_experience"),
                    source_line(3, "Company Name | July 2015 - June 2017", "work_experience"),
                    source_line(4, "Designed and tested engineering systems.", "work_experience"),
                    source_line(5, "Review Projects with engineering team.", "work_experience"),
                ],
            )
        ]
    )
    payload = {
        "work_experience": [
            {
                "job_title": "Engineering Technician",
                "company": "Company Name",
                "start_date": "2015-07-01",
                "end_date": "2017-06-01",
                "description_line_ranges": [[4, 4]],
            },
            {"job_title": "Review Projects"},
        ]
    }

    profile, audit = copy_profile(json.dumps(payload), document)

    assert len(profile.work_experience) == 1
    job = profile.work_experience[0]
    assert job.job_title == "Engineering Technician"
    assert job.start_date == "2015-07-01"
    assert job.end_date == "2017-06-01"
    assert job.description == ["Designed and tested engineering systems."]
    assert any(entry["kind"] == "date_equivalent" for entry in audit)
    assert any(
        entry.get("reason") == "job_title_not_record_header"
        for entry in audit
    )


def test_rejected_project_does_not_leave_an_empty_record():
    document = SourceDocument(
        pages=[
            SourcePage(
                page=1,
                width=0,
                height=0,
                source_method="native:plain_text",
                lines=[
                    source_line(1, "Awards", "awards"),
                    source_line(2, "Health SES Design Competition", "awards"),
                    source_line(3, "AIA", "awards"),
                ],
            )
        ]
    )
    payload = {
        "projects": [
            {
                "name": "Health SES Design Competition",
                "technologies": ["AIA"],
            }
        ]
    }

    profile, audit = copy_profile(json.dumps(payload), document)

    assert profile.projects == []
    assert any(
        entry.get("reason") == "outside_expected_section"
        for entry in audit
    )
