from thesis_backend.models import Application, CVDocument, ExtractionJob
from thesis_backend.services import extraction


def profile(name, email):
    return {
        "personal_information": {
            "full_name": name,
            "emails": [email],
            "phones": [],
        }
    }


def candidate_with_cv(client, name="Ada Lovelace", email="ada@example.test"):
    candidate = client.post(
        "/api/candidates", json={"profile": profile(name, email)}
    ).json()
    document = client.post(
        f"/api/candidates/{candidate['id']}/documents",
        files={"file": (f"{name}.txt", f"candidate cv {name}".encode(), "text/plain")},
    ).json()
    return candidate, document


def open_job(client, title="Backend Engineer"):
    job = client.post("/api/jobs", json={"title": title}).json()
    client.post(
        f"/api/jobs/{job['id']}/requirements",
        json={"category": "skill", "label": "Python"},
    )
    return client.post(f"/api/jobs/{job['id']}/open").json()


def create_application(client, job, candidate, document):
    return client.post(
        f"/api/jobs/{job['id']}/applications",
        json={
            "candidate_id": candidate["id"],
            "cv_document_id": document["id"],
            "source": "Referral",
        },
    )


def stage(client, job, name):
    return next(
        item
        for item in client.get(f"/api/jobs/{job['id']}/stages").json()
        if item["name"] == name
    )


def reason(client, outcome):
    return client.get(
        "/api/disposition-reasons", params={"outcome": outcome}
    ).json()[0]


def test_next_step_rejects_skips_and_stale_stage_without_extra_history(app_client):
    client, _, _ = app_client
    job = open_job(client)
    candidate, document = candidate_with_cv(client)
    created = create_application(client, job, candidate, document).json()
    initial = created["current_stage"]["id"]
    screening = stage(client, job, "Screening")["id"]
    offer = stage(client, job, "Offer")["id"]
    base = f"/api/applications/{created['id']}"
    def move(target):
        return client.post(base + "/stage", json={
            "stage_id": target, "expected_stage_id": initial, "next_only": True,
        })

    assert move(offer).status_code == 409
    assert move(screening).status_code == 200
    assert move(screening).status_code == 409
    history = client.get(base + "/history").json()
    assert [event["event_type"] for event in history].count("moved") == 1

    client.post(base + "/reject", json={"reason_id": reason(client, "rejected")["id"]})
    endpoint = f"/api/jobs/{job['id']}/applications"
    assert client.get(endpoint, params={"status": "completed"}).json()["total"] == 1
    assert client.get(endpoint, params={"status": "active"}).json()["total"] == 0


def test_application_creation_listing_and_independent_job_stages(app_client):
    client, _, _ = app_client
    candidate, document = candidate_with_cv(client)
    first_job = open_job(client)
    second_job = open_job(client, "Data Engineer")

    first = create_application(client, first_job, candidate, document)
    second = create_application(client, second_job, candidate, document)
    assert first.status_code == second.status_code == 201
    assert first.json()["status"] == "active"
    assert first.json()["current_stage"]["name"] == "Application Review"
    assert first.json()["cv_document"]["filename"] == "Ada Lovelace.txt"

    interview = stage(client, first_job, "Interview")
    changed = client.post(
        f"/api/applications/{first.json()['id']}/stage",
        json={"stage_id": interview["id"]},
    )
    assert changed.status_code == 200
    assert changed.json()["current_stage"]["name"] == "Interview"
    other = client.get(f"/api/applications/{second.json()['id']}").json()
    assert other["current_stage"]["name"] == "Application Review"

    job_page = client.get(
        f"/api/jobs/{first_job['id']}/applications",
        params={"stage_id": interview["id"], "q": "Ada"},
    ).json()
    assert job_page["total"] == 1
    assert client.get(
        f"/api/jobs/{first_job['id']}/applications",
        params={"source": "ferr"},
    ).json()["total"] == 1
    assert client.get(
        f"/api/jobs/{first_job['id']}/applications",
        params={"source": "careers page"},
    ).json()["total"] == 0
    candidate_page = client.get(
        f"/api/candidates/{candidate['id']}/applications"
    ).json()
    assert candidate_page["total"] == 2
    global_page = client.get(
        "/api/applications", params={"status": "active", "q": "Ada"}
    ).json()
    assert global_page["total"] == 2
    assert {item["job"]["id"] for item in global_page["items"]} == {
        first_job["id"], second_job["id"]
    }

    jobs = client.get("/api/jobs", params={"page_size": 100}).json()["items"]
    first_summary = next(item for item in jobs if item["id"] == first_job["id"])
    assert first_summary["application_count"] == 1
    assert first_summary["active_application_count"] == 1
    assert sum(item["count"] for item in first_summary["stage_counts"]) == 1

    candidates = client.get("/api/candidates").json()["items"]
    assert candidates[0]["application_count"] == 2
    assert candidates[0]["active_application_count"] == 2


