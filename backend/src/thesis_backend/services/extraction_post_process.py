"""Copy model-proposed values from source text and reject unsupported values."""

import json
import re

from thesis_backend.schemas.extraction import CvProfile


STRICT_SECTION_ROOTS = {
    "skills",
    "awards",
    "certifications",
    "languages",
    "projects",
}

DATE_FIELDS = {"start_date", "end_date", "issue_date", "expiration_date"}
MONTHS = {
    name: number
    for number, names in enumerate(
        (
            (),
            ("january", "jan"),
            ("february", "feb"),
            ("march", "mar"),
            ("april", "apr"),
            ("may",),
            ("june", "jun"),
            ("july", "jul"),
            ("august", "aug"),
            ("september", "sep", "sept"),
            ("october", "oct"),
            ("november", "nov"),
            ("december", "dec"),
        )
    )
    for name in names
}
MONTH_PATTERN = "|".join(sorted(MONTHS, key=len, reverse=True))


def dates_in(text):
    """Return explicit (year, month, day) values without guessing dates."""
    found = []
    for match in re.finditer(r"\b((?:19|20)\d{2})[-/.](0?[1-9]|1[0-2])(?:[-/.](0?[1-9]|[12]\d|3[01]))?\b", text):
        found.append((int(match[1]), int(match[2]), int(match[3]) if match[3] else None))
    for match in re.finditer(
        rf"\b({MONTH_PATTERN})\.?\s+(?:(0?[1-9]|[12]\d|3[01])(?:st|nd|rd|th)?[,]?\s+)?((?:19|20)\d{{2}})\b",
        text,
        re.IGNORECASE,
    ):
        found.append((int(match[3]), MONTHS[match[1].casefold()], int(match[2]) if match[2] else None))
    for match in re.finditer(r"\b(0?[1-9]|1[0-2])[-/.]((?:19|20)\d{2})\b", text):
        found.append((int(match[2]), int(match[1]), None))
    for match in re.finditer(r"\b((?:19|20)\d{2})\b", text):
        year = int(match[1])
        if not any(item[0] == year for item in found):
            found.append((year, None, None))
    return found


def dates_equivalent(candidate, source):
    proposed = dates_in(candidate)
    observed = dates_in(source)
    for year, month, day in proposed:
        for source_year, source_month, source_day in observed:
            if year != source_year:
                continue
            if month is not None and month != source_month:
                continue
            if day not in (None, 1) and day != source_day:
                continue
            return True
    return False


def allowed_sections(path):
    root = path.split("[", 1)[0].split(".", 1)[0]
    if "description_line_range" in path:
        if root == "work_experience":
            return {"work_experience"}
        if root == "projects":
            return {"projects"}
    if path == "summary_line_range":
        return {"summary"}
    return {
        "skills": {"skills"},
        "awards": {"awards"},
        "certifications": {"certifications"},
        "languages": {"languages"},
        "projects": {"projects"},
    }.get(root)


def context_supported(lines, path):
    allowed = allowed_sections(path)
    if allowed is None:
        return True
    root = path.split("[", 1)[0].split(".", 1)[0]
    if root in STRICT_SECTION_ROOTS:
        return all(line.section in allowed for line in lines)
    return all(line.section is None or line.section in allowed for line in lines)


def source_lines(document):
    return [
        line
        for page in document.pages
        for line in sorted(page.lines, key=lambda item: item.reading_order)
    ]


def folded_source(text):
    """Case/whitespace matching with reversible offsets, not fuzzy matching."""
    characters, offsets = [], []
    for index, character in enumerate(text):
        for folded in " " if character.isspace() else character.casefold():
            if folded == " " and characters and characters[-1] == " ":
                continue
            characters.append(folded)
            offsets.append(index)
    return "".join(characters), offsets


