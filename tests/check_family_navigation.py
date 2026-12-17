"""Run against the loopback server in README.md with Playwright installed."""
import json
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ORIGIN = "http://127.0.0.1:8765/"
DATA = json.loads((Path(__file__).resolve().parents[1] / "site/facilities.json").read_text())
RESOURCES = {r["id"]: r for r in DATA["navigation_resources"]}
ADMISSION = "saskatchewan-special-care-home-admission"
SHORTCUT = f'a[href="#{ADMISSION}"]'
PROVINCE = RESOURCES[ADMISSION]["source_refs"][0]["url"]


def destination(page, target):
    heading = page.locator("#" + target)
    expect(page).to_have_url(ORIGIN + "#" + target)
    expect(heading).to_have_count(1)
    expect(heading).to_be_focused()
    page.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")
    expect(heading).to_be_in_viewport(ratio=1)
    assert heading.evaluate("h => h.matches('h2,h3') && getComputedStyle(h).outlineStyle !== 'none'")


def jump(page, start, target, next_control):
    page.locator(start).focus()
    link = page.locator(f'a[href="#{target}"]:focus')
    for _ in range(10):
        page.keyboard.press("Tab")
        if link.count():
            break
    expect(link).to_have_count(1)
    page.keyboard.press("Enter")
    destination(page, target)
    page.keyboard.press("Tab")
    expect(page.locator(next_control + ":focus")).to_have_count(1)


def check_cards(page):
    expect(page.locator(".resource-card")).to_have_count(3)
    for key, row in RESOURCES.items():
        card = page.locator(f'.resource-card[data-id="{key}"]')
        expect(card).to_be_visible()
        expect(card.locator("h3")).to_have_text(row["name"])
        expect(card).to_contain_text(row["service_description"])
        expect(card).to_contain_text("How to start " + row["eligibility_or_access"])
        sources = row["source_refs"]
        for source in sources:
            selector = ".availability-citation" if source.get("id") == "provincial-waitlist" else ".source-mini"
            scope = card.locator(selector).filter(has=page.locator("time"))
            expect(scope.locator("a")).to_be_visible()
            expect(scope.locator("a")).to_have_attribute("href", source["url"])
            expect(scope.locator("time")).to_have_attribute("datetime", source["retrieved_on"])
            expect(scope.locator("time")).to_be_visible()
        if key == ADMISSION:
            assert "approved and a bed isn’t available right away" in row["waitlist_guidance"]
            assert row["waitlist_source_ref"] == "provincial-waitlist"
            expect(card.locator("p").filter(has=page.locator(".availability-citation"))).to_contain_text(row["waitlist_guidance"])
        calls = card.locator('a[href^="tel:"]')
        if row["phone"]:
            expect(calls).to_have_attribute("href", "tel:3067662918")
            expect(calls).to_contain_text("306-766-2918")
            expect(card).to_contain_text("Fax: 306-766-7222")
        else:
            expect(calls).to_have_count(0)
            expect(card).not_to_contain_text("Fax:")
    assert page.locator(".hero-actions,.filter-top,#navigation,.faq,.resource-card").evaluate_all(
        "els => els.every(e => e.scrollWidth <= e.clientWidth) && document.documentElement.scrollWidth <= innerWidth")