def test_duplicate_wrong_cv_and_closed_job_are_rejected(app_client):
    client, _, _ = app_client
    candidate, document = candidate_with_cv(client)
    other, other_document = candidate_with_cv(
        client, "Grace Hopper", "grace@example.test"
    )
    job = open_job(client)

    created = create_application(client, job, candidate, document)
    assert created.status_code == 201
    duplicate = create_application(client, job, candidate, document)
    assert duplicate.status_code == 409
    assert duplicate.json()["detail"]["application_id"] == created.json()["id"]
    assert duplicate.json()["detail"]["code"] == "duplicate_application"
    wrong_cv = client.post(
        "/api/applications",
        json={
            "candidate_id": other["id"],
            "job_id": job["id"],
            "cv_document_id": document["id"],
        },
    )
    assert wrong_cv.status_code == 409

    client.post(f"/api/jobs/{job['id']}/close")
    assert create_application(client, job, other, other_document).status_code == 409
    draft = client.post("/api/jobs", json={"title": "Draft"}).json()
    assert create_application(client, draft, other, other_document).status_code == 409
    client.post(f"/api/candidates/{other['id']}/archive")
    client.post(f"/api/jobs/{job['id']}/open")
    assert create_application(client, job, other, other_document).status_code == 409


def test_terminal_status_requires_reopen_and_history_is_audited(app_client):
    client, _, _ = app_client
    candidate, document = candidate_with_cv(client)
    job = open_job(client)
    application = create_application(client, job, candidate, document).json()
    ident = application["id"]
    screening = stage(client, job, "Screening")

    assert client.post(
        f"/api/applications/{ident}/stage",
        json={"stage_id": screening["id"]},
    ).status_code == 200
    rejected = client.post(
        f"/api/applications/{ident}/reject",
        json={"reason_id": reason(client, "rejected")["id"]},
    )
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "rejected"
    assert rejected.json()["current_stage"]["name"] == "Screening"

    blocked = client.post(
        f"/api/applications/{ident}/stage",
        json={"stage_id": stage(client, job, "Interview")["id"]},
    )
    assert blocked.status_code == 409
    reopened = client.post(
        f"/api/applications/{ident}/reopen",
        json={"stage_id": screening["id"], "note": "Candidate reconsidered"},
    )
    assert reopened.status_code == 200
    assert reopened.json()["status"] == "active"
    assert reopened.json()["disposition_reason"] is None

    history = client.get(f"/api/applications/{ident}/history").json()
    assert [item["event_type"] for item in history] == [
        "reopened", "rejected", "moved", "created"
    ]
    assert history[1]["disposition_reason_name"]
    before = len(history)
    client.post(
        f"/api/applications/{ident}/stage",
        json={"stage_id": screening["id"]},
    )
    assert len(client.get(f"/api/applications/{ident}/history").json()) == before


