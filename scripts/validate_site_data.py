#!/usr/bin/env python3
"""Validate the local inputs and generated public directory snapshot."""
from __future__ import annotations

import json
import re
import unicodedata
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "site" / "facilities.json"
CATEGORIES = {"private", "public", "unclear", "community"}
SOURCE_TYPES = {
    "official_registry", "government_registry", "government", "government_guidance",
    "government_inspection_listing", "sha_facility_page", "sha_social_worker_handout",
    "official_facility_or_operator", "secondary_local_guide", "secondary_directory", "unknown",
}
ADMISSION_ID = "saskatchewan-special-care-home-admission"
RESOURCE_IDS = {ADMISSION_ID, "regina-palliative-home-care-team", "pasqua-hospital-palliative-care-unit"}


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(f"FAIL: {message}")


def nonblank(value):
    return isinstance(value, str) and bool(value.strip())


def search_term_key(value: str) -> str:
    return " ".join(unicodedata.normalize("NFC", value).lower().split())


def validate_search_terms(item):
    for field in ("alternate_names", "feature_terms"):
        if field not in item:
            continue
        terms = item[field]
        require(isinstance(terms, list) and all(nonblank(term) for term in terms),
                f"{field} must be an array of nonblank strings for {item['id']}")
        keys = {search_term_key(term) for term in terms}
        require(len(keys) == len(terms), f"duplicate {field} for {item['id']}")
        if field == "alternate_names":
            require(search_term_key(item["name"]) not in keys,
                    f"alternate name duplicates the canonical title for {item['id']}")


