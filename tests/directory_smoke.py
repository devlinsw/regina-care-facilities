"""Exercise the static directory over loopback with real Chromium and Leaflet."""
from contextlib import contextmanager
from datetime import date
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from importlib.metadata import version
from pathlib import Path
import sys
from threading import Thread
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from validate_site_data import (  # noqa: E402
    ADMISSION, HELPING_HANDS, MEMORY_QUALIFIER, PRICE, QUEEN_VICTORIA,
    VACANCY_CAVEAT, WAITLIST_CAVEAT, WILLISTON, load, require,
)

ASSETS = {
    "leaflet@1.9.4": ("leaflet.js", "leaflet.css"),
    "leaflet.markercluster@1.5.3": ("leaflet.markercluster.js", "MarkerCluster.css",
                                    "MarkerCluster.Default.css"),
}


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


@contextmanager
def serve(site):
    handler = partial(QuietHandler, directory=site)
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            thread.join()


def map_assets():
    files = {}
    for package, names in ASSETS.items():
        for name in names:
            path = ROOT / ".directory-checks" / "assets" / package / name
            require(path.is_file() and path.stat().st_size > 0,
                    f"browser setup: missing {path.relative_to(ROOT)} (see README)")
            files[f"https://unpkg.com/{package}/dist/{name}"] = path
    return files


def open_page(browser, origin, assets):
    page = browser.new_page(viewport={"width": 1440, "height": 1000}, service_workers="block")
    page.set_default_timeout(5000)

    def route_request(route):
        url = route.request.url
        if url.startswith(origin + "/"):
            route.continue_()
        elif url in assets:
            content_type = "text/css" if assets[url].suffix == ".css" else "application/javascript"
            route.fulfill(path=assets[url], content_type=content_type,
                          headers={"Access-Control-Allow-Origin": "*"})
        else:
            route.abort()

    page.route("**/*", route_request)
    page.goto(origin + "/", wait_until="domcontentloaded")
    page.locator('html[data-ready="true"]').wait_for(state="attached")
    return page


def check_results(expect, page, rows, *, mapped_ui=True):
    cards = page.locator(".facility-card")
    expect(cards).to_have_count(len(rows))
    require(cards.evaluate_all("(cards) => cards.map(card => card.dataset.id)") ==
            [row["id"] for row in rows], "visible listing IDs or order differ")
    if rows:
        expect(cards.first).to_be_visible()
        expect(cards.last).to_be_visible()
    count = len(rows)
    suffix = "" if count == 1 else "s"
    expect(page.locator("#result-count")).to_have_text(f"{count} care option{suffix}")
    expect(page.locator("#list-count")).to_have_text(f"{count} shown")
    if mapped_ui:
        mapped = sum(row["coordinates"] is not None for row in rows)
        expect(page.locator("#map-count")).to_have_text(f"{mapped} of {count} shown have map pins")
        expect(page.locator("#map-status")).to_have_text(f"{mapped} of {count} results mapped")


def display_date(value):
    stamp = date.fromisoformat(value)
    month = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
    return f"{month[stamp.month - 1]} {stamp.day}, {stamp.year}"


def check_search_and_map(expect, page, rows, by_id):
    search = page.get_by_role("searchbox")
    check_results(expect, page, rows)
    require(page.evaluate("typeof window.L?.markerClusterGroup") == "function",
            "Leaflet markercluster did not load")
    groups = {name: [row for row in rows if row["category"] == name]
              for name in ("private", "public", "unclear", "community")}
    features = {"memory": "memory_support_evidence", "palliative": "end_of_life_evidence"}
    for name, group in groups.items():
        expect(page.locator(f'[data-count="{name}"]')).to_have_text(str(len(group)))
    for name, field in features.items():
        expect(page.locator(f'[data-count="{name}"]')).to_have_text(str(sum(bool(row[field]) for row in rows)))

    helping = by_id[HELPING_HANDS]
    search.fill("  HELPING HANDS  ")
    check_results(expect, page, [helping])
    marker = page.locator(".leaflet-marker-icon.map-marker")
    expect(marker).to_have_count(1)
    marker.click()
    popup = page.locator(".leaflet-popup")
    expect(popup.locator(".popup-title")).to_have_text(helping["name"])
    expect(popup).to_contain_text(helping["address"])
    popup.get_by_role("button", name="View listing").click()
    expect(page.locator(f"#card-{HELPING_HANDS}")).to_have_class("facility-card is-highlighted")

    search.fill("226 Hansen Drive")
    check_results(expect, page, [helping])
    search.fill("licensed personal care home")
    check_results(expect, page, [
        row for row in groups["private"] if row["record_type"] == "licensed_personal_care_home"
    ])
    search.fill(by_id[WILLISTON]["name"])
    check_results(expect, page, [by_id[WILLISTON]])
    expect(marker).to_have_count(0)
    expect(page.locator(f"#card-{WILLISTON}")).to_contain_text(by_id[WILLISTON]["mapping_note"])

    search.fill("")
    for name in ("public", "private"):
        page.locator(f'[data-type="{name}"]').click()
    selected = [row for row in rows if row["category"] in {"public", "private"}]
    check_results(expect, page, selected)
    for name, field in features.items():
        page.locator(f'[data-feature="{name}"]').click()
        selected = [row for row in selected if row[field]]
        check_results(expect, page, selected)
    search.fill("Regina")
    check_results(expect, page, [row for row in selected if any(
        "regina" in text.lower() for text in (row["name"], row["address"] or "", row["category_label"],
                                             *row["care_types"])
    )])
    search.fill("no-such-regina-record")
    check_results(expect, page, [])
    expect(page.get_by_text("No matches in this snapshot.")).to_be_visible()
    page.get_by_role("button", name="Clear filters").click()
    expect(search, "Clear filters must reset search input").to_have_value("")
    expect(page.locator(".filter-chip[aria-pressed=true]"), "Clear filters must reset pressed chips").to_have_count(0)
    check_results(expect, page, rows)