def test_change_cv_audits_snapshot_and_conflicts_without_overwriting(app_client):
    client, files, _ = app_client
    candidate, original = candidate_with_cv(client)
    _, other_document = candidate_with_cv(client, "Grace Hopper", "grace@example.test")
    upload = client.post(
        f"/api/candidates/{candidate['id']}/documents",
        files={"file": ("new-cv.txt", b"Updated CV source", "text/plain")},
    )
    assert upload.status_code == 202
    replacement = upload.json()["id"]
    job = open_job(client)
    current = create_application(client, job, candidate, original).json()
    path = f"/api/applications/{current['id']}"
    current = client.get(path).json()

    def change(target, expected=original["id"]):
        return client.patch(path, json={
            "cv_document_id": target, "expected_cv_document_id": expected,
        })

    assert client.patch(path, json={"cv_document_id": replacement}).status_code == 422
    assert change(original["id"]).status_code == 200
    assert change(other_document["id"]).status_code == 409
    assert change("missing").status_code == 404
    assert "being processed" in change(replacement).json()["detail"]
    with extraction.SessionLocal() as db:
        db.get(ExtractionJob, replacement).status = "failed"
        document = db.get(CVDocument, replacement)
        object_key = document.object_key
        db.commit()
    contents = files.pop(object_key)
    missing = change(replacement)
    assert missing.status_code == 409
    assert "original file" in missing.json()["detail"]
    assert [item["event_type"] for item in client.get(f"{path}/history").json()] == ["created"]
    files[object_key] = contents

    assert client.post(f"/api/jobs/{job['id']}/pause").status_code == 200
    response = change(replacement)
    assert response.status_code == 200, response.text
    updated = response.json()
    assert updated["cv_document"] == {"id": replacement, "filename": "new-cv.txt"}
    for field in ("current_stage", "status", "applied_at", "stage_changed_at", "status_changed_at"):
        assert updated[field] == current[field]
    assert client.get(f"/api/documents/{original['id']}/original").status_code == 200
    assert client.get(f"/api/documents/{replacement}/original").content == contents
    stale = change(replacement)
    assert stale.status_code == 409
    assert stale.json()["detail"]["code"] == "cv_changed"
    assert change(replacement, expected=replacement).status_code == 200
    history = client.get(f"{path}/history").json()
    assert [item["event_type"] for item in history] == ["cv_changed", "created"]
    assert history[0]["from_cv_document_id"] == original["id"]
    assert history[0]["from_cv_filename"] == "Ada Lovelace.txt"
    assert history[0]["to_cv_document_id"] == replacement
    assert history[0]["to_cv_filename"] == "new-cv.txt"

    assert client.post(f"/api/jobs/{job['id']}/close").status_code == 200
    assert change(original["id"], expected=replacement).status_code == 409
    assert client.patch(path, json={"source": "Manual"}).json()["source"] == "Manual"
    assert client.post(f"/api/jobs/{job['id']}/open").status_code == 200
    assert client.post(
        f"{path}/reject", json={"reason_id": reason(client, "rejected")["id"]}
    ).status_code == 200
    assert change(original["id"], expected=replacement).status_code == 409


def test_legacy_application_can_select_first_cv(app_client):
    client, _, _ = app_client
    candidate, document = candidate_with_cv(client)
    job = open_job(client)
    application = create_application(client, job, candidate, document).json()
    path = f"/api/applications/{application['id']}"
    with extraction.SessionLocal() as db:
        db.get(Application, application["id"]).cv_document_id = None
        db.delete(db.get(ExtractionJob, document["id"]))
        db.commit()

    result = client.patch(path, json={
        "cv_document_id": document["id"], "expected_cv_document_id": None,
    })
    assert result.status_code == 200, result.text
    event = client.get(f"{path}/history").json()[0]
    assert event["event_type"] == "cv_changed"
    assert event["from_cv_document_id"] is None
    assert event["to_cv_document_id"] == document["id"]


