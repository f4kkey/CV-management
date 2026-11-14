from thesis_backend.services.adapter_mapper import map_adapter_payload


def test_adapter_payload_maps_to_public_schema():
    payload = {
        "first_name": "Jessica",
        "last_name": "Claire",
        "email": "jessica@example.com",
        "skills": [{"skill_name": "Python", "level": 4}],
        "experiences": [
            {
                "company_name": "Example Company",
                "job": "Developer",
                "date_from": "2020",
                "date_to": "2022",
                "country_name": "USA",
                "description_line_ranges": [[10, 12]],
            }
        ],
        "educations": [
            {
                "name": "Example University",
                "degree": "Bachelor",
                "programme": "Computer Science",
                "date_from": "2016",
                "date_to": "2020",
            }
        ],
        "projects": [
            {
                "title": "Resume Parser",
                "summary_line_range": [20, 22],
                "used_technologies": ["Python"],
            }
        ],
    }

    result = map_adapter_payload(payload)

    assert result["personal_information"]["full_name"] == "Jessica Claire"
    assert result["personal_information"]["emails"] == [
        "jessica@example.com"
    ]
    assert result["skills"] == ["Python"]

    experience = result["work_experience"][0]
    assert experience["company"] == "Example Company"
    assert experience["job_title"] == "Developer"
    assert experience["start_date"] == "2020"
    assert experience["end_date"] == "2022"
    assert experience["description_line_ranges"] == [[10, 12]]

    education = result["education"][0]
    assert education["institution"] == "Example University"
    assert education["start_date"] == "2016"
    assert education["end_date"] == "2020"
    assert "location" not in education

    project = result["projects"][0]
    assert project["name"] == "Resume Parser"
    assert project["description_line_range"] == [20, 22]