def calendar_day(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def https_url(value):
    if not nonblank(value) or any(char.isspace() for char in value):
        return False
    try:
        parts = urlsplit(value)
        return parts.scheme == "https" and bool(parts.hostname)
    except ValueError:
        return False


def validate_sources(sources, record_id, *, output=False):
    require(isinstance(sources, list) and bool(sources), f"source evidence required for {record_id}")
    ids = set()
    for index, source in enumerate(sources):
        context = f"{record_id} source {index + 1}"
        require(isinstance(source, dict), f"{context} must be an object")
        require(https_url(source.get("url")), f"{context} URL must be absolute HTTPS")
        require(calendar_day(source.get("retrieved_on")), f"{context} retrieval date missing or invalid")
        require(nonblank(source.get("evidence_excerpt")), f"{context} excerpt missing")
        source_type = source.get("source_type")
        if output or source_type is not None:
            require(nonblank(source_type) and source_type in SOURCE_TYPES,
                    f"{context} source type must be explicit and supported")
        if "id" in source:
            source_id = source["id"]
            require(nonblank(source_id) and source_id not in ids, f"invalid or duplicate source ID {source_id!r} for {record_id}")
            ids.add(source_id)
        if output or "id" in source:
            name_key = "name" if output else "source_name"
            require(nonblank(source.get(name_key)), f"{context} display name missing ({name_key})")
    return ids


def validate_admission_contact(contact, sources, record_id):
    if contact is None:
        return
    require(isinstance(contact, dict), f"admission_contact must be an object for {record_id}")
    require(nonblank(contact.get("label")), f"admission_contact label missing for {record_id}")
    phone = contact.get("phone")
    require(nonblank(phone), f"admission_contact phone missing for {record_id}")
    digits = re.sub(r"\D", "", phone)
    require(len(digits) == 10, f"admission_contact phone must be a 10-digit number for {record_id}")
    require(any(digits in re.sub(r"\D", "", source.get("evidence_excerpt", ""))
                for source in sources),
            f"admission_contact phone lacks matching source evidence for {record_id}")


def validate_references(refs, source_ids, record_id):
    require(isinstance(refs, list) and bool(refs), f"nonempty source references required for {record_id}")
    seen = set()
    for ref in refs:
        require(nonblank(ref) and ref in source_ids, f"unresolved source reference {ref!r} for {record_id}")
        require(ref not in seen, f"duplicate source reference {ref!r} for {record_id}")
        seen.add(ref)


def validate_reports(reports, source_ids, record_id, price):
    require(isinstance(reports, list), f"availability reports must be a list for {record_id}")
    for report in reports:
        require(isinstance(report, dict), f"invalid availability report for {record_id}")
        require(report.get("kind") in ("vacancy", "waitlist"), f"invalid availability report kind for {record_id}")
        require(nonblank(report.get("text")), f"availability report needs claim text for {record_id}")
        if "reported_on" in report:
            require(calendar_day(report["reported_on"]), f"invalid publisher report date for {record_id}")
        if "includes_published_price" in report:
            flag = report["includes_published_price"]
            require(type(flag) is bool, f"invalid report price flag for {record_id}")
            require(not flag or nonblank(price), f"report needs published price for {record_id}")
        validate_references(report.get("source_refs"), source_ids, record_id)


def validate_navigation(resource):
    record_id = resource["id"]
    require(nonblank(resource.get("resource_type")), f"resource_type missing for {record_id}")
    for field in ("service_description", "eligibility_or_access"):
        require(nonblank(resource.get(field)), f"{field} missing for {record_id}")
    ids = validate_sources(resource.get("source_refs"), record_id)
    if record_id == ADMISSION_ID or "waitlist_guidance" in resource or "waitlist_source_ref" in resource:
        require(nonblank(resource.get("waitlist_guidance")), f"wait-list guidance needs text for {record_id}")
        validate_references([resource.get("waitlist_source_ref")], ids, record_id)
        if record_id == ADMISSION_ID:
            require(resource["waitlist_source_ref"] == "provincial-waitlist",
                    f"wait-list guidance must cite provincial-waitlist for {record_id}")


def validate_display(row, sources):
    identifier = row["id"]
    if "contact_fields" in row:
        fields = row["contact_fields"]
        require(isinstance(fields, dict), f"contact_fields must be an object for {identifier}")
        source_ids = {source.get("id") for source in sources if source.get("id")}
        for field in ("phone", "email"):
            entries = fields.get(field, [])
            require(isinstance(entries, list), f"contact_fields.{field} must be a list for {identifier}")
            for entry in entries:
                require(isinstance(entry, dict) and nonblank(entry.get("value")),
                        f"contact_fields.{field} has an invalid value for {identifier}")
                require(entry.get("source_ref") in source_ids,
                        f"contact_fields.{field} has an unresolved source_ref for {identifier}")
                source = next(source for source in sources if source.get("id") == entry["source_ref"])
                excerpt = source.get("evidence_excerpt", "")
                if field == "phone":
                    digits = re.sub(r"\D", "", entry["value"])
                    evidence_digits = re.sub(r"\D", "", excerpt)
                    if len(digits) == 11 and digits.startswith("1"):
                        digits = digits[1:]
                    require(digits and digits in evidence_digits,
                            f"contact_fields.phone value lacks matching source evidence for {identifier}")
                if field == "email":
                    require(re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", entry["value"]),
                            f"contact_fields.email has an invalid address for {identifier}")
                    require(entry["value"].casefold() in excerpt.casefold(),
                            f"contact_fields.email value lacks matching source evidence for {identifier}")
    for container in (row, row.get("registry", {})):
        if "inspection_on" in container:
            require(calendar_day(container["inspection_on"]), f"invalid inspection_on for {identifier}")
    for key in ("service_display", "cost_display", "field_notes"):
        if key not in row:
            continue
        entries = row[key]
        require(isinstance(entries, list) and entries, f"invalid {key} for {identifier}")
        for entry in entries:
            field = "phrase" if key == "service_display" else "text"
            require(isinstance(entry, dict) and nonblank(entry.get(field)), f"invalid {key} {field} for {identifier}")
            if key == "service_display":
                require("note" not in entry or nonblank(entry["note"]), f"blank service note for {identifier}")
            elif key == "cost_display":
                require(entry.get("kind") in ("amount", "range", "note"), f"invalid cost kind for {identifier}")
                if "secondary_directory_date" in entry:
                    require(calendar_day(entry["secondary_directory_date"]), f"invalid secondary_directory_date for {identifier}")
            else:
                require(entry.get("field") in ("address", "phone", "operator", "capacity", "care", "memory"),
                        f"invalid field note for {identifier}")
                validate_references(entry.get("source_urls"), {source["url"] for source in sources}, identifier)


def index_records(records, context):
    require(isinstance(records, list), f"{context} must be a list")
    indexed = {}
    for record in records:
        require(isinstance(record, dict), f"{context} entries must be objects")
        identifier = record.get("id")
        require(nonblank(identifier), f"{context} entry needs a nonblank id")
        require(identifier not in indexed, f"{context} has duplicate ID {identifier}")
        require(nonblank(record.get("name")), f"{context} {identifier} needs a name")
        indexed[identifier] = record
    return indexed


def validate_count(document, key, count, context):
    require(type(document.get(key)) is int and document[key] == count,
            f"{context} {key} must match entries ({count})")


def validate_input(document, filename, collection, kind):
    require(isinstance(document, dict), f"{filename} must be an object")
    require(document.get("schema_version") == "1.0", f"{filename} schema_version must be '1.0'")
    require(calendar_day(document.get("retrieved_on")), f"{filename} retrieved_on is invalid")
    require(nonblank(document.get("geography")), f"{filename} geography missing")
    records = index_records(document.get(collection), f"{filename} {collection}")
    validate_count(document, "record_count", len(records), filename)
    for identifier, record in records.items():
        context = f"{filename} {identifier}"
        if kind in ("private", "public"):
            require(calendar_day(record.get("retrieved_on")), f"{context} retrieved_on is invalid")
        if kind == "navigation":
            validate_navigation(record)
        if kind != "navigation":
            require(nonblank(record.get("record_type")), f"{context} record_type missing")
        if kind == "public":
            validate_admission_contact(record.get("admission_contact"), record.get("source_refs", []), context)
        if kind == "private":
            validate_care_types(record.get("care_type"), context)
        if kind == "pch":
            for key in ("location", "contact", "registry", "care_options"):
                require(isinstance(record.get(key), dict), f"{context} {key} must be an object")
    return records


def validate_care_types(values, context):
    require(isinstance(values, list) and all(nonblank(value) for value in values),
            f"{context} care types must be a list of nonblank strings")


def validate_snapshot(data):
    require(isinstance(data, dict), "snapshot must be an object")
    require(type(data.get("schema_version")) is int and data["schema_version"] == 1,
            "snapshot schema_version must be integer 1")
    for key in ("title", "geography"):
        require(nonblank(data.get(key)), f"snapshot {key} missing")
    require(calendar_day(data.get("retrieved_on")), "snapshot retrieved_on is invalid")
    facilities = index_records(data.get("facilities"), "facilities")
    validate_count(data, "record_count", len(facilities), "snapshot")
    require(len(facilities) >= 60, "expected the research snapshot to contain 60+ records")

    mapped = 0
    source_count = 0
    categories = set()
    for record_id, item in facilities.items():
        validate_search_terms(item)
        for key in ("category_label", "record_type"):
            require(nonblank(item.get(key)), f"{record_id} {key} missing")
        category = item.get("category")
        require(nonblank(category) and category in CATEGORIES, f"invalid category for {record_id}")
        categories.add(category)
        validate_care_types(item.get("care_types"), record_id)
        parent = item.get("parent_facility_id")
        if parent is not None:
            require(nonblank(parent) and parent in facilities and parent != record_id,
                    f"invalid parent_facility_id for {record_id}")
        for key in ("memory_support_evidence", "end_of_life_evidence"):
            value = item.get(key)
            require(value is None or nonblank(value), f"invalid {key} for {record_id}")
            flag = item.get(f"has_{key}")
            require(type(flag) is bool and flag == bool(value), f"{key} flag/evidence mismatch for {record_id}")
        sources = item.get("sources")
        source_ids = validate_sources(sources, record_id, output=True)
        source_count += len(sources)
        methods = item.get("contact_methods", [])
        require(isinstance(methods, list), f"contact_methods must be a list for {record_id}")
        for method in methods:
            require(isinstance(method, dict) and method.get("type") in ("phone", "email") and
                    nonblank(method.get("value")) and nonblank(method.get("source_label")),
                    f"invalid contact method for {record_id}")
            require(method.get("source_ref") in source_ids,
                    f"contact method has an unresolved source_ref for {record_id}")
            cited = next(source for source in sources if source.get("id") == method["source_ref"])
            excerpt = cited.get("evidence_excerpt", "")
            value = method["value"]
            if method["type"] == "phone":
                digits = re.sub(r"\D", "", value)
                if len(digits) == 11 and digits.startswith("1"):
                    digits = digits[1:]
                evidence_digits = re.sub(r"\D", "", excerpt)
                require(digits and digits in evidence_digits,
                        f"contact method phone lacks matching source evidence for {record_id}")
            else:
                require(value.casefold() in excerpt.casefold(),
                        f"contact method email lacks matching source evidence for {record_id}")
        validate_admission_contact(item.get("admission_contact"), sources, record_id)
        validate_display(item, sources)
        validate_reports(item.get("availability_reports", []), source_ids, record_id, item.get("price_as_published"))
        coords = item.get("coordinates")
        if item["id"] == "private-the-williston-harbour-landing":
            require(item.get("address_role") == "leasing", "The Williston needs a leasing address role")
        if "address_role" in item:
            require(item["address_role"] in ("leasing", "administrative"), f"invalid address role for {item['id']}")
            require(nonblank(item.get("address")), f"address role needs a published address for {item['id']}")
            require(nonblank(item.get("mapping_note")), f"address role needs a mapping_note for {item['id']}")
            require(item.get("map_query") is None and coords is None, f"non-care address cannot be geocoded for {item['id']}")
        if coords is None:
            require(nonblank(item.get("mapping_note")), f"unmapped record {record_id} needs a mapping_note")
            continue
        mapped += 1
        require(isinstance(coords, dict), f"coordinates must be an object for {record_id}")
        for key, low, high in (("lat", 50.20, 50.70), ("lon", -105.00, -104.10)):
            value = coords.get(key)
            require(type(value) in (int, float) and low <= value <= high,
                    f"{record_id} coordinates {key} outside Regina review bounds")
        require(coords.get("precision") in ("address_or_building", "named_place", "street_or_area_approximation"),
                f"map precision not labelled for {record_id}")
        require(calendar_day(coords.get("retrieved_on")), f"invalid geocode retrieval date for {record_id}")

    validate_count(data, "mapped_count", mapped, "snapshot")
    require(categories == CATEGORIES, "all care-setting categories should remain represented")
    resources = index_records(data.get("navigation_resources"), "navigation resources")
    require(RESOURCE_IDS <= resources.keys(), f"missing navigation resources: {sorted(RESOURCE_IDS - resources.keys())}")
    for resource in resources.values():
        validate_navigation(resource)
    guides = data.get("source_guides")
    require(isinstance(guides, list) and bool(guides), "source_guides must be a nonempty list")
    for index, guide in enumerate(guides):
        require(isinstance(guide, dict) and nonblank(guide.get("label")) and https_url(guide.get("url")),
                f"source_guides entry {index + 1} needs a label and absolute HTTPS URL")
    return len(facilities), mapped, source_count


def validate_against_inputs(snapshot, expected):
    require(snapshot["retrieved_on"] == expected["retrieved_on"],
            "snapshot retrieved_on must equal the latest input snapshot date")
    for collection in ("facilities", "navigation_resources"):
        actual_rows = index_records(snapshot[collection], collection)
        expected_rows = index_records(expected[collection], collection)
        missing = sorted(expected_rows.keys() - actual_rows.keys())
        extra = sorted(actual_rows.keys() - expected_rows.keys())
        require(not (missing or extra), f"{collection} IDs differ from inputs: missing {missing}, unexpected {extra}")
        for identifier, row in expected_rows.items():
            actual = actual_rows[identifier]
            for field in sorted(row.keys() | actual.keys()):
                require(field in row and field in actual and actual[field] == row[field],
                        f"{collection} {identifier}.{field} differs from rebuilt inputs")


def main() -> None:
    from build_site_data import build_snapshot

    snapshot = read_json(DATA_PATH)
    facilities, mapped, source_count = validate_snapshot(snapshot)
    validate_against_inputs(snapshot, build_snapshot(ROOT / "data"))
    print(f"PASS: {facilities} unique listings; {mapped} mapped; {source_count} source excerpts; input and output checks passed.")


def read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise SystemExit(f"FAIL: {path}: {error}") from error


if __name__ == "__main__":
    main()
