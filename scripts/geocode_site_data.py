#!/usr/bin/env python3
"""One-time, rate-limited address geocoding for CareMap Regina."""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
SITE = ROOT / "site"
MAPS_CLIENT = Path.home() / ".hermes/skills/productivity/maps/scripts/maps_client.py"
CACHE_PATH = DATA / "osm-geocodes.json"
REGINA_BOUNDS = (50.20, 50.70, -105.00, -104.10)


def load_client() -> Any:
    spec = importlib.util.spec_from_file_location("maps_client", MAPS_CLIENT)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load maps client: {MAPS_CLIENT}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    setattr(module, "USER_AGENT", "CareMapReginaDraft/0.1 (+https://github.com/devlinsw/regina-care-facilities)")
    return module


def precision(result: dict[str, Any], names: list[str]) -> str:
    address = result.get("address") or {}
    display = (result.get("display_name") or "").casefold()
    if address.get("house_number"):
        return "address_or_building"
    if any(name.casefold() in display for name in names if name):
        return "named_place"
    return "street_or_area_approximation"


def quality_rank(value: str | None) -> int:
    return {"street_or_area_approximation": 1, "named_place": 2, "address_or_building": 2}.get(value or "", 0)


def cache_record(result: dict[str, Any], query: str, matched_query: str, names: list[str], today: str) -> dict[str, Any]:
    lat, lon = float(result["lat"]), float(result["lon"])
    in_regina = REGINA_BOUNDS[0] <= lat <= REGINA_BOUNDS[1] and REGINA_BOUNDS[2] <= lon <= REGINA_BOUNDS[3]
    return {
        "status": "ok" if in_regina else "outside_regina",
        "query": query,
        "matched_query": matched_query,
        "precision": precision(result, names),
        "lat": lat,
        "lon": lon,
        "display_name": result.get("display_name"),
        "osm_type": result.get("osm_type"),
        "osm_id": result.get("osm_id"),
        "address": result.get("address"),
        "retrieved_on": today,
        "source_url": "https://nominatim.openstreetmap.org/",
        "fallback_attempted": True,
    }


def main() -> None:
    subprocess.run([sys.executable, str(ROOT / "scripts/build_site_data.py")], check=True)
    facilities = json.loads((SITE / "facilities.json").read_text(encoding="utf-8"))["facilities"]
    names_by_query: dict[str, list[str]] = {}
    for item in facilities:
        query = item.get("map_query")
        if query:
            names_by_query.setdefault(query, []).append(item["name"])
    queries = sorted(names_by_query)
    cache = json.loads(CACHE_PATH.read_text(encoding="utf-8")) if CACHE_PATH.exists() else {}

    def rough_or_missing(query: str) -> bool:
        item = cache.get(query, {})
        if item.get("status") != "ok":
            return True
        current_precision = item.get("precision") or precision(item, names_by_query[query])
        return current_precision == "street_or_area_approximation" and not item.get("fallback_attempted")

    pending = [query for query in queries if query not in cache or rough_or_missing(query)]
    if not pending:
        subprocess.run([sys.executable, str(ROOT / "scripts/build_site_data.py")], check=True)
        updated = json.loads((SITE / "facilities.json").read_text(encoding="utf-8"))
        print(f"Geocoding cache already covers all {len(queries)} address queries; {updated['mapped_count']}/{updated['record_count']} records have points.")
        return

    client = load_client()
    today = datetime.now(timezone.utc).date().isoformat()
    print(f"Checking {len(pending)} of {len(queries)} address queries; Nominatim requests are rate-limited to 1 per second.", flush=True)
    for index, query in enumerate(pending, start=1):
        names = names_by_query[query]
        old = cache.get(query)
        old_data: dict[str, Any] = old if isinstance(old, dict) else {}
        old_is_ok = old_data.get("status") == "ok"
        old_precision = (old_data.get("precision") or precision(old_data, names)) if old_is_ok else None
        best: dict[str, Any] | None = old_data if old_is_ok else None
        candidates: list[str] = []
        if not old_data or old_data.get("status") not in {"ok", "not_found", "outside_regina"}:
            candidates.append(query)
        elif old_data.get("status") == "not_found":
            candidates = []  # Do not repeat the same failed address query.
        elif old_is_ok and old_precision == "street_or_area_approximation":
            candidates = []  # Try the named facility before retaining a street-level point.

        candidates.extend(f"{name}, Regina, Saskatchewan, Canada" for name in names)
        candidates = list(dict.fromkeys(candidate for candidate in candidates if candidate != query))
        if not old_data:
            candidates.insert(0, query)

        try:
            for candidate in candidates:
                results = client.nominatim_search(candidate, limit=1)
                if not results:
                    continue
                result = results[0]
                record = cache_record(result, query, candidate, names, today)
                if record["status"] != "ok":
                    continue
                if best is None or quality_rank(record["precision"]) > quality_rank(old_precision):
                    best = record
                    old_precision = record["precision"]
                if record["precision"] in {"address_or_building", "named_place"}:
                    break
            if best:
                best["precision"] = best.get("precision") or precision(best, names)
                best["fallback_attempted"] = True
                cache[query] = best
                print(f"[{index}/{len(pending)}] {best['precision']} | {query} | {best['lat']:.6f},{best['lon']:.6f} | via {best.get('matched_query', query)}", flush=True)
            else:
                cache[query] = {"status": "not_found", "query": query, "retrieved_on": today, "fallback_attempted": True}
                print(f"[{index}/{len(pending)}] NOT FOUND | {query} (tried facility-name fallback)", flush=True)
        except Exception as exc:  # Keep earlier progress durable; retry only on an explicit later run.
            if best:
                best["fallback_attempted"] = True
                cache[query] = best
            else:
                cache[query] = {"status": "error", "query": query, "error": str(exc), "retrieved_on": today}
            print(f"[{index}/{len(pending)}] ERROR | {query} | {exc}", flush=True)
        finally:
            CACHE_PATH.write_text(json.dumps(cache, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    subprocess.run([sys.executable, str(ROOT / "scripts/build_site_data.py")], check=True)
    updated = json.loads((SITE / "facilities.json").read_text(encoding="utf-8"))
    print(f"Finished: {updated['mapped_count']}/{updated['record_count']} records have map coordinates.")


if __name__ == "__main__":
    main()
