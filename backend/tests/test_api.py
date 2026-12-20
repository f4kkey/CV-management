"""API checks isolated from Neon, MinIO, and the host model server."""

import json
from types import SimpleNamespace

import httpx
import pytest
from pydantic import SecretStr

from thesis_backend.config import settings

from thesis_backend.schemas.extraction import CvProfile
from thesis_backend.models import (
    Candidate,
    CandidateProfileRevision,
    CVDocument,
    ExtractionJob,
)
from thesis_backend.services import extraction, model_client


def upload(client, name="cv.txt", content=b"JESSICA CLAIRE\nPython developer"):
    return client.post("/api/extractions", files={"file": (name, content, "text/plain")})


def test_upload_list_original_and_result(app_client, monkeypatch):
    client, files, data_dir = app_client
    response = upload(client)
    assert response.status_code == 202
    job = response.json()
    assert client.get(job["source_url"]).text == "JESSICA CLAIRE\nPython developer"
    assert len(client.get("/api/extractions").json()) == 1

    document = SimpleNamespace(
        pages=[
            SimpleNamespace(
                lines=["text"],
                source_method="native:plain_text",
            )
        ],
        model_dump=lambda mode: {"pages": []},
    )

    def fake_extract(received_document):
        assert received_document is document
        assert extraction.get_job(job["id"])["status"] == "extracting"
        return CvProfile.model_validate(
            {"personal_information": {"full_name": "JESSICA CLAIRE"}}
        )

    monkeypatch.setattr(extraction, "extract_document", lambda *args, **kwargs: document)
    monkeypatch.setattr(extraction, "extract_profile", fake_extract)
    extraction.process(job["id"], data_dir / job["id"] / "original.txt")

    result = client.get(f"/api/extractions/{job['id']}").json()
    assert result["status"] == "complete"
    assert result["profile"]["personal_information"]["full_name"] == "JESSICA CLAIRE"
    with extraction.SessionLocal() as db:
        stored_document = db.get(CVDocument, job["id"])
        assert stored_document.profile == result["profile"]
        assert stored_document.candidate.full_name == "JESSICA CLAIRE"
        assert stored_document.candidate_match_status == "assigned"
        assert db.get(Candidate, stored_document.candidate_id).profile_source == "extraction"
        assert db.query(CandidateProfileRevision).one().source_document_id == stored_document.id
    assert files

    edited = result["profile"]
    edited["personal_information"]["full_name"] = "Jessica Claire"
    saved = client.patch(
        f"/api/extractions/{job['id']}/profile",
        json=edited,
    )
    assert saved.status_code == 200
    assert saved.json()["profile"]["personal_information"]["full_name"] == "Jessica Claire"

    assert client.delete(f"/api/extractions/{job['id']}").status_code == 409


def test_active_extraction_cannot_be_deleted(app_client):
    client, files, data_dir = app_client
    job = upload(client).json()
    response = client.delete(f"/api/extractions/{job['id']}")
    assert response.status_code == 409
    assert client.get(f"/api/extractions/{job['id']}").status_code == 200
    assert files
    assert (data_dir / job["id"]).exists()


@pytest.mark.parametrize(
    ("name", "content", "status"),
    [("cv.exe", b"x", 415), ("cv.txt", b"", 400),
     ("cv.pdf", b"not a pdf", 400), ("cv.txt", b"\xff", 400)],
)
def test_invalid_uploads(app_client, name, content, status):
    client, files, data_dir = app_client
    assert upload(client, name, content).status_code == status
    assert files == {}
    assert list(data_dir.iterdir()) == []


def test_queue_limit(app_client):
    client, _, _ = app_client
    for index in range(4):
        assert upload(client, content=f"CV {index}".encode()).status_code == 202
    assert upload(client, content=b"CV overflow").status_code == 429


def test_exact_file_duplicate_is_rejected(app_client):
    client, _, _ = app_client
    first = upload(client, content=b"same CV")
    second = upload(client, content=b"same CV")
    assert first.status_code == 202
    assert second.status_code == 409
    assert second.json()["detail"]["document_id"] == first.json()["id"]


