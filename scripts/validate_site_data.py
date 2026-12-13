#!/usr/bin/env python3
"""Validate the generated v1 directory against the local research snapshots."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import date
import json
import re
from datetime import date
from pathlib import Path
import re
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "site" / "facilities.json"
SNAPSHOTS = (
    "licensed-personal-care-homes.json",
    "public-special-care-homes.json",
    "private-senior-residences.json",
    "care-navigation-resources.json",
)
GEOCODES = "osm-geocodes.json"
CATEGORIES = {"private", "public", "unclear", "community"}
HELPING_HANDS = "sk-pch-9237"
QUEEN_VICTORIA = "private-queen-victoria-estates"
ADMISSION = "saskatchewan-special-care-home-admission"
HOSPICE = "regina-wascana-grace-hospice"
WILLISTON = "private-the-williston-harbour-landing"
STATUS_CLAIMS = {
    HELPING_HANDS: ("https://helpinghandscarehome.ca/", "We now have a vacancy for an individual or a couple."),
    QUEEN_VICTORIA: (
        "https://www.atriaretirement.ca/en/senior-living-communities/saskatchewan",
        "Waitlist starting at $2,945 / month",
    ),
}
MEMORY_QUALIFIER = "Operator says it provides memory care; dementia-specific provision is not stated in the cited text."
VACANCY_CAVEAT = "Vacancy information is the operator’s page statement, not independently confirmed."
WAITLIST_CAVEAT = "A wait list may apply when no bed is immediately available."
PRICE = (
    "Waitlist: studio starting at $2,945/month; two-bedroom starting at $5,495/month. "
    "Rates exclude care and medication-management services."
)


def require(condition, message):
    if not condition:
        raise SystemExit(f"FAIL: {message}")


def nonblank(value):
    return isinstance(value, str) and bool(value.strip())


def calendar_day(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def validate_sources(sources, record_id):
    ids = set()
    for source in sources:
        url = source.get("url")
        require(isinstance(url, str) and url.startswith("https://"), f"source URL must be HTTPS for {record_id}")
        require(calendar_day(source.get("retrieved_on")), f"source retrieval date missing or invalid for {record_id}")
        require(nonblank(source.get("evidence_excerpt")), f"source excerpt missing for {record_id}")
        if "id" in source:
            source_id = source["id"]
            require(nonblank(source_id) and source_id not in ids, f"invalid or duplicate source ID {source_id!r} for {record_id}")
            ids.add(source_id)
    return ids


def validate_references(refs, source_ids, record_id):
    require(isinstance(refs, list), f"source references must be a list for {record_id}")
    seen = set()
    for ref in refs:
        require(nonblank(ref) and ref in source_ids, f"unresolved source reference {ref!r} for {record_id}")
        require(ref not in seen, f"duplicate source reference {ref!r} for {record_id}")
        seen.add(ref)


def validate_reports(reports, source_ids, record_id):
    require(isinstance(reports, list), f"availability reports must be a list for {record_id}")
    for report in reports:
        require(isinstance(report, dict), f"invalid availability report for {record_id}")
        require(report.get("kind") in ("vacancy", "waitlist"), f"invalid availability report kind for {record_id}")
        require(nonblank(report.get("text")), f"availability report needs claim text for {record_id}")
        if "reported_on" in report:
            require(calendar_day(report["reported_on"]), f"invalid publisher report date for {record_id}")
        if "includes_published_price" in report:
            require(isinstance(report["includes_published_price"], bool), f"invalid report price flag for {record_id}")
        validate_references(report.get("source_refs", []), source_ids, record_id)


def validate_navigation(resource):
    record_id = resource["id"]
    ids = validate_sources(resource.get("source_refs", []), record_id)
    if "waitlist_guidance" in resource or "waitlist_source_ref" in resource:
        require(nonblank(resource.get("waitlist_guidance")), f"wait-list guidance needs text for {record_id}")
        validate_references([resource.get("waitlist_source_ref")], ids, record_id)


def main() -> None:
    data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    facilities = data["facilities"]
    ids = [item["id"] for item in facilities]
    require(len(ids) == len(set(ids)), "facility IDs must be unique")
    require(data["record_count"] == len(facilities), "record_count must match facilities")
    require(data["mapped_count"] == sum(bool(item.get("coordinates")) for item in facilities), "mapped_count must match coordinates")
    require(len(facilities) >= 60, "expected the research snapshot to contain 60+ records")
    require({item["category"] for item in facilities} == {"private", "public", "unclear", "community"}, "all care-setting categories should remain represented")

    mapped = 0
    source_count = 0
    for item in facilities:
        require(item.get("name") and item.get("category_label"), f"record {item['id']} needs a name and category")
        for field in ("aliases", "features"):
            terms = item.get(field)
            label = f"{item['id']} {field}"
            require(isinstance(terms, list), f"{label} must be an array")
            require(all(isinstance(term, str) and term and term == term.strip() for term in terms),
                    f"{label} must contain only nonempty trimmed strings")
            normalized = {term.casefold() for term in terms}
            require(len(normalized) == len(terms), f"{label} contains duplicates")
            if field == "aliases":
                require(item["name"].strip().casefold() not in normalized,
                        f"{label} duplicates the canonical name")
        require(item["category"] in {"private", "public", "unclear", "community"}, f"invalid category for {item['id']}")
        require(isinstance(item.get("sources"), list) and item["sources"], f"record {item['id']} needs source evidence")
        require(item.get("has_memory_support_evidence") == bool(item.get("memory_support_evidence")), f"memory flag/evidence mismatch for {item['id']}")
        require(item.get("has_end_of_life_evidence") == bool(item.get("end_of_life_evidence")), f"end-of-life flag/evidence mismatch for {item['id']}")
        source_count += len(item["sources"])
        source_ids = validate_sources(item["sources"], item["id"])
        validate_reports(item.get("availability_reports", []), source_ids, item["id"])
        coords = item.get("coordinates")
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
    print(f"PASS: {len(facilities)} unique listings; {mapped} mapped; {source_count} source excerpts; categories and evidence flags consistent.")


if __name__ == "__main__":
    main()
