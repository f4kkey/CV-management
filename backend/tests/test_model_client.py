import json

import pytest
from pydantic import SecretStr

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


@pytest.mark.parametrize("provider", ["vllm", "gemini", "groq", "openrouter", "cloudflare"])
def test_extract_profile_calls_selected_provider_and_checks_source(monkeypatch, provider):
    monkeypatch.setattr(settings, "extraction_task_mode", "document")
    monkeypatch.setattr(settings, "extraction_model_provider", provider)
    monkeypatch.setattr(settings, "gemini_model_name", "gemini-3.1-flash-lite")
    monkeypatch.setattr(settings, "gemini_api_key", SecretStr("gemini-test-key"))
    monkeypatch.setattr(settings, "groq_api_key", SecretStr("groq-test-key"))
    monkeypatch.setattr(settings, "openrouter_api_key", SecretStr("openrouter-test-key"))
    monkeypatch.setattr(settings, "cloudflare_api_token", SecretStr("cloudflare-test-key"))
    monkeypatch.setattr(settings, "cloudflare_account_id", "a" * 32)
    monkeypatch.setattr(settings, "vllm_api_key", "vllm-test-key")
    monkeypatch.setattr(settings, "vllm_model_profile", "qwen3")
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
    headers = {}

    class Response:
        status_code = 200

        def __init__(self, content):
            self.content = content

        def raise_for_status(self):
            pass

        def json(self):
            if provider == "cloudflare":
                return {"success": True, "result": {"response": self.content}}
            return {
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {"content": json.dumps(self.content)},
                    }
                ]
            }

    def request_schema(request):
        schema = request["response_format"]["json_schema"]
        return schema if provider == "cloudflare" else schema["schema"]

    def fake_post(url, **kwargs):
        calls.append((url, kwargs))
        schema = request_schema(kwargs["json"])
        properties = schema["properties"]
        if "first_name" in properties:
            return Response(
                {
                    "first_name": "JESSICA",
                    "last_name": "CLAIRE",
                    "email": "jessica@example.com",
                    "skills": [
                        {"skill_name": "Python", **({"level": None} if provider == "groq" else {})},
                        {"skill_name": "hallucinated"},
                    ],
                }
            )
        return Response({})

    class FakeClient:
        def __init__(self, **kwargs):
            headers.update(kwargs["headers"])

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
    assert len(calls) == 4
    endpoints = {
        "vllm": settings.vllm_base_url.rstrip("/") + "/chat/completions",
        "gemini": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        "groq": "https://api.groq.com/openai/v1/chat/completions",
        "openrouter": "https://openrouter.ai/api/v1/chat/completions",
        "cloudflare": (
            "https://api.cloudflare.com/client/v4/accounts/"
            + "a" * 32 + "/ai/run/" + settings.cloudflare_model_name
        ),
    }
    endpoint = endpoints[provider]
    assert headers["Authorization"] == f"Bearer {provider}-test-key"
    if provider == "cloudflare":
        assert all("model" not in call[1]["json"] for call in calls)
    else:
        assert all(
            call[1]["json"]["model"] == getattr(settings, f"{provider}_model_name")
            for call in calls
        )
    assert all(call[0] == endpoint for call in calls)
    assert all(
        call[1]["json"]["response_format"]["type"] == "json_schema"
        for call in calls
    )
    basic_call = next(
        call
        for call in calls
        if "first_name" in request_schema(call[1]["json"])["properties"]
    )
    basic_prompt = basic_call[1]["json"]["messages"]
    assert basic_prompt[0]["content"] == model_client.EXTRACTION_POLICY
    assert (
        "Section: basic_profile. Compact JSON, no indentation."
        in basic_prompt[1]["content"]
    )
    assert "INDEXED SOURCE:\n[1] JESSICA CLAIRE" in basic_prompt[1]["content"]
    basic_request = basic_call[1]["json"]
    schema = request_schema(basic_request)["properties"]
    if provider != "vllm":
        assert schema["about_line_range"]["type"] == ["array", "null"]
        assert schema["about_line_range"]["minItems"] == schema["about_line_range"]["maxItems"] == 2
        assert "maxItems" not in schema["skills"]
        assert all(call[1]["json"]["max_tokens"] == 2048 for call in calls)
        if provider == "gemini":
            assert basic_request["reasoning_effort"] == "minimal"
        elif provider == "groq":
            assert basic_request["reasoning_effort"] == "low"
            assert basic_request["reasoning_format"] == "hidden"
        elif provider == "openrouter":
            assert basic_request["reasoning"] == {"enabled": False}
            assert basic_request["provider"] == {
                "require_parameters": True, "allow_fallbacks": False,
            }
        for field in ("chat_template_kwargs", "top_k", "min_p", "seed", "repetition_penalty"):
            assert field not in basic_request
    else:
        assert schema["skills"]["maxItems"] == 64
        assert all(call[1]["json"]["max_tokens"] == 1024 for call in calls)
        assert all(
            call[1]["json"]["chat_template_kwargs"] == {"enable_thinking": False}
            for call in calls
        )


def test_qwen25_uses_deterministic_non_thinking_parameters(monkeypatch):
    monkeypatch.setattr(settings, "vllm_model_profile", "qwen25")

    parameters = model_client.generation_parameters()

    assert parameters == {
        "temperature": 0.0,
        "seed": 0,
        "repetition_penalty": 1.05,
    }


def test_qwen3_uses_its_notebook_parameters(monkeypatch):
    monkeypatch.setattr(settings, "vllm_model_profile", "qwen3")

    parameters = model_client.generation_parameters()

    assert parameters == {
        "temperature": 0.7,
        "top_p": 0.8,
        "top_k": 20,
        "min_p": 0.0,
        "seed": 0,
        "repetition_penalty": 1.05,
        "chat_template_kwargs": {"enable_thinking": False},
    }
