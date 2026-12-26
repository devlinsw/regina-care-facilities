// Run against the loopback server in README.md. Never fetch third-party assets.
const { chromium } = require("playwright");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const data = require("../site/facilities.json");
const origin = process.env.CAREMAP_BROWSER_ORIGIN || "http://127.0.0.1:18765/";
const errors = [];
let sessionOrder = [];

async function open(browser, timezoneId, width, map, randomSeed) {
  const page = await browser.newPage({timezoneId, viewport: {width, height: 900}, reducedMotion: "reduce"});
  page.setDefaultTimeout(6000);
  await page.addInitScript(seed => {
    let state = seed;
    Math.random = () => {
      state = state * 48271 % 2147483647;
      return state / 2147483647;
    };
  }, randomSeed);
  page.on("pageerror", error => errors.push(error.message));
  await page.route("**/*", route => {
    const url = route.request().url();
    if (url.startsWith(origin)) return route.continue();
    if (map && url.startsWith("https://unpkg.com/leaflet@1.9.4/dist/leaflet.")) {
      const asset = url.split("/").pop();
      const local = path.join(__dirname, "..", "browser_tests", "assets", asset);
      const resolved = fs.existsSync(local) ? local : require.resolve("leaflet/dist/" + asset);
      return route.fulfill({path: resolved,
        headers: {"Access-Control-Allow-Origin": "*"}});
    }
    return route.abort();
  });
  await page.goto(origin);
  await page.waitForSelector('html[data-ready="true"]');
  assert.equal(await page.locator(".resource-card h3").count(), 3);
  assert.match(await page.locator("#resource-grid").innerText(), /If your admission is approved.*wait list/);
  assert.doesNotMatch(await page.locator("body").innerText(), /could not be loaded|Loading resources|Loading care options/i);
  return page;
}

async function cards(page, expected, date = "Updated November 25, 2026 (directory import)") {
  const rows = await page.locator(".facility-card").evaluateAll(nodes => nodes.map(node => ({
    id: node.dataset.id, bottom: node.lastElementChild.innerText,
    dates: node.querySelectorAll(".card-update").length,
    closed: node.lastElementChild.previousElementSibling.matches("details:not([open])"),
    text: node.innerText
  })));
  const expectedIds = new Set(expected.map(item => item.id));
  const expectedOrder = sessionOrder.filter(id => expectedIds.has(id));
  assert.deepEqual(rows.map(row => row.id), expectedOrder);
  for (const row of rows) {
    assert.equal(row.bottom, date);
    assert.equal(row.dates, 1);
    assert(row.closed);
    assert.equal(row.text.split(date).length, 2);
  }
  for (const selector of ["#snapshot-label", "#footer-date"]) {
    assert.equal(await page.locator(selector).innerText(), date);
  }
  assert.equal((await page.locator("body").innerText()).split("Costs are approximate.").length, 2);
  return name => {
    const row = rows.find(row => row.text.split("\n")[0].includes(name));
    assert(row, name);
    return row.text.replace(/\s+/g, " ");
  };
}

