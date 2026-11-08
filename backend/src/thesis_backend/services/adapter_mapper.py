def nonempty(value):
    return value not in (None, "", [], {})


def map_adapter_payload(payload: dict) -> dict:
    result: dict = {}

    first = payload.get("first_name", "").strip()
    last = payload.get("last_name", "").strip()
    full_name = " ".join(part for part in (first, last) if part)

    personal = {}
    if full_name:
        personal["full_name"] = full_name
    if payload.get("email"):
        personal["emails"] = [payload["email"]]
    if payload.get("phone"):
        personal["phones"] = [payload["phone"]]

    address = payload.get("address") or {}
    location = (
        address.get("region_name")
        or address.get("country_name")
        or ""
    ).strip()
    if location:
        personal["location"] = location

    if personal:
        result["personal_information"] = personal

    if payload.get("about_line_range"):
        result["summary_line_range"] = payload["about_line_range"]

    if "skills" in payload:
        result["skills"] = [
            row["skill_name"]
            for row in payload["skills"]
            if isinstance(row, dict) and row.get("skill_name")
        ]

    if "experiences" in payload:
        result["work_experience"] = [
            {
                key: value
                for key, value in {
                    "company": row.get("company_name"),
                    "job_title": row.get("job"),
                    "start_date": row.get("date_from"),
                    "end_date": row.get("date_to"),
                    "location": row.get("country_name"),
                    "description_line_ranges": row.get(
                        "description_line_ranges", []
                    ),
                }.items()
                if nonempty(value)
            }
            for row in payload["experiences"]
            if isinstance(row, dict)
        ]

    if "educations" in payload:
        result["education"] = [
            {
                key: value
                for key, value in {
                    "institution": row.get("name"),
                    "degree": row.get("degree"),
                    "field_of_study": row.get("programme"),
                    "location": (
                        row.get("location")
                        or row.get("country_name")
                    ),
                    "start_date": row.get("date_from"),
                    "end_date": row.get("date_to"),
                }.items()
                if nonempty(value)
            }
            for row in payload["educations"]
            if isinstance(row, dict)
        ]

    if "projects" in payload:
        result["projects"] = [
            {
                key: value
                for key, value in {
                    "name": row.get("title"),
                    "description_line_range": row.get(
                        "summary_line_range"
                    ),
                    "technologies": row.get(
                        "used_technologies", []
                    ),
                }.items()
                if nonempty(value)
            }
            for row in payload["projects"]
            if isinstance(row, dict)
        ]

    if "certificates" in payload:
        result["certifications"] = [
            {
                key: value
                for key, value in {
                    "name": row.get("certificate_name"),
                    "issue_date": row.get("issuing_date"),
                    "expiration_date": row.get("expiring_date"),
                }.items()
                if nonempty(value)
            }
            for row in payload["certificates"]
            if isinstance(row, dict)
        ]

    if "languages" in payload:
        result["languages"] = [
            {"name": row["language_name"]}
            for row in payload["languages"]
            if isinstance(row, dict) and row.get("language_name")
        ]

    return result