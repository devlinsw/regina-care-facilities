"""Local Chromium journey checks. See README for offline fixtures."""
import hashlib
import json
import os
import re
import unittest
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
DATA = json.loads((ROOT / "site/facilities.json").read_text())
ALL = DATA["facilities"]
SIZES = [(1280, 800), (390, 844)]
ADMISSION = "#saskatchewan-special-care-home-admission"


class Static(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class Journey(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for line in (ROOT / "browser_tests/SHA256SUMS").read_text().splitlines():
            digest, name = line.split()
            if hashlib.sha256((ROOT / name).read_bytes()).hexdigest() != digest:
                raise ValueError(name)
        server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Static, directory=ROOT / "site"))
        cls.addClassCleanup(server.server_close)
        Thread(target=server.serve_forever, daemon=True).start()
        cls.addClassCleanup(server.shutdown)
        cls.url = f"http://127.0.0.1:{server.server_port}/"
        pw = sync_playwright().start()
        cls.addClassCleanup(pw.stop)
        cls.browser = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"))
        cls.addClassCleanup(cls.browser.close)

    @contextmanager
    def visit(self, size=SIZES[0], fail=None, delay=None, motion="reduce", random_seed=1729):
        context = self.browser.new_context(viewport=dict(zip(("width", "height"), size)),
                                           has_touch=size[0] <= 667, reduced_motion=motion)
        errors = []
        held = []
        p = context.new_page()
        p.set_default_timeout(3500)
        p.on("pageerror", lambda e: errors.append(str(e)))

        def serve(route):
            url = route.request.url
            parts = urlsplit(url)
            name = Path(parts.path).name
            if parts.hostname.endswith(".tile.openstreetmap.org"):
                name = "tiles"
            if name == delay and not held:
                held.append(route)
                return
            if name == fail:
                return route.abort()
            if url.startswith(self.url):
                return route.continue_()
            if name == "tiles":
                return route.fulfill(content_type="image/svg+xml",
                                     body='<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256"/>')
            if parts.hostname == "unpkg.com" and name in (
                    "leaflet.css", "leaflet.js", "leaflet.markercluster.js"):
                return route.fulfill(path=ROOT / "browser_tests/assets" / name,
                                     headers={"Access-Control-Allow-Origin": "*"})
            errors.append(url)
            route.abort()

        context.route("**/*", serve)
        p.add_init_script(f"""let randomState = {random_seed};
        Math.random = () => {{
          randomState = randomState * 48271 % 2147483647;
          return randomState / 2147483647;
        }};
        document.addEventListener('DOMContentLoaded', () => {{
          window.updates = [];
          document.querySelectorAll('[role=status]').forEach(el =>
            new MutationObserver(() => updates.push([el.id,el.textContent]))
              .observe(el,{{childList:true,subtree:true,characterData:true}}));
        }})""")
        try:
            p.goto(self.url + (ADMISSION if delay == "facilities.json" else ""), wait_until="domcontentloaded")
            if delay:
                for _ in range(100):
                    if held:
                        break
                    p.wait_for_timeout(20)
                self.assertTrue(held)
                if delay == "facilities.json":
                    expect(p.locator("#result-count")).to_contain_text("Loading")
                    held[0].continue_()
                else:
                    p.locator("#search").fill("Victoria Park")
                    held[0].fulfill(path=ROOT / "browser_tests/assets" / delay,
                                    headers={"Access-Control-Allow-Origin": "*"})
            if fail == "facilities.json":
                expect(p.locator("#result-count")).to_contain_text("Try refreshing")
                expect(p.locator(".empty-state")).to_contain_text("Try refreshing")
                expect(p.locator("#map-status")).to_have_text("Data unavailable")
                fail = None
                p.reload()
            if fail in ("leaflet.css", "leaflet.js"):
                expect(p.locator("#map-status")).to_contain_text("unavailable")
                expect(p.locator("#map")).to_be_hidden()
            else:
                expect(p.locator("#map-status")).to_have_text("Map ready")
                expect(p.locator(".map-marker, .marker-cluster").first).to_be_visible()
            p._caremap_session_order = p.locator(".facility-card").evaluate_all("els=>els.map(e=>e.dataset.id)")
            yield p
            self.assertEqual(errors, [])
        except Exception:
            print(size, fail, delay, p.evaluate("""() => [document.activeElement.outerHTML.slice(0,150),
                  ...Array.from(document.querySelectorAll('[role=status]'), e=>e.textContent)]"""), errors)
            raise
        finally:
            context.close()

    def results(self, p, rows):
        n = len(rows)
        pins = sum(bool(r.get("coordinates")) and r.get("address_role") not in
                   ("leasing", "administrative") for r in rows)
        total = {0: "No matching care options", 1: "1 care option"}.get(n, f"{n} care options")
        tail = "has a map pin" if n == 1 else "have map pins"
        expect(p.locator("#result-count")).to_have_text(f"{total}. {pins} of {n} {tail}.")
        expected_ids = {r["id"] for r in rows}
        actual_ids = p.locator(".facility-card").evaluate_all("els=>els.map(e=>e.dataset.id)")
        self.assertEqual(len(actual_ids), len(expected_ids))
        self.assertEqual(set(actual_ids), expected_ids)
        expected_order = [item_id for item_id in p._caremap_session_order if item_id in expected_ids]
        self.assertEqual(actual_ids, expected_order)

    def focused(self, p, selector):
        node = p.locator(selector).first
        expect(node).to_be_focused()
        expect(node).to_be_in_viewport()
        expect(node).to_have_css("outline-style", "solid")

    def test_entry(self):
        for size in SIZES:
            with self.subTest(size=size), self.visit(size) as p:
                key = p.keyboard.press
                key("Tab")
                self.focused(p, ".skip-link")
                key("Enter")
                for attempt in range(2):
                    self.focused(p, "#explore-title")
                    key("Tab")
                    self.focused(p, '.filter-top a[href="#faq"]')
                    key("Tab")
                    self.focused(p, "[data-type=public]")
                    for _ in range(8):
                        key("Tab")
                    self.focused(p, ".results-head a")
                    key("Enter")
                    self.focused(p, "#listing-title")
                    key("Tab")
                    self.focused(p, ".listing-panel header a")
                    if not attempt:
                        key("Enter")
                key("Tab")
                if size == SIZES[0]:
                    self.focused(p, "#facility-list")
                    key("PageDown")
                    p.wait_for_function("document.querySelector('#facility-list').scrollTop>0")
                    key("Tab")
                    # A pending native PageDown can move the link after focus arrives.
                    p.wait_for_timeout(400)
                self.focused(p, ".facility-card a")
                key("Shift+Tab")
                if size == SIZES[0]:
                    key("Shift+Tab")
                self.focused(p, ".listing-panel header a")
                for _ in range(10):
                    key("Tab")
                self.assertFalse(p.locator(".facility-card").first.locator(":focus").count())
                self.focused(p, ".facility-card :focus")
                p.locator(".facility-card summary").last.focus()
                key("Tab")
                self.focused(p, ".pathway-card a")
                key("Shift+Tab")
                expect(p.locator(".facility-card summary").last).to_be_focused()

    def test_boundaries(self):
        with self.visit((921, 600)) as p:
            group = p.get_by_role("group", name="Care option results")
            for compact in [(920, 600), (921, 599)]:
                for child in (False, True):
                    expect(group).to_have_count(1)
                    self.assertTrue(group.evaluate("e=>e.scrollHeight>e.clientHeight"))
                    target = ".facility-card a" if child else "#facility-list"
                    p.locator(target).first.focus()
                    p.set_viewport_size(dict(zip(("width", "height"), compact)))
                    expect(group).to_have_count(0)
                    expect(p.locator("#facility-list")).not_to_have_attribute("tabindex", "0")
                    expect(p.locator(target if child else "#listing-title").first).to_be_focused()
                    p.set_viewport_size({"width": 921, "height": 600})
                    expect(group).to_have_count(1)

    def test_desktop_listing_scroll_keeps_map_usable(self):
        with self.visit((1280, 800)) as p:
            panel = p.locator(".listing-panel")
            listing = p.locator("#facility-list")
            panel.scroll_into_view_if_needed()
            self.assertTrue(listing.evaluate("e => e.scrollHeight > e.clientHeight"))
            expect(listing).to_have_attribute("tabindex", "0")
            expect(listing).to_have_attribute("role", "group")

            before = p.evaluate("scrollY")
            bounds = listing.bounding_box()
            p.mouse.move(bounds["x"] + bounds["width"] / 2, bounds["y"] + 80)
            p.mouse.wheel(0, 480)
            p.wait_for_function("document.querySelector('#facility-list').scrollTop > 0")
            self.assertEqual(p.evaluate("scrollY"), before)

            map_panel = p.locator(".map-panel")
            expect(map_panel).to_be_in_viewport()
            zoom_in = p.locator(".leaflet-control-zoom-in")
            expect(zoom_in).to_be_visible()
            markers_before = p.locator("#map .leaflet-marker-icon").count()
            zoom_in.click()
            p.wait_for_function("before => document.querySelectorAll('#map .leaflet-marker-icon').length !== before",
                                arg=markers_before)

    def test_phone_listing_uses_page_scroll_at_390px(self):
        with self.visit((390, 844)) as p:
            listing = p.locator("#facility-list")
            panel = p.locator(".listing-panel")
            panel.scroll_into_view_if_needed()
            expect(listing).not_to_have_attribute("tabindex", "0")
            self.assertNotEqual(listing.evaluate("e => getComputedStyle(e).overflowY"), "auto")
            self.assertEqual(p.evaluate("document.documentElement.scrollWidth"), 390)

            before = p.evaluate("scrollY")
            bounds = listing.bounding_box()
            p.mouse.move(bounds["x"] + bounds["width"] / 2, bounds["y"] + 80)
            p.mouse.wheel(0, 480)
            p.wait_for_function("scrollY > 0")
            self.assertGreater(p.evaluate("scrollY"), before)
            self.assertEqual(listing.evaluate("e => e.scrollTop"), 0)

    def test_filters(self):
        for size in SIZES:
            with self.subTest(size=size), self.visit(size) as p:
                self.assertEqual(len(ALL), 70)
                self.results(p, ALL)
                expect(p.locator("#result-count")).to_contain_text("62 of 70")
                expect(p.locator('[aria-pressed=false]')).to_have_count(6)
                expect(p.locator(".searchbox")).to_be_visible()
                search = p.get_by_role("searchbox", name="Search by name, address, care type, or service")
                expect(search).to_have_value("")
                clear = p.locator("#clear-filters")
                for query, field in [("  qUeen VicToria  ", "name"), ("4518 Montague", "address")]:
                    search.fill(query)
                    self.results(p, [r for r in ALL if query.lower().strip() in r[field].lower()])
                    self.focused(p, "#search")
                clear.press("Enter")
                for sequence in [("private", "public"), ("palliative",), ("memory", "palliative", "private")]:
                    active = set()
                    for label in sequence:
                        chip = p.locator(f'[data-type="{label}"],[data-feature="{label}"]')
                        name = chip.inner_text().replace("\n", " ").strip()
                        chip.press("Space")
                        expect(chip).to_have_accessible_name(name)
                        expect(chip).to_be_focused()
                        expect(chip).to_have_attribute("aria-pressed", "true")
                        expect(chip.locator(".checkmark")).to_be_visible()
                        active.add(label)
                        types = active & {"private", "public"}
                        rows = [r for r in ALL if (not types or r["category"] in types)
                                and ("memory" not in active or r["has_memory_support_evidence"])
                                and ("palliative" not in active or r["has_end_of_life_evidence"])]
                        self.results(p, rows)
                    if len(active) == 3:
                        search.fill("Archangels")
                        self.results(p, [r for r in rows if "Archangels" in r["name"]])
                    clear.press("Enter")
                    self.results(p, ALL)
                    expect(clear).to_be_focused()
                    expect(search).to_have_value("")
                    expect(p.locator('[aria-pressed=false]')).to_have_count(6)

    def test_college_park_first_memory_care_mention(self):
        for size in ((1280, 800), (390, 844), (375, 812)):
            with self.subTest(size=size), self.visit(size) as p:
                search = p.get_by_role("searchbox", name="Search by name, address, care type, or service")
                search.fill("College Park II")
                card = p.locator('[data-id="sk-pch-8457"]')
                expect(card).to_be_visible()
                expect(card.locator("details[open]")).to_have_count(0)
                visible = card.inner_text()
                first_memory = visible.lower().index("memory care")
                self.assertIn("All Seniors Care advertises assisted living,", visible[:first_memory])
                self.assertIn("Service note: Not specified:", visible)
                self.assertIn("Ask whether a suitable room is available.", visible)
                self.assertIn("Published capacity: 58", visible)
                self.assertIn("58 residents as this home’s overall capacity", visible)
                self.assertNotIn("May offer memory support", visible)
                self.assertEqual(p.evaluate("document.documentElement.scrollWidth"), size[0])

                p.locator("[data-feature=memory]").click()
                self.results(p, [r for r in ALL if r["id"] == "sk-pch-8457"])
                expect(card.locator("details[open]")).to_have_count(0)

    def test_feedback(self):
        for size in SIZES:
            with self.subTest(size=size), self.visit(size) as p:
                expect(p.locator("#result-count")).to_have_attribute("aria-atomic", "true")
                expect(p.locator("#facility-list")).not_to_have_attribute("aria-live", re.compile(".+"))
                search = p.locator("#search")
                p.evaluate("updates.length=0")
                search.press_sequentially("Victoria Park")
                self.results(p, [r for r in ALL if "Victoria Park" in r["name"]])
                search.fill("Queen Victoria")
                p.wait_for_timeout(450)  # Allow even a redundant debounced mutation to arrive.
                self.assertEqual(p.evaluate("updates"), [["result-count", "1 care option. 1 of 1 has a map pin."]])
                search.fill("Campbell Care Home")
                self.results(p, [r for r in ALL if "Campbell Care Home" in r["name"]])
                expect(p.locator("#map-status")).to_contain_text("No matching")
                expect(p.locator(".map-marker")).to_have_count(0)
                expect(p.locator("summary")).to_be_visible()
                search.fill("zzzzzz")
                self.results(p, [])
                expect(p.locator(".empty-state")).to_contain_text("Clear filters or try a broader search.")
                search.fill("Victoria Park")
                p.locator("#clear-filters").press("Enter")
                p.wait_for_timeout(450)
                self.results(p, ALL)
                self.assertEqual(p.evaluate("updates.map(u=>u[0])"),
                                 ["result-count", "map-status", "result-count", "result-count",
                                  "map-status", "result-count"])

    def test_recovery(self):
        for fail in ("leaflet.css", "leaflet.js", "leaflet.markercluster.js", "tiles", "facilities.json"):
            with self.subTest(failure=fail), self.visit(fail=fail) as p:
                if fail == "leaflet.markercluster.js":
                    expect(p.locator(".map-marker")).to_have_count(62)
                if fail == "tiles":
                    expect(p.locator("#tile-status")).to_contain_text("could not load")
                p.locator("#search").fill("Queen Victoria")
                p.locator("[data-type=private]").press("Space")
                self.results(p, [r for r in ALL if "Queen Victoria" in r["name"]])
                if fail == "tiles":
                    self.assertEqual(p.evaluate("updates.filter(u=>u[0]==='tile-status').length"), 1)
                    p.locator(".map-marker").press("Enter")
                    expect(p.locator(".popup-link")).to_be_focused()
                    p.keyboard.press("Escape")
                p.locator("summary").press("Space")
                expect(p.locator("details[open] a").first).to_be_visible()
                p.locator("#clear-filters").press("Enter")
                self.results(p, ALL)

    def test_delayed_requests(self):
        with self.visit(delay="facilities.json") as p:
            self.focused(p, ADMISSION)
        with self.visit(delay="leaflet.js") as p:
            expect(p.locator(".map-marker")).to_have_accessible_name(re.compile("Victoria Park"))
            expect(p.locator("#search")).to_be_focused()
            self.results(p, [r for r in ALL if "Victoria Park" in r["name"]])

    def test_map(self):
        cases = [(SIZES[0], "reduce", 31415), (SIZES[0], "reduce", 27182),
                 (SIZES[1], "reduce", 31415), (SIZES[0], "no-preference", 31415)]
        for size, motion, seed in cases:
            with self.subTest(size=size, motion=motion, seed=seed), self.visit(size, motion=motion, random_seed=seed) as p:
                area = p.get_by_role("group", name="Interactive map of care locations")
                expect(area).to_have_accessible_description(re.compile("arrow"))
                if motion == "reduce":
                    area.focus()
                    for action in ["ArrowRight", "ArrowLeft", "Shift+Equal", "-"]:
                        self.move(p, lambda: p.keyboard.press(action))
                    cluster = p.get_by_role("button", name=re.compile("Explore [0-9]+ care locations")).first
                    key = "Enter" if size == SIZES[0] else "Space"
                    self.move(p, lambda: cluster.press(key))
                    expect(area).to_be_focused()
                p.locator("#search").fill("Victoria Park")
                row = next(r for r in ALL if "Victoria Park" in r["name"])
                self.results(p, [row])
                pin = p.get_by_role("button", name=re.compile("^Victoria Park"))
                action = p.get_by_role("button", name="View listing for " + row["name"])
                p.locator("#search").focus()
                for selector in ("#clear-filters", ".results-head a", "[data-pan='0,-100']",
                                 "[data-pan='-100,0']", "[data-pan='100,0']", "[data-pan='0,100']",
                                 "#map", ".map-marker"):
                    p.keyboard.press("Tab")
                    self.focused(p, selector)
                for key in ("Enter", "Space"):
                    pin.press(key)
                    expect(action).to_be_focused()
                    expect(action).to_be_in_viewport()
                    if key == "Space":
                        p.keyboard.press("Tab")
                        self.focused(p, ".leaflet-popup-close-button")
                        p.keyboard.press("Enter")
                    else:
                        p.keyboard.press("Escape")
                    expect(pin).to_be_focused()
                pin.press("Enter")
                action.press("Enter")
                self.focused(p, "#card-" + row["id"] + " h3")
                expect(action).to_have_count(0)
                p.keyboard.press("Tab")
                self.focused(p, ".card-actions a[href^=tel]")
                p.keyboard.press("Shift+Tab")
                self.focused(p, "#facility-list" if size == SIZES[0] else ".listing-panel header a")

    def test_map_coverage_precision_and_unpinned_listing(self):
        expected_pins = [r for r in ALL if r.get("coordinates") and
                         r.get("address_role") not in ("leasing", "administrative")]
        self.assertEqual((len(ALL), len(expected_pins)), (70, 62))
        approximate = next(r for r in expected_pins
                           if r["coordinates"].get("precision") == "street_or_area_approximation")
        leasing = next(r for r in ALL if r.get("address_role") == "leasing")

        for size in SIZES:
            with self.subTest(size=size), self.visit(size) as p:
                self.results(p, ALL)
                expect(p.locator(".leaflet-control-attribution")).to_contain_text("OpenStreetMap contributors")

                p.locator("#search").fill(approximate["name"])
                self.results(p, [approximate])
                expect(p.locator("#card-" + approximate["id"] + " .mini-badge")).to_have_text(
                    "Approximate street/area pin")
                expect(p.locator(".map-marker")).to_have_accessible_name(
                    re.compile(re.escape(approximate["name"]) + ".*Approximate street/area pin"))

                p.locator("#search").fill(leasing["name"])
                self.results(p, [leasing])
                card = p.locator("#card-" + leasing["id"])
                expect(card).to_contain_text("Leasing address")
                expect(card.locator(".mini-badge")).to_have_text("No map pin")
                expect(p.locator(".map-marker")).to_have_count(0)
                expect(p.locator("#map-status")).to_have_text("No matching listings have map pins")

        with self.visit(fail="leaflet.js") as p:
            self.results(p, ALL)
            expect(p.locator("#map")).to_be_hidden()
            expect(p.locator("#map-status")).to_contain_text("Use the care option listings below")
            expect(p.locator("#facility-list .facility-card")).to_have_count(70)
            expect(p.locator("#map-note")).to_contain_text("OpenStreetMap")

    def move(self, p, perform):
        selector = ".leaflet-map-pane, .leaflet-tile"
        positions = "els=>els.map(e=>e.src || e.style.transform).join('|')"
        before = p.locator(selector).evaluate_all(positions)
        perform()
        p.wait_for_function(f"old=>({positions})(Array.from(document.querySelectorAll('{selector}')))!==old",
                            arg=before)
        p.wait_for_timeout(350)  # Let Leaflet finish keyboard pan before reversing.

    def test_touch(self):
        with self.visit(SIZES[1]) as p:
            p.locator("[data-type=private]").tap()
            p.locator("#search").fill("Victoria Park")
            for control in ("[data-pan='100,0']", "[data-pan='-100,0']", ".leaflet-control-zoom-in",
                            ".leaflet-control-zoom-out"):
                self.move(p, p.locator(control).tap)
            p.locator(".map-marker").tap()
            p.locator(".popup-link").tap()
            expect(p.locator(".facility-card h3")).to_be_focused()
            p.locator("summary").tap()
            expect(p.locator("details[open]")).to_be_visible()
            p.locator("#clear-filters").tap()
            self.results(p, ALL)
            p.locator(".results-head a").tap()
            expect(p.locator("#listing-title")).to_be_focused()

    def test_details_and_guidance(self):
        for size in SIZES:
            with self.subTest(size=size), self.visit(size) as p:
                for query in ("Queen Victoria", "Helping Hands", "Victoria Park"):
                    row = next(r for r in ALL if query in r["name"])
                    p.locator("#search").fill(query)
                    card = p.locator("#card-" + row["id"])
                    expect(card.locator("h3")).to_have_text(row["name"])
                    for report in row.get("availability_reports", []):
                        expect(card).to_contain_text(report["text"])
                        if report.get("includes_published_price"):
                            expect(card).to_contain_text(row["price_as_published"])
                    if row.get("phone"):
                        if row.get("contact_methods"):
                            for method in row["contact_methods"]:
                                if method["type"] == "phone":
                                    dial = re.sub(r"[^+0-9]", "", method["value"])
                                    phone = card.locator(f'.card-actions a[href="tel:{dial}"]')
                                    expect(phone).to_have_accessible_name(
                                        method["source_label"] + " — call " + method["value"] + " for " + row["name"])
                                elif method["type"] == "email":
                                    email = card.locator(f'.card-actions a[href="mailto:{method["value"]}"]')
                                    expect(email).to_have_accessible_name(
                                        method["source_label"] + " — email " + method["value"] + " for " + row["name"])
                        else:
                            phone = card.locator(".card-actions a[href^=tel]")
                            expect(phone).to_have_accessible_name("Call " + row["phone"] + " for " + row["name"])
                            expect(phone).to_have_attribute("href", "tel:" + re.sub(r"[^+0-9]", "", row["phone"]))
                    coords = row["coordinates"]
                    directions = card.locator(".card-actions a[href^=https]")
                    expect(directions).to_have_accessible_name("Open map for " + row["name"])
                    expect(directions).to_have_attribute("href", f"https://www.openstreetmap.org/?mlat={coords['lat']}"
                                                         f"&mlon={coords['lon']}#map=17/{coords['lat']}/{coords['lon']}")
                    summary = card.locator("summary")
                    expect(summary).to_have_accessible_name(f"Sources ({len(row['sources'])}) for {row['name']}")
                    summary.press("Space")
                    expect(card.locator("details[open]")).to_have_count(1)
                    p.keyboard.press("Tab")
                    self.focused(p, ".source-item a")
                    for index, source in enumerate(row["sources"]):
                        citation = card.locator(".source-item").nth(index)
                        expect(citation.locator("a")).to_have_attribute("href", source["url"])
                        expect(citation.locator("time")).to_have_attribute("datetime", source["retrieved_on"])
                        expect(citation.locator("blockquote")).to_have_text(source["evidence_excerpt"])
                    p.keyboard.press("Shift+Tab")
                    expect(summary).to_be_focused()
                    p.keyboard.press("Enter")
                    expect(card.locator("details[open]")).to_have_count(0)
                expect(p.locator(".pathway-card")).to_have_count(3)
                expect(p.locator(".pathway-card a").last).to_have_attribute("href", "#explore-title")
                p.locator("#admission-shortcut").press("Enter")
                self.focused(p, ADMISSION)
                expect(p.locator(".resource-card")).to_have_count(3)
                for index, resource in enumerate(DATA["navigation_resources"]):
                    card = p.locator(".resource-card").nth(index)
                    expect(card.locator("h3")).to_have_text(resource["name"])
                    if resource.get("phone"):
                        expect(card.locator("a[href^=tel]")).to_have_accessible_name(
                            "Call " + resource["phone"] + " for " + resource["name"])
                    if resource.get("waitlist_guidance"):
                        expect(card).to_contain_text(resource["waitlist_guidance"])
                    expect(card.locator(".source-mini a")).to_have_attribute("href", resource["source_refs"][0]["url"])
                for selector in (".resource-card a", "#navigation > p a", ".faq a:visible", "#footer-links a"):
                    for link in p.locator(selector).all():
                        p.keyboard.press("Tab")
                        expect(link).to_be_focused()
                        expect(link).to_be_in_viewport()
                self.assertEqual(p.locator("#footer-links a").evaluate_all("els=>els.map(e=>e.getAttribute('href'))"),
                                 [g["url"] for g in DATA["source_guides"]])

    def test_footer_feedback(self):
        for size in (SIZES[0], SIZES[1], (320, 640)):
            with self.subTest(size=size), self.visit(size) as p:
                footer = p.locator("footer")
                feedback = footer.locator(".footer-feedback")
                expect(feedback).to_have_text(
                    "See something wrong or want to provide feedback? "
                    "Our contact email will be listed here once it’s available.")
                feedback.scroll_into_view_if_needed()
                expect(feedback).to_be_in_viewport()
                expect(footer.locator('a[href^="mailto:"]')).to_have_count(0)
                expect(feedback.locator("a, button, [tabindex]")).to_have_count(0)
                if size[0] < 920:
                    expect(footer.locator(".footer-row")).to_have_css("flex-direction", "column")
                self.assertTrue(p.evaluate("document.documentElement.scrollWidth <= innerWidth"))

    def test_reflow(self):
        for size in [(320, 640), (667, 375), (1280, 420)]:
            with self.subTest(size=size), self.visit(size) as p:
                for spacing in (False, True):
                    if spacing:
                        p.add_style_tag(content="""* {line-height:1.5!important;letter-spacing:.12em!important;
                            word-spacing:.16em!important} p {margin-bottom:2em!important}""")
                    p.locator("#clear-filters").press("Enter")
                    self.assertEqual(p.evaluate("document.documentElement.scrollWidth"), size[0])
                    p.locator("#search").fill("Queen Victoria")
                    p.locator("summary").press("Space")
                    for target in ("summary", ".source-item a", "#footer-links a"):
                        p.locator(target).first.focus()
                        self.focused(p, target)
                    self.assertEqual(p.evaluate("document.documentElement.scrollWidth"), size[0])
                    for selector in (".facility-list", ".listing-panel", ".resource-card", ".footer-links"):
                        self.assertTrue(p.locator(selector).evaluate_all(
                            "els=>els.every(e=>e.scrollWidth<=e.clientWidth+1)"), (selector, spacing))

    def test_visual_samples(self):
        for size in SIZES:
            with self.subTest(size=size), self.visit(size) as p:
                p.locator("[data-type=private]").press("Space")
                p.locator("#search").fill("Victoria Park")
                p.locator("summary").press("Space")
                for selector in ("[data-type=private]", "#search", "#clear-filters", ".results-head a",
                                 ".listing-panel header a", "summary", ".card-actions a", ".source-item a",
                                 "#footer-links a", ".map-pan button", ".leaflet-control-zoom-in", ".map-marker"):
                    self.target(p, selector)
                p.locator(".map-marker").press("Enter")
                for selector in (".popup-link", ".leaflet-popup-close-button"):
                    self.target(p, selector)
                for selector in (".filter-explainer", ".source-meta", ".caution-band", ".card-actions a",
                                 "[data-type=private]", ".popup-type", ".pin", ".source-item blockquote"):
                    self.contrast(p, selector)
                p.keyboard.press("Escape")
                p.locator("#search").focus()
                self.contrast(p, "#search", "borderTopColor")
                self.contrast(p, "#search", "outlineColor")

    def test_service_label_layout_and_contrast(self):
        for size in SIZES:
            with self.subTest(size=size), self.visit(size) as p:
                for feature, category in (("memory", "Memory"), ("palliative", "Palliative")):
                    p.locator("#clear-filters").click()
                    p.locator(f"[data-feature={feature}]").click()
                    cue = p.get_by_text(category, exact=True).first
                    expect(cue).to_be_visible()
                    label = cue.locator("..")
                    self.contrast(p, f".service-label--{feature} .service-label__category")
                    self.assertTrue(label.evaluate("e => e.scrollWidth <= e.clientWidth + 1"))
                    self.assertEqual(p.evaluate("document.documentElement.scrollWidth"), size[0])

    def test_source_provenance_labels(self):
        for size in SIZES:
            with self.subTest(size=size), self.visit(size) as p:
                cases = {
                    "sha-harmony-meadows": ("SHA facility page", "Government guidance"),
                    "quappelle-house": ("Facility or operator source", "Government inspection listing"),
                    "regina-wascana-grace-hospice": ("Facility or operator source",),
                }
                for identifier, expected in cases.items():
                    details = p.locator(f"#card-{identifier} .source-details")
                    details.locator("summary").click()
                    labels = details.locator(".source-meta").all_text_contents()
                    for label in expected:
                        self.assertTrue(any(entry.startswith(label + " ·") for entry in labels), labels)
                self.assertTrue(p.evaluate("document.documentElement.scrollWidth <= innerWidth"))

    def target(self, p, selector):
        node = p.locator(selector).first
        node.scroll_into_view_if_needed()
        w, h, hit = node.evaluate("""e=>{
          const r=e.getBoundingClientRect();
          return [r.width,r.height,e.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2))];
        }""")
        self.assertTrue(min(w, h) >= 24 and hit, (selector, w, h, hit))

    def contrast(self, p, selector, prop="color"):
        # All sampled surfaces have opaque fills or fully transparent ancestors.
        fg, bg = p.locator(selector).first.evaluate("""(e,prop)=>{
          let parent=prop==='color'?e:e.parentElement;
          while(getComputedStyle(parent).backgroundColor==='rgba(0, 0, 0, 0)') parent=parent.parentElement;
          return [getComputedStyle(e)[prop],getComputedStyle(parent).backgroundColor];
        }""", prop)

        def luminance(rgb):
            self.assertTrue(rgb.startswith("rgb("), rgb)
            channels = [int(n)/255 for n in re.findall(r"\d+", rgb)]
            return sum(w * (c/12.92 if c <= .04045 else ((c+.055)/1.055)**2.4)
                       for w, c in zip((.2126, .7152, .0722), channels))

        low, high = sorted(map(luminance, (fg, bg)))
        ratio = (high + .05)/(low + .05)
        self.assertGreaterEqual(ratio, 4.5 if prop == "color" else 3, (selector, fg, bg))
