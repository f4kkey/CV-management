from thesis_backend.models import CVDocument
from thesis_backend.services import extraction


def profile(name="Ada Lovelace", email="ada@example.test"):
    return {
        "personal_information": {
            "full_name": name,
            "emails": [email] if email else [],
            "phones": ["+44 20 1234 5678"],
            "location": "London",
        },
        "summary": "Analytical engineer",
        "skills": [{"raw_name": "Python"}, {"raw_name": "SQL"}],
        "work_experience": [
            {"job_title": "Engineer", "company": "Analytical Engines", "is_current": True}
        ],
    }


def test_candidate_profile_history_search_notes_and_archive(app_client):
    client, _, _ = app_client
    created = client.post("/api/candidates", json={"profile": profile()})
    assert created.status_code == 201
    candidate = created.json()
    candidate_id = candidate["id"]
    assert candidate["profile_version"] == 1

    page = client.get("/api/candidates", params={"q": "Python"}).json()
    assert page["total"] == 1
    assert page["items"][0]["full_name"] == "Ada Lovelace"

    updated_profile = profile(name="Augusta Ada King")
    updated = client.patch(
        f"/api/candidates/{candidate_id}/profile",
        json={"profile": updated_profile, "profile_version": 1},
    )
    assert updated.status_code == 200
    assert updated.json()["profile_version"] == 2
    assert updated.json()["full_name"] == "Augusta Ada King"
    conflict = client.patch(
        f"/api/candidates/{candidate_id}/profile",
        json={"profile": updated_profile, "profile_version": 1},
    )
    assert conflict.status_code == 409
    revisions = client.get(f"/api/candidates/{candidate_id}/revisions").json()
    assert [item["version"] for item in revisions] == [2, 1]

    note = client.post(
        f"/api/candidates/{candidate_id}/notes",
        json={"body": " Strong portfolio "},
    )
    assert note.status_code == 201
    assert note.json()["body"] == "Strong portfolio"
    assert client.post(f"/api/candidates/{candidate_id}/archive").status_code == 200
    assert client.get("/api/candidates").json()["total"] == 0
    assert client.get("/api/candidates", params={"archived": True}).json()["total"] == 1
    assert client.post(f"/api/candidates/{candidate_id}/restore").status_code == 200


def test_existing_candidate_upload_does_not_replace_profile(app_client):
    client, _, data_dir = app_client
    candidate = client.post("/api/candidates", json={"profile": profile()}).json()
    upload = client.post(
        f"/api/candidates/{candidate['id']}/documents",
        files={"file": ("new.txt", b"new CV", "text/plain")},
    )
    assert upload.status_code == 202
    ident = upload.json()["id"]
    extraction.complete_job(ident, profile(name="Changed by extraction"), 1, .2, .8)
    detail = client.get(f"/api/candidates/{candidate['id']}").json()
    assert detail["full_name"] == "Ada Lovelace"
    assert detail["profile_version"] == 1
    assert detail["documents"][0]["profile"]["personal_information"]["full_name"] == "Changed by extraction"


def test_contact_match_waits_for_recruiter_assignment(app_client):
    client, _, _ = app_client
    candidate = client.post("/api/candidates", json={"profile": profile()}).json()
    queued = client.post(
        "/api/extractions",
        files={"file": ("possible-duplicate.txt", b"another CV", "text/plain")},
    ).json()
    extraction.complete_job(queued["id"], profile(name="A. Lovelace"), 1, .2, .8)
    with extraction.SessionLocal() as db:
        document = db.get(CVDocument, queued["id"])
        assert document.candidate_id is None
        assert document.candidate_match_status == "needs_review"
        assert document.candidate_match_ids == [candidate["id"]]

    assigned = client.post(
        f"/api/documents/{queued['id']}/assign",
        json={"candidate_id": candidate["id"]},
    )
    assert assigned.status_code == 200
    assert assigned.json()["documents"][0]["candidate_match_status"] == "assigned"


def test_delete_candidate_preserves_cv_document(app_client):
    client, _, _ = app_client
    candidate = client.post("/api/candidates", json={"profile": profile()}).json()
    upload = client.post(
        f"/api/candidates/{candidate['id']}/documents",
        files={"file": ("saved.txt", b"saved CV", "text/plain")},
    )
    assert upload.status_code == 202

    deleted = client.delete(f"/api/candidates/{candidate['id']}")
    assert deleted.status_code == 204
    assert client.get(f"/api/candidates/{candidate['id']}").status_code == 404

    with extraction.SessionLocal() as db:
        document = db.get(CVDocument, upload.json()["id"])
        assert document is not None
        assert document.candidate_id is None
        assert document.candidate_match_status == "unassigned"


def test_delete_candidate_with_application_is_rejected(app_client):
    client, _, _ = app_client
    candidate = client.post("/api/candidates", json={"profile": profile()}).json()
    document = client.post(
        f"/api/candidates/{candidate['id']}/documents",
        files={"file": ("application.txt", b"candidate CV", "text/plain")},
    ).json()
    job = client.post("/api/jobs", json={"title": "Backend Engineer"}).json()
    client.post(
        f"/api/jobs/{job['id']}/requirements",
        json={"category": "skill", "label": "Python"},
    )
    client.post(f"/api/jobs/{job['id']}/open")
    application = client.post(
        f"/api/jobs/{job['id']}/applications",
        json={"candidate_id": candidate["id"], "cv_document_id": document["id"]},
    )
    assert application.status_code == 201

    deleted = client.delete(f"/api/candidates/{candidate['id']}")
    assert deleted.status_code == 409
    assert "job applications" in deleted.json()["detail"]
    assert client.get(f"/api/candidates/{candidate['id']}").status_code == 200


def test_cv_library_filters_before_pagination_and_searches_candidate_name(app_client):
    client, _, _ = app_client
    candidate = client.post("/api/candidates", json={"profile": profile()}).json()
    assigned = client.post(f"/api/candidates/{candidate['id']}/documents",
                           files={"file": ("original.txt", b"selected CV", "text/plain")}).json()
    review = client.post("/api/extractions",
                         files={"file": ("possible-match.txt", b"other CV", "text/plain")}).json()
    extraction.complete_job(review["id"], profile(name="A. Lovelace"), 1, .2, .8)
    response = client.get("/api/extractions/library", params={"status": "needs_review", "page_size": 1})
    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert [item["id"] for item in response.json()["items"]] == [review["id"]]
    match = client.get("/api/extractions/library", params={"q": "Ada Lovelace"}).json()
    assert match["total"] == 1
    assert [item["id"] for item in match["items"]] == [assigned["id"]]
    assert match["items"][0]["candidate_name"] == "Ada Lovelace"
    assert client.get("/api/extractions").json()
