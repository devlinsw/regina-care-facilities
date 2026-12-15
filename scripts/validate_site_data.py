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
        if "id" in source:
            source_id = source["id"]
            require(nonblank(source_id) and source_id not in ids, f"invalid or duplicate source ID {source_id!r} for {record_id}")
            ids.add(source_id)
        if output or "id" in source:
            name_key = "name" if output else "source_name"
            require(nonblank(source.get(name_key)), f"{context} display name missing ({name_key})")
    return ids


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
    require(any(nonblank(resource.get(key)) for key in ("service_description", "eligibility_or_access")),
            f"resource description or access text required for {record_id}")
    ids = validate_sources(resource.get("source_refs"), record_id)
    if record_id == ADMISSION_ID or "waitlist_guidance" in resource or "waitlist_source_ref" in resource:
        require(nonblank(resource.get("waitlist_guidance")), f"wait-list guidance needs text for {record_id}")
        validate_references([resource.get("waitlist_source_ref")], ids, record_id)


def main() -> None:
    data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    require(calendar_day(data.get("retrieved_on")), "snapshot date missing or invalid")
    facilities = data["facilities"]
    ids = [item["id"] for item in facilities]
    require(len(ids) == len(set(ids)), "facility IDs must be unique")
    require(data["record_count"] == len(facilities), "record_count must match facilities")
    require(data["mapped_count"] == sum(bool(item.get("coordinates")) for item in facilities), "mapped_count must match coordinates")
    require(len(facilities) >= 60, "expected the research snapshot to contain 60+ records")

    mapped = 0
    source_count = 0
    for item in facilities:
        require(item.get("name") and item.get("category_label"), f"record {item['id']} needs a name and category")
        validate_search_terms(item)
        require(item["category"] in {"private", "public", "unclear", "community"}, f"invalid category for {item['id']}")
        require(isinstance(item.get("sources"), list) and item["sources"], f"record {item['id']} needs source evidence")
        require(item.get("has_memory_support_evidence") == bool(item.get("memory_support_evidence")), f"memory flag/evidence mismatch for {item['id']}")
        require(item.get("has_end_of_life_evidence") == bool(item.get("end_of_life_evidence")), f"end-of-life flag/evidence mismatch for {item['id']}")
        source_count += len(item["sources"])
        source_ids = validate_sources(item["sources"], item["id"])
        validate_reports(item.get("availability_reports", []), source_ids, item["id"])
        coords = item.get("coordinates")
        if item["id"] == "private-the-williston-harbour-landing":
            require(item.get("address_role") == "leasing", "The Williston needs a leasing address role")
        if "address_role" in item:
            require(item["address_role"] in ("leasing", "administrative"), f"invalid address role for {item['id']}")
            require(nonblank(item.get("address")), f"address role needs a published address for {item['id']}")
            require(nonblank(item.get("mapping_note")), f"address role needs a mapping explanation for {item['id']}")
            require(item.get("map_query") is None and coords is None, f"non-care address cannot be geocoded for {item['id']}")
        if coords:
            mapped += 1
            require(50.20 <= float(coords["lat"]) <= 50.70 and -105.00 <= float(coords["lon"]) <= -104.10, f"map point outside Regina review bounds for {item['id']}")
            require(coords.get("precision") in {"address_or_building", "named_place", "street_or_area_approximation"}, f"map precision not labelled for {item['id']}")
        else:
            require(bool(item.get("mapping_note")), f"unmapped record {item['id']} needs an explanation")

    require(mapped == data["mapped_count"], "geocoded point count mismatch")
    require(data.get("navigation_resources"), "navigation resources are required")
    for resource in data["navigation_resources"]:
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