async function actual(page) {
  assert.match(await page.locator(".listing-panel header").innerText(), /randomized order.*does not indicate ranking or suitability/i);
  const text = await cards(page, data.facilities);
  assert.match(text("Albert Park"), /Call .*Published capacity/);
  assert.doesNotMatch(text("Albert Park"), /cost|May offer|vacancy/i);
  assert.match(text("Archangels"), /May offer memory support.*May offer palliative.*secondary directory.*\$5,300\/month.*\$6,500\/month.*\$7,500\/month.*November 18, 2026.*Cost note:.*malformed \$5,300–\$0/i);
  assert.match(text("Harvest Haven"), /Cannot admit.*Approx. cost: \$4,799\/month\./);
  assert.match(text("Broadway"), /Approx. cost: Starting at \$2,950; no effective date/);
  assert.match(text("Mutchmor"), /shared-bath room \$1,518.*couple \$4,398.*couple \$3,906/);
  assert.match(text("Victoria Park"), /\$4,560.*\$5,450.*\$6,675.*unit type.*unspecified/);
  for (const name of ["Mutchmor", "Victoria Park"]) assert(!text(name).includes("Approx. cost range"));
  assert.match(text("Green Falls"), /Cost note:.*prices and inclusions vary/);
  assert(!text("Green Falls").includes("$"));
  assert.match(text("Williston"), /Leasing address.*No map pin.*\$2,125\/month.*\$2,950\/month.*Approx. cost range:.*\$2,850–\$6,950\/month.*conflict/);
  const queen = text("Queen Victoria");
  assert.match(queen, /select apartments.*estimated wait.*join are unknown.*Approx. cost:.*exclude care and medication-management/);
  for (const amount of ["$2,945/month", "$5,495/month"]) assert.equal(queen.split(amount).length, 2);
  assert.equal(await page.locator("#card-private-queen-victoria-estates .availability-citation a").count(), 2);
  assert.match(text("Helping Hands"), /Registry-listed number — call 306-501-3936.*Operator-listed Regina office — call 306-545-7733.*May offer supervision.*Described by the operator.*May offer meals.*operator’s site.*Current availability unknown.*Reported vacancy for an individual or a couple.*The source gave no report date.*Source retrieved November 25, 2026/);
  const helpingCard = page.locator("#card-sk-pch-9237");
  const listedContacts = await helpingCard.locator(".card-actions a[href^=tel]").evaluateAll(nodes => nodes.map(node => ({
    label: node.firstChild.textContent, href: node.getAttribute("href")
  })));
  assert.deepEqual(listedContacts, [
    {label:"Registry-listed number — call 306-501-3936",href:"tel:3065013936"},
    {label:"Operator-listed Regina office — call 306-545-7733",href:"tel:3065457733"},
  ]);
  assert.doesNotMatch(await helpingCard.innerText(), /Reported November 25, 2026/);
  const helpingSources = helpingCard.locator("details");
  assert.equal(await helpingCard.locator("details[open]").count(), 0);
  await helpingSources.locator("summary").press("Enter");
  assert.match(await helpingSources.innerText(), /At our Regina Helping Hands Care Home.*vacancy for an individual or a couple.*306-545-7733/s);
  await helpingSources.locator("summary").press("Enter");
  assert.doesNotMatch(text("Queen Victoria"), /Current availability unknown/);
  const riseCard = page.locator("#card-sk-pch-9233");
  assert.equal(await riseCard.locator('a[href="tel:+16395712700"]').count(), 1);
  assert.equal(await riseCard.locator('a[href="tel:3065593290"]').count(), 1);
  assert.equal(await riseCard.locator('a[href="mailto:info@riseagainsl.com"]').count(), 1);
  assert.match(text("Parkside"), /4520 Rae Street.*4540 Rae Street/);
  assert.match(text("William Booth"), /51 long-term-care beds.*53/);
  const pioneer = data.facilities.find(item => item.id === "sha-regina-pioneer-village");
  for (const term of ["Dementia Unit", "Complex Behavioural Unit", "Mental Health Unit"]) {
    await page.locator("#search").fill(term);
    const result = await cards(page, [pioneer]);
    assert.match(result("Regina Pioneer Village"), /specialized total: 93.*Dementia, Complex Behavioural and Mental Health units.*no unit-by-unit counts or current openings.*assessment for the appropriate unit/);
    assert.equal(await page.locator("#card-sha-regina-pioneer-village details[open]").count(), 0);
  }
  for (const name of ["Regina Lutheran", "Santa Maria"]) assert.match(text(name), /operator is unconfirmed/);
  await page.locator("#search").fill("");
  await cards(page, data.facilities);
  const summary = page.locator("summary").first();
  await publicAdmissionRoutes(page);
  await summary.focus();
  await page.keyboard.press("Enter");
  assert.equal(await page.locator("details[open]").count(), 1);
  await page.locator("details").evaluateAll(nodes => nodes.forEach(node => node.open = true));
  const expanded = await page.locator("body").innerText();
  assert.doesNotMatch(expanded, /handout match|redirect|research note|capability filters|night marker|cited text|page extraction/i);
  assert.equal(await page.locator("blockquote").count(), data.facilities.reduce((total, item) => total + item.sources.length, 0));
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  await page.locator("#search").fill("Archangels");
  const arch = data.facilities.filter(row => row.name.includes("Archangels"));
  await cards(page, arch);
  for (const control of ["[data-feature=memory]", "[data-feature=palliative]", "[data-type=private]"]) {
    await page.locator(control).click();
    await cards(page, arch);
  }
  await page.locator("#search").fill("zzzz-no-match");
  await cards(page, []);
  assert.match(await page.locator(".empty-state").innerText(), /Clear filters/);
  await page.locator("#clear-filters").click();
  await cards(page, data.facilities);
  await page.locator("#admission-shortcut").click();
  assert(await page.locator("#saskatchewan-special-care-home-admission").evaluate(node => node === document.activeElement));
}

