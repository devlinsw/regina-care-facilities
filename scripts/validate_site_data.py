#!/usr/bin/env python3
"""Validate the generated v1 directory against the local research snapshots."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import date
import json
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
        raise ValueError(message)


def load(path):
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        raise ValueError(f"{path}: {error}") from error
    require(isinstance(value, dict), f"{path}: expected an object")
    return value


def nonblank(value):
    return isinstance(value, str) and bool(value.strip())


def natural(value):
    return type(value) is int and value >= 0


def checked_date(value, field):
    require(isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value),
            f"{field}: expected YYYY-MM-DD")
    try:
        return date.fromisoformat(value)
    except ValueError as error:
        raise ValueError(f"{field}: invalid calendar date {value}") from error


def https_url(value, field):
    try:
        parsed = urlsplit(value) if nonblank(value) else None
        valid = (parsed and parsed.scheme == "https" and parsed.hostname
                 and re.fullmatch(r"[a-zA-Z0-9.-]+", parsed.hostname)
                 and not parsed.username and not any(char.isspace() for char in value))
        if valid:
            parsed.port  # Reject malformed ports.
    except ValueError:
        valid = False
    require(valid, f"{field}: expected an HTTPS URL with a host")


def evidence(rows, field, normalized=False):
    require(isinstance(rows, list) and rows, f"{field}: missing source evidence")
    tuples = []
    for index, row in enumerate(rows):
        label = f"{field}[{index}]"
        require(isinstance(row, dict), f"{label}: expected an object")
        https_url(row.get("url"), f"{label}.url")
        checked_date(row.get("retrieved_on"), f"{label}.retrieved_on")
        require(nonblank(row.get("evidence_excerpt")), f"{label}.evidence_excerpt: expected text")
        if normalized:
            for key in ("name", "source_type"):
                require(nonblank(row.get(key)), f"{label}.{key}: expected text")
            nullable_text(row, ("supports",), label)
        tuples.append((row["url"], row["retrieved_on"], row["evidence_excerpt"]))
    return Counter(tuples)


def indexed(rows, field):
    require(isinstance(rows, list), f"{field}: expected a list")
    result = {}
    for row in rows:
        require(isinstance(row, dict) and nonblank(row.get("id")), f"{field}: expected nonblank ID")
        identifier = row["id"]
        require(identifier not in result, f"{field}: duplicate ID {identifier}")
        require(nonblank(row.get("name")), f"{identifier}.name: expected text")
        result[identifier] = row
    return result


def nullable_text(row, keys, label):
    for key in keys:
        require(key in row and (row[key] is None or nonblank(row[key])),
                f"{label}.{key}: expected text or null")


def count(doc, key, expected, label):
    require(natural(doc.get(key)) and doc[key] == expected,
            f"{label}.{key}: expected integer {expected}")


def source_inventory(snapshot_dir):
    docs = [load(snapshot_dir / name) for name in SNAPSHOTS]
    dates = []
    for doc, name in zip(docs, SNAPSHOTS):
        require(doc.get("schema_version") == "1.0", f"{name}.schema_version: expected 1.0")
        dates.append(checked_date(doc.get("retrieved_on"), f"{name}.retrieved_on"))
    licensed, public, private, resources = [
        indexed(doc.get(key), name)
        for doc, key, name in zip(docs, ("facilities", "facilities", "facilities", "resources"), SNAPSHOTS)
    ]
    for doc, rows, name in zip(docs, (licensed, public, private, resources), SNAPSHOTS):
        count(doc, "record_count", len(rows), name)
    programs = indexed(docs[1].get("related_palliative_programs"), "related_palliative_programs")
    sources = {}
    for rows, source_key in ((licensed, "sources"), (public, "source_refs"),
                             (private, "sources"), (programs, "source_refs")):
        for identifier, row in rows.items():
            require(identifier not in sources, f"duplicate raw facility ID {identifier}")
            sources[identifier] = evidence(row.get(source_key), f"{identifier}.{source_key}")
    supplemental = {}
    for identifier, row in private.items():
        target = row.get("registry_cross_reference")
        if target is not None:
            require(nonblank(target) and target in licensed and target not in supplemental,
                    f"{identifier}.registry_cross_reference: invalid or repeated target {target!r}")
            supplemental[target] = row
            sources[target] += sources.pop(identifier)
    for identifier, row in programs.items():
        require(row.get("parent_facility_id") in public, f"{identifier}: missing public parent")
    categories = dict.fromkeys(licensed.keys() | (private.keys() & sources.keys()), "private")
    categories.update({identifier: "unclear" if identifier == "quappelle-house" else "public"
                       for identifier in public})
    categories.update(dict.fromkeys(programs, "community"))
    return max(dates), sources, licensed, supplemental, programs, resources, categories


def validate_coordinates(row, geocodes):
    identifier = row["id"]
    require("coordinates" in row, f"{identifier}.coordinates: missing")
    coords = row["coordinates"]
    match = geocodes.get(row["map_query"], {})
    if match.get("status") != "ok":
        require(coords is None and nonblank(row["mapping_note"]),
                f"{identifier}: expected unmapped listing with explanation")
        return
    require(isinstance(coords, dict), f"{identifier}.coordinates: expected cached map match")
    for key, low, high in (("lat", 50.20, 50.70), ("lon", -105.00, -104.10)):
        value = coords.get(key)
        require(type(value) in (int, float) and low <= value <= high and value == match.get(key),
                f"{identifier}.coordinates.{key}: expected cached Regina coordinate")
    require(coords.get("precision") in ("address_or_building", "named_place", "street_or_area_approximation"),
            f"{identifier}.coordinates.precision: invalid map precision")
    for key in ("matched_query", "geocoder"):
        require(nonblank(coords.get(key)), f"{identifier}.coordinates.{key}: expected text")
    nullable_text(coords, ("display_name", "osm_type"), f"{identifier}.coordinates")
    require("osm_id" in coords and (coords["osm_id"] is None or natural(coords["osm_id"])),
            f"{identifier}.coordinates.osm_id: expected integer or null")
    checked_date(coords.get("retrieved_on"), f"{identifier}.coordinates.retrieved_on")
    require(coords["retrieved_on"] == match["retrieved_on"],
            f"{identifier}.coordinates.retrieved_on: differs from cached geocode")


def status_source(row):
    identifier = row["id"]
    url, excerpt = STATUS_CLAIMS[identifier]
    matches = [source for source in row["sources"]
               if source["url"] == url and source["retrieved_on"] == "2026-11-25"
               and excerpt in source["evidence_excerpt"]]
    require(len(matches) == 1, f"{identifier}: missing dated operator status evidence")
    return matches[0]


def validate(snapshot_dir=ROOT / "data", generated_data=DATA_PATH):
    snapshot_date, sources, licensed, supplemental, programs, resources, categories = source_inventory(snapshot_dir)
    geocodes = load(snapshot_dir / GEOCODES)
    for query, match in geocodes.items():
        require(isinstance(match, dict), f"geocode {query}: expected an object")
        checked_date(match.get("retrieved_on"), f"geocode {query}.retrieved_on")
    data = load(generated_data)
    count(data, "schema_version", 1, "directory")
    require(checked_date(data.get("retrieved_on"), "directory.retrieved_on") == snapshot_date,
            "directory.retrieved_on: expected latest source snapshot date")
    for key in ("title", "geography", "scope_note", "filters_note", "map_note"):
        require(nonblank(data.get(key)), f"directory.{key}: expected text")
    rows = indexed(data.get("facilities"), "facilities")
    require(rows.keys() == sources.keys(),
            f"facility membership differs: missing {sorted(sources.keys() - rows.keys())}, "
            f"unexpected {sorted(rows.keys() - sources.keys())}")
    require(set(categories.values()) == CATEGORIES, "expected all care-setting categories")
    count(data, "record_count", len(sources), "directory")
    for identifier, row in rows.items():
        for key in ("category_label", "record_type"):
            require(nonblank(row.get(key)), f"{identifier}.{key}: expected text")
        require(row.get("category") == categories[identifier], f"{identifier}.category: wrong setting")
        nullable_text(row, (
            "address", "map_query", "mapping_note", "phone", "operator", "price_as_published",
            "admission_pathway", "memory_support_evidence", "end_of_life_evidence", "registry_notes",
            "notes", "parent_facility_id",
        ), identifier)
        for key in ("memory_support_evidence", "end_of_life_evidence"):
            require(row.get(f"has_{key}") is bool(row[key]), f"{identifier}.has_{key}: mismatched evidence")
        care_types = row.get("care_types")
        require(isinstance(care_types, list) and all(map(nonblank, care_types)),
                f"{identifier}.care_types: expected list of text")
        services = row.get("services")
        require("services" in row and (services is None or nonblank(services)
                or isinstance(services, list) and all(map(nonblank, services))),
                f"{identifier}.services: expected text, list of text or null")
        capacity = row.get("capacity_as_published")
        require("capacity_as_published" in row and (capacity is None or natural(capacity)
                or isinstance(capacity, dict) and all(nonblank(key) and (value is None or natural(value))
                                                      for key, value in capacity.items())),
                f"{identifier}.capacity_as_published: invalid capacity")
        require(evidence(row.get("sources"), f"{identifier}.sources", normalized=True) == sources[identifier],
                f"{identifier}.sources: provenance differs from raw source tuples")
        require(row["parent_facility_id"] == programs.get(identifier, {}).get("parent_facility_id"),
                f"{identifier}.parent_facility_id: wrong parent")
        validate_coordinates(row, geocodes)
    mapped = sum(geocodes.get(row["map_query"], {}).get("status") == "ok" for row in rows.values())
    count(data, "mapped_count", mapped, "directory")

    for identifier, raw in licensed.items():
        require(rows[identifier]["registry_notes"] == raw["registry"].get("attributes_as_published"),
                f"{identifier}.registry_notes: registry wording changed")
    for identifier, raw in supplemental.items():
        for key, raw_key in (("notes", "notes"), ("price_as_published", "price"), ("services", "services")):
            require(rows[identifier][key] == raw.get(raw_key), f"{identifier}.{key}: supplemental text changed")
    require(HOSPICE in rows and rows[HOSPICE]["parent_facility_id"] == "william-booth-special-care-home",
            f"{HOSPICE}: missing separate hospice and parent")
    require(WILLISTON in rows and rows[WILLISTON]["coordinates"] is None, f"{WILLISTON}: expected unmapped")
    for identifier in STATUS_CLAIMS:
        require(identifier in rows, f"{identifier}: missing status example")
        status_source(rows[identifier])
    require(rows[HELPING_HANDS]["memory_support_evidence"] == MEMORY_QUALIFIER,
            f"{HELPING_HANDS}.memory_support_evidence: qualified wording changed")
    require(VACANCY_CAVEAT in (rows[HELPING_HANDS]["notes"] or ""), f"{HELPING_HANDS}: missing vacancy caveat")
    require(rows[QUEEN_VICTORIA]["price_as_published"] == PRICE, f"{QUEEN_VICTORIA}: price or exclusions changed")
    for key in ("memory_support_evidence", "end_of_life_evidence"):
        require(rows[QUEEN_VICTORIA][key] is None, f"{QUEEN_VICTORIA}.{key}: expected unknown")

    generated_resources = indexed(data.get("navigation_resources"), "navigation_resources")
    require(generated_resources.keys() == resources.keys() == {
        "regina-palliative-home-care-team", "pasqua-hospital-palliative-care-unit", ADMISSION,
    }, "navigation_resources: expected all three resources, including provincial admission")
    for identifier, row in generated_resources.items():
        evidence(row.get("source_refs"), f"{identifier}.source_refs")
        for key in ("resource_type", "service_description", "eligibility_or_access"):
            require(nonblank(row.get(key)), f"{identifier}.{key}: expected text")
        for key in ("phone", "fax", "address", "city"):
            if key in row:
                nullable_text(row, (key,), identifier)
        require(row == resources[identifier], f"{identifier}: resource differs from raw snapshot")
    admission = generated_resources[ADMISSION]
    require(WAITLIST_CAVEAT in admission["service_description"], f"{ADMISSION}: missing waitlist caveat")
    admission_sources = admission["source_refs"]
    require(urlsplit(admission_sources[0]["url"]).hostname == "www.saskatchewan.ca"
            and any("you will be placed on a wait list" in source["evidence_excerpt"]
                    and source["url"] == admission_sources[0]["url"] for source in admission_sources),
            f"{ADMISSION}: missing provincial waitlist evidence")
    guides = data.get("source_guides")
    require(isinstance(guides, list) and guides, "source_guides: expected nonempty list")
    for index, guide in enumerate(guides):
        require(isinstance(guide, dict) and nonblank(guide.get("label")), f"source_guides[{index}]: missing label")
        https_url(guide.get("url"), f"source_guides[{index}].url")
    print(f"PASS: v1 schema and inputs; {len(rows)} unique listings; {mapped} mapped; "
          f"{sum(sum(refs.values()) for refs in sources.values())} source excerpts; "
          f"{len(supplemental)} registry merges; {len(resources)} resources.")
    print("PASS: retrieval and geocode dates, qualified claims, prices, and dated availability evidence.")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--generated-data", type=Path, default=DATA_PATH)
    args = parser.parse_args()
    try:
        validate(args.snapshot_dir, args.generated_data)
    except (ValueError, OSError) as error:
        raise SystemExit(f"FAIL: {error}") from error


if __name__ == "__main__":
    main()
