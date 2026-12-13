#!/usr/bin/env node
"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const site = path.join(__dirname, "../site");
const html = fs.readFileSync(path.join(site, "index.html"), "utf8");
const script = html.match(/<script>\s*([\s\S]*?)<\/script>/)[1];
const snapshot = JSON.parse(fs.readFileSync(path.join(site, "facilities.json"), "utf8"));
const types = ["public", "private", "unclear", "community"];
const features = ["memory", "palliative"];

async function open(data, { map = true, error = false } = {}) {
  const elements = new Map();
  let focused;
  function element(dataset = {}) {
    const handlers = new Map();
    const attributes = new Map();
    return {
      dataset, value: "", textContent: "", innerHTML: "",
      addEventListener(event, callback) { handlers.set(event, callback); },
      fire(event) { handlers.get(event)({ target: this }); },
      setAttribute(name, value) { attributes.set(name, value); },
      getAttribute(name) { return attributes.get(name); },
      appendChild() {},
      focus() { focused = this; },
    };
  }
  function get(selector) {
    if (!elements.has(selector)) {
      const match = selector.match(/^\[(data-type|data-feature)="([^"]+)"\]$/);
      elements.set(selector, element(match ? { [match[1].slice(5)]: match[2] } : {}));
    }
    return elements.get(selector);
  }
  const typeButtons = types.map(key => get(`[data-type="${key}"]`));
  const featureButtons = features.map(key => get(`[data-feature="${key}"]`));
  const document = {
    documentElement: element(),
    querySelector: get,
    querySelectorAll: selector => ({
      "[data-type]": typeButtons,
      "[data-feature]": featureButtons,
      "[data-type],[data-feature]": [...typeButtons, ...featureButtons],
    })[selector],
    createElement: () => element(),
  };
  const markers = [];
  const leaflet = map ? {
    map: () => ({ addLayer() {}, fitBounds() {} }),
    tileLayer: () => ({ addTo() {} }),
    markerClusterGroup: () => ({
      clearLayers() { markers.length = 0; },
      addLayer(marker) { markers.push(marker); },
    }),
    latLngBounds: points => points,
    divIcon() {},
    marker: (point, { alt }) => ({ point, alt, bindPopup() {} }),
  } : undefined;
  await vm.runInNewContext(script, {
    document, URL, window: { L: leaflet, setTimeout() {} }, L: leaflet,
    fetch: async () => ({ ok: !error, status: 503, json: async () => data }),
  });
  await new Promise(resolve => setImmediate(resolve));
  if (!error) assert.equal(document.documentElement.dataset.ready, "true", get("#result-caption").textContent);

  const input = get("#search");
  const click = selector => get(selector).fire("click");
  return {
    get, markers, input, click,
    focused: () => focused,
    query(value) { input.value = value; input.fire("input"); },
    type: key => click(`[data-type="${key}"]`),
    feature: key => click(`[data-feature="${key}"]`),
    reset: () => click("#clear-filters"),
    clearSearch: () => click("#clear-search"),
    get results() { return [...get("#facility-list").innerHTML.matchAll(/<article [^>]+data-id="([^"]+)"/g)].map(match => match[1]); },
  };
}

const rows = new Map(snapshot.facilities.map(item => [item.id, item]));
function expectResults(page, ids, { map = true, hint } = {}) {
  const expected = [...rows.keys()].filter(id => ids.includes(id));
  assert.equal(expected.length, ids.length, "Expected IDs must exist and be unique");
  assert.deepEqual(page.results, expected);
  const count = ids.length;
  const mapped = expected.map(id => rows.get(id)).filter(item => item.coordinates);
  assert.equal(page.get("#result-count").textContent, `${count} care option${count === 1 ? "" : "s"}`);
  assert.equal(page.get("#list-count").textContent, `${count} shown`);
  assert.equal(page.get("#map-count").textContent, `${mapped.length} of ${count} shown have map pins`);
  assert.deepEqual(page.markers.map(marker => marker.alt), map ? mapped.map(item => `Map pin for ${item.name}`) : []);
  if (!count) {
    assert.equal(page.get("#facility-list").innerHTML,
      `<div class="empty-state"><strong>No matches in this snapshot.</strong>${hint ?? ""}</div>`);
  }
}

async function check() {
  const page = await open(snapshot);
  const all = [...rows.keys()];
  const publicIds = [
    "sha-harmony-meadows", "regina-lutheran-home", "sha-regina-pioneer-village",
    "sha-riverbend", "santa-maria-senior-citizens-home", "sha-elmview", "sha-parkside",
    "sha-sunset", "william-booth-special-care-home",
  ];
  const angus = ["regina-wascana-grace-hospice", "william-booth-special-care-home"];
  assert.equal(all.length, 70);
  assert.equal(snapshot.facilities.filter(item => item.coordinates).length, 62);
  expectResults(page, all);
  const globalCounts = [9, 59, 1, 1, 8, 3];
  function expectChipCounts() {
    assert.deepEqual([...types, ...features].map(key => page.get(`[data-count="${key}"]`).textContent), globalCounts);
  }
  expectChipCounts();

  const cases = [
    ["  \t ", all],
    ["hArMoNy MeAdOwS", ["sha-harmony-meadows"]],
    ["BRIGHTWATER CAPITAL CROSSING SENIOR LIVING", ["sha-harmony-meadows"]],
    ["WINTERGREENE ESTATES RETIREMENT RESIDENCE", ["sk-pch-8399"]],
    ["Trinity Manor at Westerra", ["sk-pch-9118"]],
    ["Helping Hands Personal Care Home", ["sk-pch-9237"]],
    ["QU'APPELLE", ["quappelle-house"]],
    ["1425 college avenue", ["quappelle-house"]],
    ["S4P 1B3", ["quappelle-house"]],
    ["S4P 1B4", []],
    ["50 ANGUS ROAD", angus],
    ["Public care", publicIds],
    ["public special care home", publicIds],
    ["complex behavioural unit", ["sha-regina-pioneer-village"]],
    ["public-special_care/home", publicIds],
    ["DiEtItIaN", ["sha-harmony-meadows", "sha-regina-pioneer-village", "sha-elmview", "sha-parkside", "sha-sunset"]],
    ["MECHANICAL LIFT TRANSFERS", ["sk-pch-9224"]],
    ["mechanical-lift transfers", ["sk-pch-9224"]],
    ["mechanical−lift transfers", ["sk-pch-9224"]],
    ["hospital bed", ["sk-pch-7960"]],
    ["1150 broadway ave", ["sk-pch-7960", "private-broadway-terrace"]],
    ["daily wellness checks", ["sk-pch-9090"]],
    ["dietitian hairstylist", []],
    ["respiratory aids", []],
    ["zzzz-no-such-care-999", []],
  ];
  for (const [query, ids] of cases) {
    page.reset();
    page.query(query);
    try {
      expectResults(page, ids, { hint: "Try a broader search." });
    } catch (error) {
      throw new Error(`Search failed for ${JSON.stringify(query)}`, { cause: error });
    }
  }

  assert.deepEqual(rows.get("sha-harmony-meadows").aliases, ["Brightwater Capital Crossing Senior Living"]);
  assert.deepEqual(rows.get("sk-pch-9224").features, ["mechanical-lift transfers", "catheter care", "oxygen", "wound care", "glucose monitoring"]);
  assert.deepEqual(rows.get("sk-pch-7960").features, ["hospital bed"]);
  assert.deepEqual(rows.get("sha-regina-pioneer-village").features, ["Dementia Unit", "Complex Behavioural Unit", "Mental Health Unit"]);
  assert.match(html, /<h2 id="result-count" aria-live="polite" aria-atomic="true">/);
  assert.equal([...html.matchAll(/aria-live=/g)].length, 1);

  page.query("50 ANGUS ROAD");
  page.type("public");
  expectResults(page, ["william-booth-special-care-home"]);
  page.type("community");
  expectResults(page, angus);
  page.reset();

  page.type("private");
  page.feature("memory");
  page.feature("palliative");
  page.query("mechanical lift");
  expectResults(page, ["sk-pch-9224"]);
  page.clearSearch();
  assert.equal(page.input.value, "");
  assert.equal(page.focused(), page.input);
  expectResults(page, ["sk-pch-9224"]);
  for (const selector of ['[data-type="private"]', '[data-feature="memory"]', '[data-feature="palliative"]']) {
    assert.equal(page.get(selector).getAttribute("aria-pressed"), "true");
  }
  page.reset();
  page.type("public");
  page.feature("memory");
  page.query("mechanical lift");
  expectResults(page, [], { hint: "Try a broader search or clear a filter." });
  page.clearSearch();
  expectResults(page, ["sha-regina-pioneer-village"]);
  page.feature("palliative");
  expectResults(page, [], { hint: "Clear a filter." });
  expectChipCounts();
  page.reset();
  expectResults(page, all);
  assert.equal(page.input.value, "");
  for (const button of [...types.map(key => `[data-type="${key}"]`), ...features.map(key => `[data-feature="${key}"]`)]) {
    assert.equal(page.get(button).getAttribute("aria-pressed"), "false");
  }

  const older = structuredClone(snapshot);
  for (const item of older.facilities) {
    delete item.aliases;
    delete item.features;
  }
  const legacy = await open(older, { map: false });
  const legacyCases = [
    ["hArMoNy MeAdOwS", ["sha-harmony-meadows"]],
    ["Public care", publicIds],
    ["DiEtItIaN", ["sha-harmony-meadows", "sha-regina-pioneer-village", "sha-elmview", "sha-parkside", "sha-sunset"]],
    ["daily wellness checks", ["sk-pch-9090"]],
  ];
  for (const [query, ids] of legacyCases) {
    legacy.query(query);
    expectResults(legacy, ids, { map: false });
  }
  assert.match(legacy.get("#map").innerHTML, /Interactive map could not load/);
  expectResults(await open({ facilities: [] }), []);
  const failed = await open(snapshot, { error: true });
  assert.equal(failed.get("#result-count").textContent, "Directory data could not be loaded");
  assert.match(failed.get("#facility-list").innerHTML, /couldn’t load the research snapshot/);
  console.log("PASS: directory search, exact result IDs, map and list totals, filter state, and fallbacks.");
}

check().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