async function publicAdmissionRoutes(page) {
  const homes = data.facilities.filter(item => item.category === "public" && item.record_type === "special_care_home");
  assert(homes.some(item => item.admission_pathway));
  assert(homes.some(item => !item.admission_pathway));
  assert.equal(await page.locator(".admission-guidance a").count(), homes.length);
  for (const item of homes) {
    const card = page.locator(`#card-${item.id}`);
    const route = card.locator(".admission-guidance a");
    assert.equal(await route.getAttribute("href"), "#saskatchewan-special-care-home-admission", item.name);
    assert.equal(await card.locator("details[open]").count(), 0, `${item.name} source details should start closed`);
    const ordered = await card.locator(".admission-guidance a, .card-actions a[href^=tel]")
      .evaluateAll(nodes => nodes.map(node => ({text: node.innerText, href: node.getAttribute("href")})));
    assert.equal(ordered[0].href, "#saskatchewan-special-care-home-admission", item.name);
    const phones = ordered.slice(1);
    const facilityPhone = Array.from(String(item.phone), character => /[0-9+]/.test(character) ? character : "").join("");
    if (item.admission_pathway) assert((await card.innerText()).includes(item.admission_pathway), item.name);
    if (item.admission_contact) {
      assert(phones[0].text.includes(item.admission_contact.label), item.name);
      const admissionPhone = Array.from(String(item.admission_contact.phone), character =>
        /[0-9+]/.test(character) ? character : "").join("");
      assert.equal(phones[0].href, `tel:${admissionPhone}`, item.name);
      assert.match(phones[1].text, /Facility enquiries — call/, item.name);
      assert.equal(phones[1].href, `tel:${facilityPhone}`, item.name);
    } else {
      assert.match(phones[0].text, /Facility enquiries — call/, item.name);
      assert.equal(phones[0].href, `tel:${facilityPhone}`, item.name);
    }
  }
  for (const id of ["private-the-williston-harbour-landing", "regina-wascana-grace-hospice"]) {
    assert.equal(await page.locator(`#card-${id} .admission-guidance`).count(), 0, id);
  }

  await page.locator("#search").fill("William Booth");
  const booth = page.locator("#card-william-booth-special-care-home");
  const route = booth.locator(".admission-guidance a");
  const swadd = booth.locator('.card-actions a[href="tel:3067667200"]');
  const facility = booth.locator('.card-actions a[href="tel:13065430655"]');
  await route.focus();
  await page.keyboard.press("Tab");
  assert(await swadd.evaluate(node => node === document.activeElement));
  await page.keyboard.press("Tab");
  assert(await facility.evaluate(node => node === document.activeElement));
  const rendered = await booth.innerText();
  assert.match(rendered, /SHA lists 51 long-term-care beds\. The Salvation Army lists 53\./);
  const sources = booth.locator("details");
  await sources.locator("summary").press("Enter");
  assert.match(await sources.innerText(), /Contact the SWADD general information number at \(306\) 766-7200/);
  await sources.locator("summary").press("Enter");
  await page.locator("#clear-filters").click();
  await cards(page, data.facilities);
}

