const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const { facilities } = require("../site/facilities.json");

const html = fs.readFileSync(require.resolve("../site/index.html"), "utf8");
const script = html.match(/<script>([\s\S]*?)<\/script>/)[1];
const element = () => ({ addEventListener() {}, setAttribute() {}, removeAttribute() {} });
const context = {
  URL,
  matchMedia: () => ({ matches: false, addEventListener() {} }),
  document: {
    activeElement: null,
    querySelector: () => element(),
    querySelectorAll: () => [],
    getElementById: () => null,
  },
};
vm.runInNewContext(script.replace("load();", "Object.assign(globalThis, { renderCard });"), context);
const { renderCard } = context;
const card = name => renderCard(facilities.find(item => item.name === name));

test("service cues name categories and preserve the original May offer wording", () => {
  const archangels = card("Archangels Personal Care Home");
  assert.match(archangels, /service-label--memory"><span class="service-label__category">Memory<\/span><span><strong>May offer memory support\.<\/strong>/);
  assert.match(archangels, /service-label--palliative"><span class="service-label__category">Palliative<\/span><span><strong>May offer palliative \/ end-of-life care\.<\/strong>/);
  assert.match(archangels, /May offer memory support\.<\/strong> Secondary directory lists heavy care including dementia care\./);
  assert.match(archangels, /May offer palliative \/ end-of-life care\.<\/strong> Secondary directory says it offers end-of-life care with palliative support\./);
});

test("mobility and general service mentions retain their exact evidence text", () => {
  const riseAgain = card("Rise Again 3");
  assert.match(riseAgain, /service-label--mobility"><span class="service-label__category">Mobility \/ physical<\/span>/);
  assert.match(riseAgain, /Personal hygiene, grooming, dressing and mobility assistance; medication reminders and administration\./);
  const helpingHands = card("Helping Hands Personal Care Home Limited");
  assert.match(helpingHands, /service-label--other"><span class="service-label__category">Other service<\/span>/);
  assert.match(helpingHands, /<strong>May offer<\/strong> meals, special diets, activities, house calls and transportation\./);
});

test("administrative and uncertain notes do not receive a service-category badge", () => {
  const item = { ...facilities.find(row => row.name === "College Park II Retirement Residence"),
    service_display: undefined, services: ["Ask whether this service is currently available."] };
  const rendered = renderCard(item);
  assert.match(rendered, /<strong>Service note:<\/strong> Ask whether this service is currently available\./);
  assert.doesNotMatch(rendered, /service-label--other/);
});

test("service filter colors match their labeled card categories and stay distinct", () => {
  assert.match(html, /\.filter-chip\[data-feature="memory"\]\[aria-pressed="true"\] \{ background: #e8eefb; color: #405c9a; \}/);
  assert.match(html, /\.filter-chip\[data-feature="palliative"\]\[aria-pressed="true"\] \{ background: #fff0eb; color: #8b3f30; \}/);
  assert.match(html, /\.service-label--memory \{ color: #405c9a; background: #e8eefb;/);
  assert.match(html, /\.service-label--palliative \{ color: #8b3f30; background: #fff0eb;/);
  assert.match(html, /\.service-label--mobility \{ color: #175c4a; background: #e8f5ee;/);
});