def test_manual_application_can_start_without_cv_and_attach_it_later(app_client):
    client, _, _ = app_client
    job = open_job(client)
    endpoint = f"/api/jobs/{job['id']}/applications"
    assert client.post(endpoint, json={"phone": "1234"}).status_code == 422

    created = client.post(endpoint, json={
        "full_name": "Test Candidate", "email": "test-candidate@example.test",
        "source": "Referral",
    })
    assert created.status_code == 201, created.text
    application = created.json()
    assert application["cv_document"] is None
    assert application["current_stage"]["name"] == "Application Review"

    duplicate = client.post(endpoint, json={"email": "TEST-CANDIDATE@example.test"})
    assert duplicate.status_code == 409
    assert duplicate.json()["detail"]["candidate_ids"] == [application["candidate"]["id"]]

    imported = client.post(
        "/api/extractions/import",
        data={"profile": "{}", "candidate_id": application["candidate"]["id"]},
        files={"file": ("attached.txt", b"Candidate CV", "text/plain")},
    )
    assert imported.status_code == 201, imported.text
    attached = client.patch(
        f"/api/applications/{application['id']}",
        json={"cv_document_id": imported.json()["document_id"], "expected_cv_document_id": None},
    )
    assert attached.status_code == 200, attached.text
    assert attached.json()["cv_document"]["filename"] == "attached.txt"
    history = client.get(f"/api/applications/{application['id']}/history").json()
    assert any(item["event_type"] == "cv_changed" for item in history)

    client.post(f"/api/jobs/{job['id']}/close")
    assert client.post(endpoint, json={"full_name": "Job closed"}).status_code == 409
    assert client.get("/api/candidates", params={"q": "Job closed"}).json()["total"] == 0


def test_directory_projects_only_the_selected_jobs_application(app_client):
    client, _, _ = app_client
    person = client.post("/api/candidates", json={"profile": profile("Ada", "ada@example.test")}).json()
    other = client.post("/api/candidates", json={"profile": profile("Grace", "grace@example.test")}).json()
    first = open_job(client, "Backend")
    second = open_job(client, "Platform")

    def apply(job, candidate):
        return client.post(f"/api/jobs/{job['id']}/applications",
                           json={"candidate_id": candidate["id"]}).json()

    first_application = apply(first, person)
    second_application = apply(second, person)
    apply(second, other)
    screening = stage(client, first, "Screening")
    assert client.post(f"/api/applications/{first_application['id']}/stage",
                       json={"stage_id": screening["id"]}).status_code == 200

    response = client.get("/api/candidates", params={
        "job_id": first["id"], "stage_id": screening["id"], "page_size": 1,
    }).json()
    assert response["total"] == 1
    assert response["items"][0]["job_application"] == {
        "id": first_application["id"], "stage_id": screening["id"],
        "stage_name": "Screening", "status": "active",
    }
    assert client.get("/api/candidates", params={
        "job_id": second["id"], "stage_id": screening["id"],
    }).json()["total"] == 0
    lookup = client.get("/api/candidates", params={"for_job_id": second["id"], "q": "Ada"}).json()
    assert lookup["items"][0]["job_application"]["id"] == second_application["id"]
    assert client.get("/api/candidates", params={"stage_id": screening["id"]}).status_code == 422


def test_overview_counts_open_initial_steps_and_pending_identity(app_client):
    client, _, _ = app_client
    person = client.post("/api/candidates", json={"profile": profile("Ada", "ada@example.test")}).json()
    active = open_job(client, "Backend")
    paused = open_job(client, "Platform")
    later = open_job(client, "Data")
    applications = [client.post(f"/api/jobs/{job['id']}/applications",
                               json={"candidate_id": person["id"]}).json()
                    for job in (active, paused, later)]
    client.post(f"/api/jobs/{paused['id']}/pause")
    client.post(f"/api/applications/{applications[2]['id']}/stage",
                json={"stage_id": stage(client, later, "Screening")["id"]})
    upload = client.post("/api/extractions", files={"file": ("duplicate.txt", b"another CV", "text/plain")}).json()
    extraction.complete_job(upload["id"], profile("A. Lovelace", "ada@example.test"), 1, .2, .8)

    response = client.get("/api/overview")
    assert response.status_code == 200
    assert response.json() == {"intake": [{
        "job_id": active["id"], "title": "Backend", "stage_id": applications[0]["current_stage"]["id"],
        "stage_name": "Application Review", "count": 1,
    }], "identity_reviews": 1}


