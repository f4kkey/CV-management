from test_applications_api import candidate_with_cv, create_application, open_job, reason, stage


def test_new_jobs_have_independent_default_pipelines(app_client):
    client, _, _ = app_client
    first = client.post("/api/jobs", json={"title": "Backend Engineer"}).json()
    second = client.post("/api/jobs", json={"title": "Designer"}).json()

    first_stages = client.get(f"/api/jobs/{first['id']}/stages").json()
    second_stages = client.get(f"/api/jobs/{second['id']}/stages").json()
    assert [item["name"] for item in first_stages] == [
        "Application Review", "Screening", "Shortlisted", "Interview", "Offer"
    ]
    assert [item["position"] for item in first_stages] == list(range(5))
    assert sum(item["is_initial"] for item in first_stages) == 1
    assert sum(item["kind"] == "offer" for item in first_stages) == 1
    assert {item["id"] for item in first_stages}.isdisjoint(
        item["id"] for item in second_stages
    )


def test_stage_configuration_guards_and_history_snapshot(app_client):
    client, _, _ = app_client
    job = client.post("/api/jobs", json={"title": "Backend Engineer"}).json()
    created = client.post(
        f"/api/jobs/{job['id']}/stages", json={"name": "Technical Interview"}
    )
    assert created.status_code == 201
    duplicate = client.post(
        f"/api/jobs/{job['id']}/stages", json={"name": " technical  interview "}
    )
    assert duplicate.status_code == 409

    stages = client.get(f"/api/jobs/{job['id']}/stages").json()
    assert client.put(
        f"/api/jobs/{job['id']}/stages/order",
        json={"stage_ids": [stages[0]["id"]]},
    ).status_code == 422
    ids = [item["id"] for item in stages]
    assert client.put(
        f"/api/jobs/{job['id']}/stages/order", json={"stage_ids": list(reversed(ids))}
    ).status_code == 422
    reordered = [ids[0], *reversed(ids[1:-1]), ids[-1]]
    assert client.put(
        f"/api/jobs/{job['id']}/stages/order", json={"stage_ids": reordered}
    ).status_code == 200
    assert [item["id"] for item in client.get(f"/api/jobs/{job['id']}/stages").json()] == reordered

    initial = next(item for item in stages if item["is_initial"])
    offer = next(item for item in stages if item["kind"] == "offer")
    assert client.delete(f"/api/jobs/{job['id']}/stages/{initial['id']}").status_code == 409
    assert client.delete(f"/api/jobs/{job['id']}/stages/{offer['id']}").status_code == 409

    unused = client.post(
        f"/api/jobs/{job['id']}/stages", json={"name": "Reference Check"}
    ).json()
    assert client.delete(
        f"/api/jobs/{job['id']}/stages/{unused['id']}"
    ).status_code == 204

    client.post(
        f"/api/jobs/{job['id']}/requirements",
        json={"category": "skill", "label": "Python"},
    )
    client.post(f"/api/jobs/{job['id']}/open")
    candidate, document = candidate_with_cv(client)
    application = create_application(client, job, candidate, document).json()
    technical = created.json()
    client.post(
        f"/api/applications/{application['id']}/stage",
        json={"stage_id": technical["id"]},
    )
    assert client.delete(f"/api/jobs/{job['id']}/stages/{technical['id']}").status_code == 409
    client.patch(
        f"/api/jobs/{job['id']}/stages/{technical['id']}",
        json={"name": "Engineering Interview"},
    )
    history = client.get(f"/api/applications/{application['id']}/history").json()
    assert history[0]["to_stage_name"] == "Technical Interview"


def test_cross_job_stage_outcomes_hire_and_paused_rules(app_client):
    client, _, _ = app_client
    candidate, document = candidate_with_cv(client)
    job = open_job(client)
    other_job = open_job(client, "Data Engineer")
    application = create_application(client, job, candidate, document).json()

    other_stage = stage(client, other_job, "Screening")
    cross_job = client.post(
        f"/api/applications/{application['id']}/stage",
        json={"stage_id": other_stage["id"]},
    )
    assert cross_job.status_code == 409
    assert client.post(
        f"/api/applications/{application['id']}/hire", json={}
    ).status_code == 409

    offer = stage(client, job, "Offer")
    client.post(
        f"/api/applications/{application['id']}/stage",
        json={"stage_id": offer["id"]},
    )
    hired = client.post(f"/api/applications/{application['id']}/hire", json={})
    assert hired.status_code == 200
    assert hired.json()["status"] == "hired"
    assert hired.json()["current_stage"]["name"] == "Offer"

    second_candidate, second_document = candidate_with_cv(
        client, "Grace Hopper", "grace@example.test"
    )
    client.post(f"/api/jobs/{job['id']}/pause")
    assert create_application(
        client, job, second_candidate, second_document
    ).status_code == 409
    reopened = client.post(
        f"/api/applications/{application['id']}/reopen",
        json={
            "stage_id": stage(client, job, "Screening")["id"],
            "note": "Role reopened",
        },
    )
    assert reopened.status_code == 200

    wrong_reason = reason(client, "withdrawn")
    rejected = client.post(
        f"/api/applications/{application['id']}/reject",
        json={"reason_id": wrong_reason["id"]},
    )
    assert rejected.status_code == 409
    withdrawn = client.post(
        f"/api/applications/{application['id']}/withdraw",
        json={"reason_id": wrong_reason["id"]},
    )
    assert withdrawn.status_code == 200
    assert withdrawn.json()["status"] == "withdrawn"
    assert client.post(
        f"/api/applications/{application['id']}/stage",
        json={"stage_id": stage(client, job, "Interview")["id"]},
    ).status_code == 409