async function fixtures(page) {
  const fixture = structuredClone(data);
  fixture.retrieved_on = "2026-11-25";
  const item = fixture.facilities[0];
  const audit = "Handout match note: matched by address.";
  Object.assign(item, {
    service_display: [{phrase: "Respite? Meals or snacks?", note: "Weekdays only."}, {phrase: "No nursing."}],
    registry_notes: "Initial Licence Date: 2020-03-04,Cannot admit residents at risk of wandering.",
    inspection_on: "2023-02-01", notes: audit, mapping_note: audit, operator: audit,
    availability_reports: [{kind: "vacancy", text: "Reported vacancy for one person.", reported_on: "2023-01-01", source_refs: ["fixture"]}],
    price_as_published: "$10/day–$20/day"
  });
  Object.assign(item.sources[0], {id: "fixture", evidence_excerpt: audit, supports: audit, retrieved_on: "2023-01-02"});
  Object.assign(fixture.facilities[1], {services: ["", "Unknown", "Cannot admit children"], price_as_published: "$10/day–$20/month"});
  await page.route(origin + "facilities.json", route => route.fulfill({json: fixture}));
  const reload = async () => {
    await page.reload();
    await page.waitForSelector('html[data-ready="true"]');
  };
  await reload();
  let text = await cards(page, fixture.facilities, "Updated November 25, 2026 (directory import)");
  assert.match(text("Albert Park"), /Call .*May offer Respite\? Meals or snacks\? Weekdays only\. Service note: No nursing.*Initial licence date March 4, 2020.*Cannot admit.*Inspection date February 1, 2023.*Approx. cost range:.*Reported January 1, 2023.*Source retrieved January 2, 2023.*Sources/);
  assert.match(text(fixture.facilities[1].name), /Service note: Cannot admit children.*Cost note:/);
  assert.doesNotMatch(await page.locator(".facility-card").first().textContent(), /Handout match/);
  let helpingText = await page.locator("#card-sk-pch-9237").innerText();
  assert.match(helpingText, /Current availability unknown.*Reported vacancy for an individual or a couple.*The source gave no report date.*Source retrieved November 25, 2026/s);
  assert.doesNotMatch(helpingText, /Reported November 25, 2026/);

  fixture.retrieved_on = "2026-11-26";
  await reload();
  text = await cards(page, fixture.facilities, "Updated November 26, 2026 (directory import)");
  helpingText = await page.locator("#card-sk-pch-9237").innerText();
  assert.match(helpingText, /Current availability unknown.*Source retrieved November 25, 2026/s);
  assert.doesNotMatch(helpingText, /Reported November 26, 2026/);

  fixture.facilities.find(row => row.id === "sk-pch-9237").sources.find(source => source.id === "private:private-helping-hands-personal-care-home:operator-vacancy").retrieved_on = "2026-11-27";
  await reload();
  text = await cards(page, fixture.facilities, "Updated November 26, 2026 (directory import)");
  helpingText = await page.locator("#card-sk-pch-9237").innerText();
  assert.match(helpingText, /Current availability unknown.*Source retrieved November 27, 2026/s);
  assert.doesNotMatch(helpingText, /Reported November 27, 2026/);
  assert.deepEqual(await page.locator('#card-sk-pch-9237 .card-actions a[href^=tel]').evaluateAll(nodes =>
    nodes.map(node => [node.firstChild.textContent,node.getAttribute("href")])), [
    ["Registry-listed number — call 306-501-3936","tel:3065013936"],
    ["Operator-listed Regina office — call 306-545-7733","tel:3065457733"],
  ]);
  const sourceDetails = page.locator("#card-sk-pch-9237 details");
  await sourceDetails.locator("summary").press("Enter");
  assert.match(await sourceDetails.innerText(), /At our Regina Helping Hands Care Home.*vacancy for an individual or a couple.*306-545-7733/s);
  await sourceDetails.locator("summary").press("Enter");

  for (const invalid of ["2025-02-29", undefined]) {
    fixture.retrieved_on = item.inspection_on = item.sources[0].retrieved_on = invalid;
    await reload();
    const fallback = await cards(page, fixture.facilities, "Update date unavailable");
    assert.match(fallback("Albert Park"), /Source date unavailable/);
    assert.doesNotMatch(fallback("Albert Park"), /Inspection date|2025-02-29/);
  }
}

async function run() {
  const browser = await chromium.launch({executablePath: process.env.CHROMIUM_PATH});
  try {
    const cases = process.env.CAREMAP_MAP_FALLBACK_ONLY
      ? [["Pacific/Kiritimati", 375, false]]
      : [["America/Regina", 1440, true], ["Pacific/Kiritimati", 375, false]];
    for (const [zone, width, map] of cases) {
      const page = await open(browser, zone, width, map, 12345);
      sessionOrder = await page.locator(".facility-card").evaluateAll(nodes => nodes.map(node => node.dataset.id));
      assert.equal(sessionOrder.length, data.facilities.length, "shuffle keeps every listing");
      assert.equal(new Set(sessionOrder).size, data.facilities.length, "shuffle does not duplicate listings");
      assert.deepEqual([...sessionOrder].sort(), data.facilities.map(item => item.id).sort(), "shuffle keeps the exact listing set");
      assert.notDeepEqual(sessionOrder, data.facilities.map(item => item.id), "default order is randomized");
      const freshPage = await open(browser, zone, width, map, 98765);
      const freshOrder = await freshPage.locator(".facility-card").evaluateAll(nodes => nodes.map(node => node.dataset.id));
      assert.deepEqual([...freshOrder].sort(), data.facilities.map(item => item.id).sort(), "fresh load keeps the exact listing set");
      assert.notDeepEqual(freshOrder, sessionOrder, "a fresh page load gets a new randomized order");
      if (map) {
        await freshPage.locator("#map-status").waitFor({state: "visible"});
        await freshPage.locator("#search").fill("Albert Park");
        await freshPage.locator(".map-marker").click();
        await freshPage.locator(".popup-link").click();
        assert(await freshPage.locator("#card-" + data.facilities.find(item => item.name.includes("Albert Park")).id + " h3")
          .evaluate(node => node === document.activeElement));
      }
      await freshPage.close();
      await actual(page);
      if (map) {
        await page.locator("#search").fill("Albert Park");
        await page.locator(".map-marker").click();
        await page.locator(".popup-link").click();
        assert(await page.locator(".facility-card h3").evaluate(node => node === document.activeElement));
      } else {
        assert.match(await page.locator("#map-status").innerText(), /unavailable/);
      }
      await fixtures(page);
      await page.close();
      assert.deepEqual(errors, []);
      console.log("PASS", zone, width);
    }
  } finally {
    await browser.close();
  }
}
run().catch(error => { console.error(error); process.exitCode = 1; });
