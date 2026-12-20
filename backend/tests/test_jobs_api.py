def create_job(client, title="Backend Engineer"):
    response = client.post(
        "/api/jobs",
        json={
            "title": title,
            "department": "Engineering",
            "location": "Remote",
            "employment_type": "full_time",
            "minimum_experience": 2,
            "maximum_experience": 5,
            "description": "Build recruitment services.",
        },
    )
    assert response.status_code == 201
    return response.json()


def requirement(label="Python", required=True):
    return {
        "category": "skill",
        "label": label,
        "description": "Demonstrated production experience",
        "required": required,
    }


def test_job_crud_requirements_order_and_lifecycle(app_client):
    client, _, _ = app_client
    job = create_job(client)
    job_id = job["id"]
    assert job["status"] == "draft"
    assert job["requirements"] == []

    opened_without_requirements = client.post(f"/api/jobs/{job_id}/open")
    assert opened_without_requirements.status_code == 200

    python = client.post(
        f"/api/jobs/{job_id}/requirements",
        json=requirement(),
    )
    assert python.status_code == 201
    sql = client.post(
        f"/api/jobs/{job_id}/requirements",
        json=requirement("SQL", required=False),
    )
    assert sql.status_code == 201
    duplicate = client.post(
        f"/api/jobs/{job_id}/requirements",
        json=requirement(" python "),
    )
    assert duplicate.status_code == 409

    detail = client.get(f"/api/jobs/{job_id}").json()
    assert [item["label"] for item in detail["requirements"]] == ["Python", "SQL"]
    assert set(python.json()) == {
        "id", "job_id", "category", "label", "description",
        "required", "position", "created_at", "updated_at",
    }
    updated = client.patch(
        f"/api/jobs/{job_id}/requirements/{sql.json()['id']}",
        json=requirement("SQL", required=False),
    )
    assert updated.json()["position"] == 1

    reordered = client.put(
        f"/api/jobs/{job_id}/requirements/order",
        json={"requirement_ids": [sql.json()["id"], python.json()["id"]]},
    )
    assert reordered.status_code == 200
    assert [item["label"] for item in reordered.json()["requirements"]] == ["SQL", "Python"]

    opened = client.post(f"/api/jobs/{job_id}/open")
    assert opened.status_code == 200
    assert opened.json()["status"] == "open"
    assert client.delete(
        f"/api/jobs/{job_id}/requirements/{python.json()['id']}"
    ).status_code == 204
    deleted_last = client.delete(f"/api/jobs/{job_id}/requirements/{sql.json()['id']}")
    assert deleted_last.status_code == 204
    assert client.post(f"/api/jobs/{job_id}/close").json()["status"] == "closed"
    archived = client.post(f"/api/jobs/{job_id}/archive")
    assert archived.json()["status"] == "archived"
    blocked = client.patch(f"/api/jobs/{job_id}", json={"title": "Changed"})
    assert blocked.status_code == 409
    restored = client.post(f"/api/jobs/{job_id}/restore")
    assert restored.json()["status"] == "draft"


def test_job_search_filters_validation_and_delete_requirement(app_client):
    client, _, _ = app_client
    first = create_job(client, "Backend Engineer")
    second = create_job(client, "Product Designer")
    client.patch(
        f"/api/jobs/{second['id']}",
        json={"department": "Design", "location": "Bangkok"},
    )

    page = client.get("/api/jobs", params={"q": "Backend"}).json()
    assert page["total"] == 1
    assert page["items"][0]["id"] == first["id"]
    design = client.get("/api/jobs", params={"department": "Design"}).json()
    assert design["total"] == 1

    invalid_range = client.patch(
        f"/api/jobs/{first['id']}",
        json={"minimum_experience": 8, "maximum_experience": 2},
    )
    assert invalid_range.status_code == 422
    null_title = client.patch(
        f"/api/jobs/{first['id']}", json={"title": None}
    )
    assert null_title.status_code == 422
    invalid_category = client.post(
        f"/api/jobs/{first['id']}/requirements",
        json={**requirement(), "category": "personality"},
    )
    assert invalid_category.status_code == 422

    created = client.post(
        f"/api/jobs/{first['id']}/requirements",
        json=requirement(),
    ).json()
    deleted = client.delete(
        f"/api/jobs/{first['id']}/requirements/{created['id']}"
    )
    assert deleted.status_code == 204
    assert client.get(f"/api/jobs/{first['id']}").json()["requirements"] == []


def test_job_reorder_requires_complete_unique_set(app_client):
    client, _, _ = app_client
    job = create_job(client)
    first = client.post(
        f"/api/jobs/{job['id']}/requirements",
        json=requirement("Python"),
    ).json()
    client.post(
        f"/api/jobs/{job['id']}/requirements",
        json=requirement("SQL"),
    )
    incomplete = client.put(
        f"/api/jobs/{job['id']}/requirements/order",
        json={"requirement_ids": [first["id"]]},
    )
    assert incomplete.status_code == 422
    duplicate = client.put(
        f"/api/jobs/{job['id']}/requirements/order",
        json={"requirement_ids": [first["id"], first["id"]]},
    )
    assert duplicate.status_code == 422
