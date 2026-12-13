#!/usr/bin/env python3
"""Validate the generated public directory snapshot before local checks/deploy."""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "site" / "facilities.json"


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(f"FAIL: {message}")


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
        for source in item["sources"]:
            source_count += 1
            require(bool(re.match(r"^https://", source.get("url", ""))), f"source URL must be HTTPS for {item['id']}")
            require(bool(source.get("retrieved_on")), f"source retrieval date missing for {item['id']}")
            require(bool(source.get("evidence_excerpt")), f"source excerpt missing for {item['id']}")
        coords = item.get("coordinates")
        if coords:
            mapped += 1
            require(50.20 <= float(coords["lat"]) <= 50.70 and -105.00 <= float(coords["lon"]) <= -104.10, f"map point outside Regina review bounds for {item['id']}")
            require(coords.get("precision") in {"address_or_building", "named_place", "street_or_area_approximation"}, f"map precision not labelled for {item['id']}")
        else:
            require(bool(item.get("mapping_note")), f"unmapped record {item['id']} needs an explanation")

    require(mapped == data["mapped_count"], "geocoded point count mismatch")
    require(data.get("navigation_resources"), "navigation resources are required")
    print(f"PASS: {len(facilities)} unique listings; {mapped} mapped; {source_count} source excerpts; categories and evidence flags consistent.")


if __name__ == "__main__":
    main()