def check_evidence(expect, page, data, by_id):
    expected_date = display_date(data["retrieved_on"])
    expect(page.locator("#snapshot-label")).to_have_text(f"Research snapshot · {expected_date}")
    expect(page.locator("#footer-date")).to_have_text(expected_date)
    for identifier in (HELPING_HANDS, QUEEN_VICTORIA):
        # Scope links and dates to individual excerpts, even when a URL appears twice.
        row = by_id[identifier]
        card = page.locator(f"#card-{identifier}")
        card.locator("summary").click()
        for index, source in enumerate(row["sources"]):
            item = card.locator(".source-item").nth(index)
            expect(item.locator("a")).to_be_visible()
            expect(item.locator("a")).to_have_attribute("href", quote(source["url"], safe=":/?&=%#@+;,"))
            expect(item.locator(".source-meta")).to_contain_text(display_date(source["retrieved_on"]))
            expect(item.locator("blockquote")).to_have_text(source["evidence_excerpt"])
        expect(card.locator(".card-summary")).to_contain_text(row["notes"])
    helping = page.locator(f"#card-{HELPING_HANDS}")
    expect(helping.locator(".card-summary")).to_contain_text(MEMORY_QUALIFIER)
    expect(helping.locator(".card-summary")).to_contain_text(VACANCY_CAVEAT)
    expect(helping.get_by_text("Memory support noted", exact=True)).to_be_visible()
    queen = page.locator(f"#card-{QUEEN_VICTORIA}")
    expect(queen.locator(".card-summary")).to_contain_text(PRICE)
    expect(queen.locator(".card-summary")).to_contain_text("(confirm current rates and inclusions)")
    expect(queen.locator(".mini-badge.memory, .mini-badge.palliative")).to_have_count(0)
    expect(queen.locator(".claim-note")).to_contain_text("That is an unknown")
    expect(page.locator("#card-quappelle-house .category-tag")).to_have_text("Funding to confirm")
    registry = by_id[HELPING_HANDS]["registry_notes"]
    expect(helping.locator(".card-summary")).to_contain_text(registry)

    resources = page.locator("#resource-grid .resource-card")
    expect(resources.locator("h3")).to_have_text([resource["name"] for resource in data["navigation_resources"]])
    for resource in data["navigation_resources"]:
        card = resources.filter(has=page.get_by_role("heading", name=resource["name"], exact=True))
        source = resource["source_refs"][0]
        expect(card.locator(".source-mini a")).to_have_attribute("href", source["url"])
        expect(card.locator(".source-mini").filter(has=page.locator("a"))).to_contain_text(
            display_date(source["retrieved_on"]))
        if resource["id"] == ADMISSION:
            expect(card).to_contain_text(WAITLIST_CAVEAT)
    expect(page.locator("#footer-links a")).to_have_text(
        [f"{guide['label']} ↗" for guide in data["source_guides"]])


def run(site):
    try:
        from playwright.sync_api import expect, sync_playwright
    except ImportError as error:
        raise ValueError("browser setup: install requirements-browser.txt (see README)") from error
    expect.set_options(timeout=5000)
    assets = map_assets()
    data = load(site / "facilities.json")
    rows = data["facilities"]
    by_id = {row["id"]: row for row in rows}
    with serve(site) as origin, sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        print(f"Playwright {version('playwright')}; Chromium {browser.version}; "
              "Leaflet 1.9.4; markercluster 1.5.3.", flush=True)
        page = open_page(browser, origin, assets)
        check_search_and_map(expect, page, rows, by_id)
        print("PASS: Chromium cards, search, filter combinations, reset, map counts and marker popup.")
        check_evidence(expect, page, data, by_id)
        print("PASS: Chromium dates, scoped sources, qualifiers, prices and navigation resources.")
        page.close()

        fallback = open_page(browser, origin, {})
        expect(fallback.locator("#map-status")).to_have_text("Map library unavailable")
        expect(fallback.get_by_text("Interactive map could not load.")).to_be_visible()
        check_results(expect, fallback, rows, mapped_ui=False)
        fallback.get_by_role("searchbox").fill("Helping Hands")
        check_results(expect, fallback, [by_id[HELPING_HANDS]], mapped_ui=False)
        print("PASS: Chromium map-unavailable fallback retains searchable listings.")
        browser.close()


if __name__ == "__main__":
    try:
        run(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "site")
    except (ValueError, OSError, AssertionError) as error:
        raise SystemExit(f"FAIL: {error}") from error
