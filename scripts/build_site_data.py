#!/usr/bin/env python3
"""Build the normalized, source-backed JSON consumed by the static directory."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from validate_site_data import (
    calendar_day, index_records, nonblank, read_json, require, search_term_key,
    validate_display, validate_input, validate_reports, validate_snapshot, validate_sources,
)

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"


def clean_map_query(address: str | None) -> str | None:
    if not address:
        return None
    # Remove address annotations before the source's conflicting postal note.
    text = address.split(" (", 1)[0].split(";", 1)[0]
    text = re.sub(r",?\s*\d+(?:st|nd|rd|th)\s+and\s+\d+(?:st|nd|rd|th)\s+floor\b", ",", text, flags=re.I)
    text = re.sub(r",?\s*\d+(?:st|nd|rd|th)\s+floor\b", ",", text, flags=re.I)
    text = re.sub(r"^(?:\d+(?:st|nd|rd|th)\s+floor\s*[-,]?\s*)", "", text, flags=re.I)
    text = re.sub(r"\s+", " ", text).strip(" ,")
    if not text:
        return None
    if "regina" not in text.lower():
        text += ", Regina, Saskatchewan"
    elif "saskatchewan" not in text.lower() and not re.search(r"\bSK\b", text, flags=re.I):
        text += ", Saskatchewan"
    if "canada" not in text.lower():
        text += ", Canada"
    return text


def resolve_contact_methods(contact_fields: Any, raw_sources: list[dict[str, Any]],
                            qualified_sources: list[dict[str, Any]], record_id: str) -> list[dict[str, Any]]:
    """Select contact fields independently and retain the source for each value."""
    if contact_fields is None:
        return []
    require(isinstance(contact_fields, dict), f"contact_fields must be an object for {record_id}")
    ids = {source.get("id"): source for source in raw_sources if source.get("id")}
    qualified = {raw.get("id"): normalized.get("id")
                 for raw, normalized in zip(raw_sources, qualified_sources)
                 if raw.get("id") and normalized.get("id")}
    selected: list[dict[str, Any]] = []
    for field in ("phone", "email"):
        entries = contact_fields.get(field, [])
        require(isinstance(entries, list), f"contact_fields.{field} must be a list for {record_id}")
        candidates = []
        for entry in entries:
            require(isinstance(entry, dict) and nonblank(entry.get("value")),
                    f"contact_fields.{field} has an invalid value for {record_id}")
            source_ref = entry.get("source_ref")
            require(source_ref in ids, f"contact_fields.{field} has an unknown source_ref for {record_id}")
            source = ids[source_ref]
            candidates.append((entry, source))
        if field == "phone":
            handout = [(entry, source) for entry, source in candidates
                       if source.get("source_type") == "sha_social_worker_handout"]
            if handout:
                candidates = handout
            else:
                facility_types = {"official_registry", "government_registry", "official_facility_or_operator"}
                candidates = [(entry, source) for entry, source in candidates
                              if source.get("source_type") in facility_types]
        seen = set()
        for entry, source in candidates:
            value = entry["value"].strip()
            key = re.sub(r"\D", "", value) if field == "phone" else value.casefold()
            if field == "phone" and len(key) == 11 and key.startswith("1"):
                key = key[1:]
            if not key or key in seen:
                continue
            seen.add(key)
            selected.append({
                "type": field,
                "value": value,
                "source_label": entry.get("source_label") or source.get("source_name") or source.get("supports") or "Source",
                "source_ref": qualified.get(entry["source_ref"]),
            })
    return selected


def normalize_evidence(record: dict[str, Any], kind: str) -> dict[str, Any]:
    raw = record.get("source_refs" if kind == "public" else "sources")
    source_ids = validate_sources(raw, record["id"])
    validate_display(record, raw)
    reports = record.get("availability_reports", [])
    validate_reports(reports, source_ids, record["id"], record.get("price"))
    qualified = {ref: f"{kind}:{record['id']}:{ref}" for ref in source_ids}
    result = []
    for source in raw:
        if kind == "pch" and source.get("source_type") is None:
            result.append({
                "name": source.get("source_name", "Saskatchewan Personal Care Homes Registry"),
                "url": source.get("url"),
                "retrieved_on": source.get("retrieved_on"),
                "supports": "Registry listing and published details",
                "evidence_excerpt": source.get("evidence_excerpt"),
                "source_type": "official_registry",
            })
        else:
            result.append({
                "name": source.get("source_name") or source.get("supports") or source.get("url", "Source"),
                "url": source.get("url"),
                "retrieved_on": source.get("retrieved_on"),
                "supports": source.get("supports"),
                "evidence_excerpt": source.get("evidence_excerpt"),
                # Missing provenance stays explicitly unknown. Do not imply that
                # a source is official merely because it is attached to a record.
                "source_type": source.get("source_type", "unknown"),
            })
        if "id" in source:
            result[-1]["id"] = qualified[source["id"]]
    return {
        "sources": result,
        "field_notes": list(record.get("field_notes", [])),
        "availability_reports": [
            {**report, "source_refs": [qualified[ref] for ref in report["source_refs"]]}
            for report in reports
        ],
    }


def supported_claim(value: Any) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    lowered = value.lower()
    if any(term in lowered for term in ("not_verified_in_this_source_review", "not specified in the cited evidence", "not verified", "unknown;", "not established by the cited")):
        # Keep mixed statements only when they make an affirmative service claim.
        affirmative = any(term in lowered for term in ("memory care is offered", "memory care is listed", "early memory loss", "blossom living", "dementia unit", "dementia care", "memory-care", "palliative-care beds", "end-of-life care"))
        if not affirmative:
            return None
    return value.strip()


def unique_search_terms(terms: list[str], *, excluding: str = "") -> list[str]:
    seen = {"", search_term_key(excluding)}
    unique = []
    for term in terms:
        key = search_term_key(term)
        if key not in seen:
            seen.add(key)
            unique.append(term.strip())
    return unique


def make_record(*, identifier: str, name: str, kind: str, category: str,
                care_label: str, address: str | None, phone: str | None,
                sources: list[dict[str, Any]], availability_reports: list[dict[str, Any]],
                care_types: list[str] | None = None,
                alternate_names: list[str] | None = None, feature_terms: list[str] | None = None,
                memory: Any = None, end_of_life: Any = None, services: Any = None,
                price: Any = None, capacity: Any = None, notes: Any = None,
                registry_notes: Any = None, operator: Any = None,
                admission: Any = None, parent_facility_id: Any = None,
                admission_contact: Any = None,
                service_display: Any = None, cost_display: Any = None,
                inspection_on: Any = None, field_notes: Any = None,
                contact_methods: Any = None) -> dict[str, Any]:
    memory_text = supported_claim(memory)
    end_text = supported_claim(end_of_life)
    is_leasing = name == "The Williston — Harbour Landing" or (address or "").lstrip().lower().startswith("the leasing centre")
    map_query = None if is_leasing else clean_map_query(address)
    record = {
        "id": identifier,
        "name": name,
        "category": category,
        "category_label": care_label,
        "record_type": kind,
        "address": address,
        "map_query": map_query,
        "mapping_note": None if map_query else "No facility location geocoded; the published address is missing or is a leasing-office address.",
        "phone": phone,
        "operator": operator,
        "care_types": care_types or [],
        "services": services,
        "price_as_published": price,
        "capacity_as_published": capacity,
        "admission_pathway": admission,
        "memory_support_evidence": memory_text,
        "end_of_life_evidence": end_text,
        "has_memory_support_evidence": bool(memory_text),
        "has_end_of_life_evidence": bool(end_text),
        "registry_notes": registry_notes,
        "notes": notes,
        "parent_facility_id": parent_facility_id,
        "sources": sources,
        "coordinates": None,
    }
    for key, value in (("inspection_on", inspection_on), ("service_display", service_display),
                       ("cost_display", cost_display), ("field_notes", field_notes)):
        if value:
            record[key] = value
    if is_leasing:
        record["address_role"] = "leasing"
        record["mapping_note"] = "The published address is for the leasing centre. A residence location has not been verified."
    if admission_contact:
        record["admission_contact"] = admission_contact
    if contact_methods:
        record["contact_methods"] = contact_methods
        selected_phone = next((method["value"] for method in contact_methods if method["type"] == "phone"), None)
        if selected_phone:
            record["phone"] = selected_phone
    # Preserve the directory's existing display coverage. Keep raw wording
    # for multi-part prices and single service descriptions.
    if service_display and len(service_display) > 1:
        record["service_display"] = service_display
    if cost_display and len(cost_display) == 1:
        record["cost_display"] = cost_display
    if inspection_on:
        record["inspection_on"] = inspection_on
    if availability_reports:
        record["availability_reports"] = availability_reports
    aliases = unique_search_terms(alternate_names or [], excluding=name)
    features = unique_search_terms(feature_terms or [])
    if aliases:
        record["alternate_names"] = aliases
    if features:
        record["feature_terms"] = features
    return record


def build_snapshot(data_dir: Path) -> dict[str, Any]:
    pch_file = "licensed-personal-care-homes.json"
    public_file = "public-special-care-homes.json"
    private_file = "private-senior-residences.json"
    nav_file = "care-navigation-resources.json"
    pch_doc = read_json(data_dir / pch_file)
    public_doc = read_json(data_dir / public_file)
    private_doc = read_json(data_dir / private_file)
    nav_doc = read_json(data_dir / nav_file)
    registry = validate_input(pch_doc, pch_file, "facilities", "pch")
    public = validate_input(public_doc, public_file, "facilities", "public")
    private = validate_input(private_doc, private_file, "facilities", "private")
    validate_input(nav_doc, nav_file, "resources", "navigation")
    programs = index_records(public_doc.get("related_palliative_programs"), f"{public_file} related_palliative_programs")
    for identifier, program in programs.items():
        parent = program.get("parent_facility_id")
        require(nonblank(parent) and parent in public, f"{identifier} invalid parent_facility_id {parent!r}")
        require(nonblank(program.get("program_type")), f"{identifier} program_type missing")

    seen_ids = set()
    for population in (registry, public, private, programs):
        repeated = seen_ids.intersection(population)
        require(not repeated, f"duplicate facility IDs across input collections: {sorted(repeated)}")
        seen_ids.update(population)
    geocode_file = data_dir / "osm-geocodes.json"
    geocodes = read_json(geocode_file) if geocode_file.exists() else {}
    require(isinstance(geocodes, dict), "osm-geocodes.json must be an object")

    private_by_registry = {}
    for identifier, item in private.items():
        target = item.get("registry_cross_reference")
        if target is None:
            continue
        require(nonblank(target) and target in registry,
                f"{identifier} invalid registry_cross_reference {target!r}")
        require(target not in private_by_registry,
                f"{identifier} duplicates registry_cross_reference {target}")
        private_by_registry[target] = item
    used_private_ids: set[str] = set()
    records: list[dict[str, Any]] = []

    for item in pch_doc["facilities"]:
        profile = private_by_registry.get(item["id"])
        if profile:
            used_private_ids.add(profile["id"])
        loc = item.get("location", {})
        addr = loc.get("address_as_published")
        contact = item.get("contact", {})
        registry = item.get("registry", {})
        options = item.get("care_options", {})
        evidence = normalize_evidence(item, "pch")
        alternate_names = list(item.get("alternate_names", []))
        feature_terms = list(item.get("feature_terms", []))
        if profile:
            alternate_names.extend([profile["name"], *profile.get("alternate_names", [])])
            feature_terms.extend(profile.get("feature_terms", []))
            profile_evidence = normalize_evidence(profile, "private")
            profile_contact_methods = resolve_contact_methods(profile.get("contact_fields"), profile.get("sources", []),
                                                              profile_evidence["sources"], profile["id"])
            for key, values in profile_evidence.items():
                evidence[key].extend(values)
        else:
            profile_contact_methods = []
        records.append(make_record(
            identifier=item["id"], name=item["name"], kind="licensed_personal_care_home",
            category="private", care_label="Licensed personal care home · private setting",
            address=addr, phone=contact.get("phone_as_published"), **evidence,
            care_types=profile.get("care_type", []) if profile else ["Licensed personal care home"],
            alternate_names=alternate_names, feature_terms=feature_terms,
            memory=profile.get("memory_care") if profile else options.get("memory_or_dementia_care"),
            end_of_life=profile.get("palliative_end_of_life") if profile else options.get("palliative_or_end_of_life_care"),
            services=profile.get("services") if profile else None,
            price=profile.get("price") if profile else None,
            service_display=item.get("service_display", []) + (profile or {}).get("service_display", []),
            cost_display=item.get("cost_display", []) + (profile or {}).get("cost_display", []),
            inspection_on=registry.get("inspection_on") or item.get("inspection_on") or (profile or {}).get("inspection_on"),
            capacity=registry.get("authorized_capacity_residents"),
            notes=profile.get("notes") if profile else None,
            registry_notes=registry.get("attributes_as_published"),
            operator=profile.get("operator") if profile else None,
            contact_methods=profile_contact_methods,
        ))

    for item in public_doc["facilities"]:
        category = "unclear" if item["id"] == "quappelle-house" else "public"
        label = "Special care home · funding details to confirm" if category == "unclear" else "Public special care home"
        records.append(make_record(
            identifier=item["id"], name=item["name"], kind=item.get("record_type", "special_care_home"),
            category=category, care_label=label, address=item.get("address"), phone=item.get("phone"),
            **normalize_evidence(item, "public"),
            care_types=[item.get("record_type", "Special care home")],
            alternate_names=item.get("alternate_names"),
            feature_terms=[*item.get("feature_terms", []), *item.get("specialized_bed_types", [])],
            memory=item.get("memory_dementia"), end_of_life=item.get("palliative_end_of_life"),
            services=item.get("services"), capacity=item.get("beds"), notes=item.get("notes"),
            operator=item.get("operator") or item.get("provider_status"),
            admission=item.get("admission_pathway"),
            admission_contact=item.get("admission_contact"),
            service_display=item.get("service_display"), cost_display=item.get("cost_display"),
            inspection_on=item.get("inspection_on"),
        ))

    for item in private_doc["facilities"]:
        if item["id"] in used_private_ids:
            continue
        evidence = normalize_evidence(item, "private")
        contact_methods = resolve_contact_methods(item.get("contact_fields"), item.get("sources", []),
                                                  evidence["sources"], item["id"])
        records.append(make_record(
            identifier=item["id"], name=item["name"], kind=item.get("record_type", "private_senior_residence"),
            category="private", care_label="Private senior residence",
            address=item.get("address"), phone=item.get("contact"), **evidence,
            care_types=item.get("care_type", []), memory=item.get("memory_care"),
            alternate_names=item.get("alternate_names"), feature_terms=item.get("feature_terms"),
            end_of_life=item.get("palliative_end_of_life"), services=item.get("services"),
            price=item.get("price"), notes=item.get("notes"), operator=item.get("operator"),
            service_display=item.get("service_display"), cost_display=item.get("cost_display"),
            inspection_on=item.get("inspection_on"),
            contact_methods=contact_methods,
        ))

    for item in public_doc.get("related_palliative_programs", []):
        records.append(make_record(
            identifier=item["id"], name=item["name"], kind="residential_hospice",
            category="community", care_label="Residential hospice · community program",
            address=item.get("address"), phone=item.get("phone"), **normalize_evidence(item, "public"),
            care_types=[item.get("program_type", "Residential hospice")],
            alternate_names=item.get("alternate_names"), feature_terms=item.get("feature_terms"),
            end_of_life="Residential hospice with documented palliative-care beds.",
            service_display=item.get("service_display"), cost_display=item.get("cost_display"),
            capacity=item.get("beds"), parent_facility_id=item.get("parent_facility_id"),
            inspection_on=item.get("inspection_on"),
        ))

    for record in records:
        if record["map_query"]:
            match = geocodes.get(record["map_query"])
            require(match is None or isinstance(match, dict),
                    f"{record['id']} cached geocode must be an object")
            if match and match.get("status") == "ok":
                require(calendar_day(match.get("retrieved_on")),
                        f"{record['id']} cached geocode retrieval date is invalid")
                result_address = match.get("address") or {}
                require(isinstance(result_address, dict),
                        f"{record['id']} cached geocode address must be an object")
                precision = match.get("precision")
                if not precision:
                    display = (match.get("display_name") or "").casefold()
                    if result_address.get("house_number"):
                        precision = "address_or_building"
                    elif record["name"].casefold() in display:
                        precision = "named_place"
                    else:
                        precision = "street_or_area_approximation"
                record["coordinates"] = {
                    "lat": match.get("lat"), "lon": match.get("lon"),
                    "display_name": match.get("display_name"),
                    "precision": precision,
                    "matched_query": match.get("matched_query", record["map_query"]),
                    "geocoder": "OpenStreetMap Nominatim",
                    "retrieved_on": match.get("retrieved_on"),
                    "osm_type": match.get("osm_type"), "osm_id": match.get("osm_id"),
                }
            else:
                record["mapping_note"] = "Published address is available, but this research pass did not produce a reliable map match."

    records.sort(key=lambda row: row["name"].casefold())
    output = {
        "schema_version": 1,
        "title": "CareMap Regina",
        "retrieved_on": max(
            [pch_doc["retrieved_on"], public_doc["retrieved_on"], private_doc["retrieved_on"], nav_doc["retrieved_on"]]
        ),
        "geography": "Regina, Saskatchewan",
        "record_count": len(records),
        "mapped_count": sum(1 for row in records if row["coordinates"]),
        "scope_note": "Research snapshot, not a complete or live inventory. Listings overlap in the source datasets; personal-care-home entries are merged with matching residence profiles where explicitly cross-referenced.",
        "filters_note": "Capability filters include only source-backed positive evidence. A home missing from a capability-filtered result is not thereby proven not to offer that service; the research may simply not have confirmed it.",
        "map_note": "Pins are approximate address matches from OpenStreetMap Nominatim, not entrance-level verification. The Williston address in the source is a leasing centre, so it is not pinned as a residence.",
        "facilities": records,
        "navigation_resources": nav_doc["resources"],
        "source_guides": [
            {"label": "Saskatchewan: personal care homes", "url": "https://www.saskatchewan.ca/residents/health/accessing-health-care-services/care-at-home-and-outside-the-hospital/personal-care-homes"},
            {"label": "Saskatchewan: special care homes", "url": "https://www.saskatchewan.ca/residents/health/accessing-health-care-services/care-at-home-and-outside-the-hospital/special-care-homes"},
            {"label": "Saskatchewan Personal Care Homes Registry", "url": "https://personalcarehomes.saskatchewan.ca/"},
            {"label": "Saskatchewan Health Authority: palliative-care services", "url": "https://www.saskhealthauthority.ca/your-health/conditions-illnesses-services-wellness/all-z/palliative-care/available-palliative-care-services"},
        ],
    }
    validate_snapshot(output)
    return output


def main() -> None:
    output = build_snapshot(ROOT / "data")
    SITE.mkdir(parents=True, exist_ok=True)
    (SITE / "facilities.json").write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Built {output['record_count']} unique directory records; {output['mapped_count']} currently have geocoded points.")


if __name__ == "__main__":
    main()