def test_pipeline_failure_is_recorded(app_client, monkeypatch):
    client, _, data_dir = app_client
    job = upload(client, content=b"CV").json()
    monkeypatch.setattr(
        extraction,
        "extract_document",
        lambda *args, **kwargs: (_ for _ in ()).throw(ValueError("bad file")),
    )
    monkeypatch.setattr(extraction.logger, "exception", lambda *args: None)
    extraction.process(job["id"], data_dir / job["id"] / "original.txt")
    result = client.get(f"/api/extractions/{job['id']}").json()
    assert result["status"] == "failed"
    assert "profile" not in result
    assert client.delete(f"/api/extractions/{job['id']}").status_code == 204


@pytest.mark.parametrize("provider_result", ["ok", "quota", "missing_key", "transient"])
def test_gemini_upload_through_reader_model_and_candidate_matching(
    app_client, monkeypatch, provider_result,
):
    client, _, data_dir = app_client
    monkeypatch.setattr(settings, "extraction_model_provider", "gemini")
    monkeypatch.setattr(settings, "gemini_model_name", "gemini-3.1-flash-lite")
    key = None if provider_result == "missing_key" else SecretStr("mock-gemini-key")
    monkeypatch.setattr(settings, "gemini_api_key", key)
    calls = []
    delays = []
    monkeypatch.setattr(model_client, "sleep", delays.append)

    def handle(request):
        assert request.headers["Authorization"] == "Bearer mock-gemini-key"
        assert request.url.host == "generativelanguage.googleapis.com"
        calls.append(request)
        if provider_result == "quota":
            return httpx.Response(429, json={"error": {"message": "quota exceeded"}})
        body = json.loads(request.content)
        schema = body["response_format"]["json_schema"]["schema"]
        if provider_result == "transient":
            name = body["response_format"]["json_schema"]["name"]
            if name == "cv_experiences":
                task_calls = sum(
                    json.loads(call.content)["response_format"]["json_schema"]["name"] == name
                    for call in calls
                )
                if task_calls <= 2:
                    return httpx.Response(503, json={"error": {"message": "unavailable"}})
        source = body["messages"][1]["content"]
        assert "INDEXED SOURCE:" in source
        assert "[1] JESSICA CLAIRE" in source
        result = {}
        if "first_name" in schema["properties"]:
            result = {
                "first_name": "JESSICA",
                "last_name": "CLAIRE",
                "skills": [{"skill_name": "Python"}, {"skill_name": "Invented"}],
            }
        return httpx.Response(200, json={
            "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(result)}}],
        })

    # Use a real HTTP request encoder without sending applicant data outside the test.
    real_client = httpx.Client

    def mocked_client(**kwargs):
        return real_client(transport=httpx.MockTransport(handle), **kwargs)

    monkeypatch.setattr(model_client.httpx, "Client", mocked_client)
    job = upload(client, content=b"JESSICA CLAIRE\njessica@example.com\n\nSkills\nPython\n").json()
    extraction.process(job["id"], data_dir / job["id"] / "original.txt")
    result = client.get(f"/api/extractions/{job['id']}").json()
    assert len(calls) == {"missing_key": 0, "transient": 6}.get(provider_result, 4)
    assert delays == ([1, 2] if provider_result == "transient" else [])
    if provider_result in {"ok", "transient"}:
        assert result["status"] == "complete"
        assert result["candidate_match_status"] == "assigned"
        profile = result["profile"]
        assert not any(warning.startswith("Task ") for warning in profile["extraction_warnings"])
        assert profile["personal_information"]["full_name"] == "JESSICA CLAIRE"
        assert profile["personal_information"]["emails"] == ["jessica@example.com"]
        assert [skill["raw_name"] for skill in profile["skills"]] == ["Python"]
    else:
        assert result["status"] == "failed"
        assert result["candidate_id"] is None
        assert "profile" not in result


def import_cv(client, profile, *, name="reviewed.txt", content=b"CV source", candidate_id=None):
    data = {"profile": json.dumps(profile)}
    if candidate_id:
        data["candidate_id"] = candidate_id
    return client.post(
        "/api/extractions/import",
        files={"file": (name, content, "text/plain")},
        data=data,
    )