def copy_profile(raw, document):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate JSON key: " + key)
            result[key] = value
        return result

    payload = json.loads(
        raw.strip(),
        object_pairs_hook=unique,
        parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)),
    )
    if not isinstance(payload, dict):
        raise ValueError("Expected a JSON object")

    lines = source_lines(document)
    indexed = [(line, *folded_source(line.text)) for line in lines]
    line_positions = {line.line_id: index for index, line in enumerate(lines)}
    schema = CvProfile.model_json_schema()
    audit = []

    def note(path, kind, reason):
        audit.append({"field": path, "kind": kind, "reason": reason})

    aliases = {
        "CvProfile": {
            "personal_info": "personal_information",
            "contact_information": "personal_information",
            "experience": "work_experience",
            "employment_history": "work_experience",
            "work_history": "work_experience",
            "educations": "education",
            "technical_skills": "skills",
            "certificates": "certifications",
        },
        "PersonalInformation": {
            "name": "full_name",
            "email": "emails",
            "phone": "phones",
            "phone_number": "phones",
            "linked_in_url": "linkedin_url",
            "linkedIn_url": "linkedin_url",
        },
        "WorkExperience": {
            "title": "job_title",
            "position": "job_title",
            "employer": "company",
            "company_name": "company",
            "start": "start_date",
            "end": "end_date",
        },
        "Education": {
            "school": "institution",
            "university": "institution",
            "major": "field_of_study",
            "gpa": "grade",
            "start": "start_date",
            "end": "end_date",
        },
        "Project": {
            "project_name": "name",
            "tech_stack": "technologies",
            "project_url": "url",
        },
        "Certification": {
            "certificate_name": "name",
            "issuing_organization": "issuer",
        },
        "Skill": {"name": "raw_name", "skill": "raw_name"},
        "Language": {"language": "name", "level": "proficiency"},
    }

    def remap(value, title, path):
        result = dict(value)
        for old, new in aliases.get(title, {}).items():
            if old not in result:
                continue
            child = result.pop(old)
            field = f"{path}.{old}" if path else old
            if new not in result or result[new] in (None, "", []):
                result[new] = child
                note(field, "converted", "alias_to_" + new)
            elif child != result[new] and child not in (None, "", []):
                note(field, "rejected", "conflicting_alias_for_" + new)
        return result

    payload = remap(payload, "CvProfile", "")
    personal = payload.get("personal_information")
    contact_aliases = aliases["PersonalInformation"]
    contact_fields = schema["$defs"]["PersonalInformation"]["properties"]
    for key in list(payload):
        destination = contact_aliases.get(key, key)
        if destination not in contact_fields:
            continue
        child = payload.pop(key)
        if personal is None:
            personal = {}
        if not isinstance(personal, dict):
            note(key, "rejected", "invalid_personal_information_container")
            continue
        personal = remap(personal, "PersonalInformation", "personal_information")
        if destination not in personal or personal[destination] in (None, "", []):
            personal[destination] = child
            note(key, "converted", "moved_to_personal_information." + destination)
        elif child != personal[destination] and child not in (None, "", []):
            note(key, "rejected", "conflicting_personal_information." + destination)
    if personal is not None:
        payload["personal_information"] = personal

    def span(bounds, path):
        if bounds is None or bounds == []:
            return None
        if (
            not isinstance(bounds, list)
            or len(bounds) != 2
            or any(type(value) is not int for value in bounds)
            or not 1 <= bounds[0] <= bounds[1] <= len(lines)
        ):
            note(path, "rejected", "invalid_source_line_range")
            return None
        chosen = lines[bounds[0] - 1 : bounds[1]]
        if len({(line.page, line.column) for line in chosen}) > 1:
            note(path, "rejected", "range_crosses_page_or_column")
            return None
        sections = {line.section_id for line in chosen if line.section_id is not None}
        if not context_supported(chosen, path) or len(sections) > 1:
            note(path, "rejected", "range_outside_expected_section")
            return None
        audit.append(
            {
                "field": path,
                "line_ids": [line.line_id for line in chosen],
                "kind": "line_range",
            }
        )
        return "\n".join(line.text for line in chosen)

    def source_value(value, path, allow_award_prefix=True):
        if value is None or value == "":
            return None
        if not isinstance(value, str):
            note(path, "rejected", "expected_source_string")
            return None
        target = folded_source(value)[0].strip()
        if not target:
            return None
        pattern = (r"(?<!\w)" if target[0].isalnum() else "") + re.escape(target)
        pattern += r"(?!\w)" if target[-1].isalnum() else ""
        wrong_context = False
        for line, folded, offsets in indexed:
            match = re.search(pattern, folded)
            if not match:
                continue
            if not context_supported([line], path):
                wrong_context = True
                continue
            start, end = offsets[match.start()], offsets[match.end() - 1] + 1
            audit.append(
                {
                    "field": path,
                    "line_id": line.line_id,
                    "page": line.page,
                    "start": start,
                    "end": end,
                    "section": line.section,
                    "column": line.column,
                    "kind": "source_value",
                }
            )
            return line.text[start:end]

        for page in document.pages:
            ordered = sorted(page.lines, key=lambda item: item.reading_order)
            joined = "\n".join(line.text for line in ordered)
            folded, offsets = folded_source(joined)
            for match in re.finditer(pattern, folded):
                start, end = offsets[match.start()], offsets[match.end() - 1] + 1
                cursor, spans, chosen = 0, [], []
                for line in ordered:
                    left = max(start, cursor)
                    right = min(end, cursor + len(line.text))
                    if left < right:
                        spans.append(
                            {
                                "line_id": line.line_id,
                                "start": left - cursor,
                                "end": right - cursor,
                            }
                        )
                        chosen.append(line)
                    cursor += len(line.text) + 1
                if not context_supported(chosen, path) or len(
                    {line.column for line in chosen}
                ) > 1:
                    wrong_context = True
                    continue
                audit.append(
                    {
                        "field": path,
                        "page": page.page,
                        "spans": spans,
                        "kind": "source_value",
                    }
                )
                return joined[start:end]

        field = path.rsplit(".", 1)[-1]
        if field in DATE_FIELDS:
            root = path.split("[", 1)[0]
            expected_section = {
                "work_experience": "work_experience",
                "education": "education",
                "certifications": "certifications",
            }.get(root)
            for line in lines:
                if expected_section and line.section not in {None, expected_section}:
                    continue
                if dates_equivalent(value, line.text):
                    audit.append(
                        {
                            "field": path,
                            "line_id": line.line_id,
                            "page": line.page,
                            "section": line.section,
                            "column": line.column,
                            "kind": "date_equivalent",
                            "source_text": line.text,
                        }
                    )
                    return value

        # ponytail: recover only explicit year-prefixed award titles. Richer
        # award evidence should use a structured source-reference format.
        prefix = re.fullmatch(
            r"\s*((?:19|20)\d{2})\s*[:\-\u2013\u2014|]\s*(.+)", value
        )
        if (
            allow_award_prefix
            and re.fullmatch(r"awards\[\d+\]", path)
            and prefix
            and sum(any(character.isalpha() for character in word) for word in prefix[2].split())
            >= 2
        ):
            checkpoint = len(audit)
            copied = source_value(prefix[2], path, allow_award_prefix=False)
            if copied is not None:
                audit.append(
                    {
                        "field": path,
                        "kind": "converted",
                        "reason": "award_year_prefix_omitted_title_source_verified",
                        "proposed_value": value,
                        "omitted_year": prefix[1],
                    }
                )
                return copied
            del audit[checkpoint:]
        note(
            path,
            "rejected",
            "outside_expected_section" if wrong_context else "not_supported_by_reader_text",
        )
        return None

    def clean(node, value, path):
        if "$ref" in node:
            node = schema["$defs"][node["$ref"].split("/")[-1]]
        if "anyOf" in node:
            node = next(child for child in node["anyOf"] if child.get("type") != "null")
            if "$ref" in node:
                node = schema["$defs"][node["$ref"].split("/")[-1]]
        if value is None:
            return None

        kind = node.get("type")
        if kind == "string":
            if type(value) is int:
                note(path, "converted", "integer_to_source_checked_string")
                value = str(value)
            if isinstance(value, dict) and len(value) == 1 and next(iter(value)) in {
                "name",
                "raw_name",
            }:
                note(path, "converted", "single_name_object_to_string")
                value = next(iter(value.values()))
            return source_value(value, path)

        if kind == "array":
            if isinstance(value, (str, dict)):
                note(path, "converted", "single_value_to_list")
                value = [value]
            if not isinstance(value, list):
                note(path, "rejected", "expected_list")
                return None
            result, accepted = [], []
            for index, item in enumerate(value):
                checkpoint = len(audit)
                child = clean(node["items"], item, f"{path}[{index}]")
                if child is None or (
                    isinstance(child, dict)
                    and not any(value not in (None, "", [], {}) for value in child.values())
                ):
                    continue
                if path == "work_experience" and child.get("job_title"):
                    prefix = f"{path}[{index}]"
                    evidence = audit[checkpoint:]
                    title_entry = next(
                        (
                            entry for entry in evidence
                            if entry["field"] == prefix + ".job_title"
                            and entry["kind"] == "source_value"
                            and entry.get("line_id")
                        ),
                        None,
                    )
                    title_is_line = False
                    company_is_near = False
                    if title_entry:
                        title_position = line_positions[title_entry["line_id"]]
                        source_line = lines[title_position].text.strip(" \t,.;:|-–—")
                        title_is_line = (
                            folded_source(source_line)[0]
                            == folded_source(child["job_title"])[0]
                        )
                        company_is_near = any(
                            entry["field"] == prefix + ".company"
                            and entry["kind"] == "source_value"
                            and entry.get("line_id") in line_positions
                            and abs(line_positions[entry["line_id"]] - title_position) <= 1
                            for entry in evidence
                        )
                    if not title_is_line and not company_is_near:
                        note(prefix, "rejected", "job_title_not_record_header")
                        continue
                if path in {"skills", "awards"}:
                    candidate = child.get("raw_name") if isinstance(child, dict) else child
                    key = folded_source(candidate)[0].strip()
                    origin = f"{path}[{index}]" + (
                        ".raw_name" if path == "skills" else ""
                    )
                    evidence = next(
                        (
                            entry
                            for entry in reversed(audit)
                            if entry["field"] == origin and entry["kind"] == "source_value"
                        ),
                        {},
                    )
                    duplicate = None
                    for position, (old_key, old_evidence) in enumerate(accepted):
                        same_span = (
                            evidence.get("line_id") is not None
                            and evidence.get("line_id") == old_evidence.get("line_id")
                            and evidence.get("page") == old_evidence.get("page")
                        )
                        contained = (
                            path == "awards"
                            and same_span
                            and (
                                evidence["start"]
                                <= old_evidence["start"]
                                < old_evidence["end"]
                                <= evidence["end"]
                                or old_evidence["start"]
                                <= evidence["start"]
                                < evidence["end"]
                                <= old_evidence["end"]
                            )
                        )
                        if key == old_key or contained:
                            duplicate = position
                            break
                    if duplicate is not None:
                        if path == "awards" and len(key) > len(accepted[duplicate][0]):
                            result[duplicate] = child
                            accepted[duplicate] = (key, evidence)
                        note(
                            origin,
                            "deduplicated",
                            "same_field_duplicate_kept_most_complete_source_value",
                        )
                        continue
                    accepted.append((key, evidence))
                result.append(child)
            return result

        if kind == "object":
            if isinstance(value, str) and node.get("title") in {"Skill", "Language"}:
                key = "raw_name" if node["title"] == "Skill" else "name"
                note(path, "converted", "string_to_" + key + "_object")
                value = {key: value}
            if not isinstance(value, dict):
                note(path, "rejected", "expected_object")
                return None
            value = remap(value, node.get("title"), path)
            result = {}
            for key, child in value.items():
                field = f"{path}.{key}" if path else key
                if key in {"schema_version", "is_current"}:
                    continue
                if key in {
                    "summary",
                    "description",
                    "evidence",
                    "normalized_name",
                    "extraction_warnings",
                }:
                    if child not in (None, [], ""):
                        note(field, "rejected", "generated_prose_or_metadata_not_used")
                    continue
                if key in {
                    "summary_line_range",
                    "description_line_range",
                    "description_line_ranges",
                }:
                    target = "summary" if key == "summary_line_range" else "description"
                    if target not in node["properties"]:
                        note(field, "rejected", "unknown_range_field")
                        continue
                    if node.get("title") == "WorkExperience":
                        ranges = child if key == "description_line_ranges" else [child]
                        if not isinstance(ranges, list) or len(ranges) > 3:
                            note(field, "rejected", "expected_at_most_three_ranges")
                            continue
                        result[target] = [
                            copied
                            for bounds in ranges
                            if (copied := span(bounds, field)) is not None
                        ]
                    elif key != "description_line_ranges":
                        result[target] = span(child, field)
                    else:
                        note(field, "rejected", "expected_single_range")
                    continue
                if key not in node["properties"]:
                    note(field, "rejected", "unknown_field")
                    continue
                copied = clean(node["properties"][key], child, field)
                if copied is not None:
                    result[key] = copied
            if any(key not in result for key in node.get("required", [])):
                note(path, "rejected", "record_missing_required_source_value")
                return None
            return result

        note(path, "rejected", "unexpected_field_type")
        return None

    values = clean(schema, payload, "")
    for job in values.get("work_experience", []):
        job["is_current"] = str(job.get("end_date") or "").strip().casefold() in {
            "present",
            "current",
            "now",
            "至今",
        }
    rejected = [entry for entry in audit if entry["kind"] == "rejected"]
    if rejected:
        values["extraction_warnings"] = [
            f"Rejected {entry['field']}: {entry['reason']}" for entry in rejected
        ]
    return CvProfile.model_validate(values, strict=True), audit
