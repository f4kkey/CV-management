import json

from thesis_backend.config import settings
from thesis_backend.schemas.extraction import SourceDocument, SourceLine, SourcePage
from thesis_backend.services import model_client


def line(number, text, section=None, section_id=None):
    return SourceLine(
        line_id=f"P1-L{number:03d}",
        page=1,
        text=text,
        source_method="native:plain_text",
        original_order=number - 1,
        reading_order=number,
        section=section,
        section_id=section_id,
    )


def test_extract_profile_calls_vllm_and_checks_source(monkeypatch):
    monkeypatch.setattr(settings, "extraction_task_mode", "document")
    document = SourceDocument(
        pages=[
            SourcePage(
                page=1,
                width=0,
                height=0,
                source_method="native:plain_text",
                lines=[
                    line(1, "JESSICA CLAIRE"),
                    line(2, "jessica@example.com"),
                    line(3, "Skills", "skills", "P1-L003"),
                    line(4, "Python", "skills", "P1-L003"),
                ],
            )
        ]
    )
    calls = []

    class Response:
        def __init__(self, content):
            self.content = content

        def raise_for_status(self):
            pass

        def json(self):
            return {
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {"content": json.dumps(self.content)},
                    }
                ]
            }

    def fake_post(url, **kwargs):
        calls.append((url, kwargs))
        schema = kwargs["json"]["response_format"]["json_schema"]["schema"]
        properties = schema["properties"]
        if "first_name" in properties:
            return Response(
                {
                    "first_name": "JESSICA",
                    "last_name": "CLAIRE",
                    "email": "jessica@example.com",
                }
            )
        if "skills" in properties:
            return Response(
                {
                    "skills": [
                        {"skill_name": "Python"},
                        {"skill_name": "hallucinated"},
                    ]
                }
            )
        return Response({})

    class FakeClient:
        def __init__(self, **_kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            pass

        def post(self, url, **kwargs):
            return fake_post(url, **kwargs)

    monkeypatch.setattr(model_client.httpx, "Client", FakeClient)
    profile = model_client.extract_profile(document)

    assert profile.personal_information.full_name == "JESSICA CLAIRE"
    assert profile.personal_information.emails == ["jessica@example.com"]
    assert [skill.raw_name for skill in profile.skills] == ["Python"]
    assert any(
        "skills[1].raw_name" in warning
        for warning in profile.extraction_warnings
    )
    assert len(calls) == 8
    assert all(call[0] == settings.vllm_base_url + "/chat/completions" for call in calls)
    assert all(
        call[1]["json"]["response_format"]["type"] == "json_schema"
        for call in calls
    )
    first_prompt = calls[0][1]["json"]["messages"]
    assert first_prompt[0]["content"] == model_client.EXTRACTION_POLICY
    assert "Section: contact_header. Compact JSON, no indentation." in first_prompt[1]["content"]
    assert "INDEXED SOURCE:\n[1] JESSICA CLAIRE" in first_prompt[1]["content"]
    assert all(call[1]["json"]["max_tokens"] == 1024 for call in calls)