def directory(page):
    page.goto(ORIGIN)
    expect(page.locator("#map-status")).to_contain_text("unavailable")
    check_cards(page)
    expect(page.locator("#snapshot-label time")).to_have_attribute("datetime", DATA["retrieved_on"])
    assert page.locator("#snapshot-label").inner_text() == page.locator("#footer-date").inner_text()
    expect(page.locator(".faq h3")).to_have_count(9)
    for url in (PROVINCE, PROVINCE.replace("special-care", "personal-care"),
                RESOURCES["regina-palliative-home-care-team"]["source_refs"][0]["url"]):
        expect(page.locator(f'.faq a[href="{url}"]')).to_be_visible()
    for key, phrases in {
        "sk-pch-9237": ["Reported vacancy", "not independently confirmed"],
        "private-queen-victoria-estates": ["select apartments", "unknown", "exclude care and medication-management"],
        "private-the-williston-harbour-landing": ["$2,850–$6,950/month", "No map pin", "no effective date"],
    }.items():
        card = page.locator("#card-" + key)
        for phrase in phrases:
            expect(card).to_contain_text(phrase)
        expect(card.locator(".availability-report time").filter(has_text="Reported")).to_have_count(0)

    cards = page.locator(".facility-card")
    groups = [r for r in DATA["facilities"] if r["category"] in ("private", "public")]
    for setting in ("private", "public"):
        page.locator(f'[data-type="{setting}"]').click()
    expect(cards).to_have_count(len(groups))
    for feature in ("memory", "palliative"):
        page.locator(f'[data-feature="{feature}"]').click()
    expect(cards).to_have_count(sum(r["has_memory_support_evidence"] and r["has_end_of_life_evidence"] for r in groups))
    page.locator("#search").fill("no-such-home")
    expect(cards).to_have_count(0)
    check_cards(page)
    faq_return = '.faq a[href="#explore-title"]'
    jump(page, ".primary-link", "faq", faq_return)
    jump(page, "#faq", ADMISSION, ".availability-citation a")
    page.go_back()
    expect(page).to_have_url(ORIGIN + "#faq")
    jump(page, "#faq", "navigation-title", ".resource-card a")
    jump(page, "#navigation-title", "explore-title", ".filter-top a")
    jump(page, "#explore-title", "faq", faq_return)
    jump(page, "#faq", "explore-title", ".filter-top a")
    jump(page, ".primary-link", "navigation-title", ".resource-card a")
    jump(page, ".primary-link", ADMISSION, ".availability-citation a")
    expect(page.locator("#search")).to_have_value("no-such-home")
    expect(page.locator('.filter-chip[aria-pressed="true"]')).to_have_count(4)
    page.locator("#clear-filters").click()
    expect(cards).to_have_count(70)
    expect(page.locator("#search")).to_have_value("")
    expect(page.locator('.filter-chip[aria-pressed="true"]')).to_have_count(0)


def delayed(page):
    page.goto("about:blank")
    pending = []
    page.route("**/facilities.json", lambda route: pending.append(route))
    for mode in ("direct", "reload", "change"):
        if mode != "direct":
            page.reload(wait_until="domcontentloaded")
        else:
            page.goto(ORIGIN + "#" + ADMISSION, wait_until="domcontentloaded")
        expect(page.locator("#admission-shortcut")).to_be_hidden()
        if mode == "change":
            page.locator('.hero-actions a[href="#faq"]').click()
            destination(page, "faq")
        pending.pop().continue_()
        expect(page.locator("#admission-shortcut")).to_be_visible()
        destination(page, "faq" if mode == "change" else ADMISSION)
    page.unroute("**/facilities.json")


def failures(page):
    for resources in ([r for key, r in RESOURCES.items() if key != ADMISSION], [], None):
        def respond(route):
            if resources is None:
                route.abort()
            else:
                route.fulfill(json={**DATA, "navigation_resources": resources})

        page.route("**/facilities.json", respond)
        page.goto(ORIGIN)
        grid = page.locator("#resource-grid")
        expect(grid).not_to_contain_text("Loading")
        expect(page.locator(SHORTCUT)).to_have_count(2)
        for link in page.locator(SHORTCUT).all():
            expect(link).to_be_hidden()
        expect(page.locator(f'.faq a[href="{PROVINCE}"]')).to_be_visible()
        if resources:
            expect(grid.locator("article")).to_have_count(2)
            expect(grid.locator('a[href^="tel:"]')).to_be_visible()
        else:
            expect(grid).to_contain_text("unavailable" if resources == [] else "could not be loaded")
        page.locator('.hero-actions a[href="#faq"]').click()
        destination(page, "faq")
        page.unroute("**/facilities.json")


if __name__ == "__main__":
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        print("Chromium", browser.version)
        for width, height in ((1280, 800), (320, 700)):
            page = browser.new_page(viewport={"width": width, "height": height})
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.route("**/*", lambda r: r.continue_() if r.request.url.startswith(ORIGIN) else r.abort())
            directory(page)
            delayed(page)
            failures(page)
            assert not errors, errors
            print(f"PASS {width} × {height}")
            page.close()
        browser.close()