def test_ai_preview_uses_reader_without_saving(app_client, monkeypatch):
    client, files, data_dir = app_client
    calls = []

    def extract(document):
        calls.append(document.prompt_text())
        return CvProfile.model_validate({"personal_information": {"full_name": "AI suggestion"}})

    monkeypatch.setattr(extraction, "extract_profile", extract)
    response = client.post(
        "/api/extractions/preview",
        files={"file": ("draft.txt", b"AI suggestion\nPython", "text/plain")},
    )
    assert response.status_code == 200
    assert response.json()["personal_information"]["full_name"] == "AI suggestion"
    assert len(calls) == 1 and "Python" in calls[0]
    assert client.get("/api/extractions").json() == []
    with extraction.SessionLocal() as db:
        assert db.query(Candidate).count() == db.query(CVDocument).count() == 0
    assert not files
    assert not list(data_dir.iterdir())


def test_manual_import_stores_only_reviewed_details_without_running_ai(app_client, monkeypatch):
    client, files, data_dir = app_client

    def unexpected(*args):
        pytest.fail("A confirmed manual import must not start an extraction")

    monkeypatch.setattr(extraction, "start_job", unexpected)
    monkeypatch.setattr(extraction, "extract_profile", unexpected)
    profile = {"personal_information": {"full_name": "Reviewed Name"}}
    response = import_cv(client, profile, content=b"Name in original")
    assert response.status_code == 201
    job = response.json()
    assert job["status"] == "complete"
    assert "seconds" not in job
    assert client.get(job["source_url"]).text == "Name in original"
    with extraction.SessionLocal() as db:
        doc = db.get(CVDocument, job["id"])
        revision = db.query(CandidateProfileRevision).one()
        assert doc.profile["personal_information"]["full_name"] == "Reviewed Name"
        assert doc.candidate.full_name == "Reviewed Name"
        assert revision.source == "manual"
        assert revision.source_document_id == doc.id
        assert revision.actor_kind == "user" and revision.actor_id
    assert len(files) == 1 and not list(data_dir.iterdir())
    assert import_cv(client, profile, content=b"Name in original").status_code == 409


def test_review_matches_and_attach_existing_candidate(app_client):
    client, files, data_dir = app_client
    contact = {"full_name": "Original Name", "emails": ["match@example.com"]}
    original = import_cv(client, {"personal_information": contact}, content=b"original").json()
    candidate_id = original["candidate_id"]

    matched = import_cv(client, {"personal_information": contact}, content=b"updated").json()
    assert matched["candidate_match_status"] == "needs_review"
    assert matched["candidate_match_ids"] == [candidate_id]
    assert matched["candidate_id"] is None

    edited = {"personal_information": {"full_name": "CV-specific Name"}}
    attached = import_cv(client, edited, content=b"another CV", candidate_id=candidate_id)
    assert attached.status_code == 201
    assert attached.json()["candidate_id"] == candidate_id
    with extraction.SessionLocal() as db:
        candidate = db.get(Candidate, candidate_id)
        doc = db.get(CVDocument, attached.json()["id"])
        assert candidate.full_name == "Original Name"
        assert doc.profile["personal_information"]["full_name"] == "CV-specific Name"
        assert db.query(Candidate).count() == 1
    assert len(files) == 3 and not list(data_dir.iterdir())


def test_import_storage_error_does_not_create_document_or_candidate(app_client, monkeypatch):
    from thesis_backend.services import object_storage

    client, files, data_dir = app_client

    def unavailable(*args):
        raise object_storage.StorageUnavailableError("Storage unavailable.")

    monkeypatch.setattr(object_storage, "store_original", unavailable)
    response = import_cv(client, {"personal_information": {"full_name": "Must roll back"}})
    assert response.status_code == 503
    assert client.get("/api/extractions").json() == []
    with extraction.SessionLocal() as db:
        assert db.query(Candidate).count() == db.query(CVDocument).count() == 0
    assert not files and not list(data_dir.iterdir())