def test_bulk_intake_creates_independent_applications_and_rolls_back_stale_selection(app_client):
    client, _, _ = app_client
    job = open_job(client)
    ada, resume = candidate_with_cv(client)
    extraction.complete_job(resume["id"], profile("Ada Lovelace", "ada@example.test"), 1, .2, .8)
    grace = client.post("/api/candidates", json={"profile": profile("Grace", "grace@example.test")}).json()
    third = client.post("/api/candidates", json={"profile": profile("Evelyn", "evelyn@example.test")}).json()
    path = f"/api/jobs/{job['id']}/applications"
    initial = stage(client, job, "Application Review")["id"]
    payload = {"candidates": [
        {"candidate_id": ada["id"], "cv_document_id": resume["id"]},
        {"candidate_id": grace["id"]},
    ]}

    bad = client.post(path + "/bulk-add", json={"candidates": [
        {"candidate_id": ada["id"]}, {"candidate_id": grace["id"], "cv_document_id": resume["id"]},
    ]})
    assert bad.status_code == 409
    assert client.get(path).json()["total"] == 0

    added = client.post(path + "/bulk-add", json=payload)
    assert added.status_code == 201
    assert added.json() == {"created_count": 2, "stage_id": initial}
    applications = client.get(path, params={"stage_id": initial}).json()["items"]
    assert {item["candidate"]["id"] for item in applications} == {ada["id"], grace["id"]}
    assert all([event["event_type"] for event in client.get(
        "/api/applications/" + item["id"] + "/history"
    ).json()] == ["created"] for item in applications)

    stale = client.post(path + "/bulk-add", json={"candidates": [
        {"candidate_id": third["id"]}, {"candidate_id": ada["id"]},
    ]})
    assert stale.status_code == 409
    assert client.get(path).json()["total"] == 2

    assert client.post(f"/api/jobs/{job['id']}/pause").status_code == 200
    assert client.post(path + "/bulk-add", json={"candidates": [{"candidate_id": third["id"]}]}).status_code == 409


def test_bulk_outcome_checks_entire_selection_and_move_history_has_no_note(app_client):
    client, _, _ = app_client
    job = open_job(client)
    path = f"/api/jobs/{job['id']}/applications"
    ids = []
    for name in ("Alice", "Bob"):
        candidate = client.post("/api/candidates", json={"profile": profile(name, f"{name.lower()}@example.test")}).json()
        ids.append(client.post(path, json={"candidate_id": candidate["id"]}).json()["id"])
    initial = stage(client, job, "Application Review")["id"]
    screening = stage(client, job, "Screening")["id"]
    selection = {"application_ids": ids, "expected_stage_ids": dict.fromkeys(ids, initial)}
    assert client.post(path + "/bulk-stage", json={**selection, "stage_id": screening, "note": "extra"}).status_code == 422
    assert client.post(path + "/bulk-stage", json={**selection, "stage_id": screening}).json()["updated_count"] == 2
    for ident in ids:
        event = client.get(f"/api/applications/{ident}/history").json()[0]
        assert event["event_type"] == "moved" and event["note"] is None

    outcome = {**selection, "outcome": "rejected", "reason_id": "rej-qualifications"}
    assert client.post(path + "/bulk-outcome", json=outcome).status_code == 409
    assert all(item["status"] == "active" for item in client.get(path).json()["items"])
    outcome["expected_stage_ids"] = dict.fromkeys(ids, screening)
    assert client.post(path + "/bulk-outcome", json={**outcome, "outcome": "withdrawn"}).status_code == 409
    assert client.post(path + "/bulk-outcome", json=outcome).json() == {"updated_count": 2}
    assert all(item["status"] == "rejected" for item in client.get(path).json()["items"])
