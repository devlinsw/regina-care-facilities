const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const { facilities, navigation_resources } = require("../site/facilities.json");

// Expose the production renderers in place of starting fetch and the map.
const html = fs.readFileSync(require.resolve("../site/index.html"), "utf8");
const script = html.match(/<script>([\s\S]*?)<\/script>/)[1];
const element = (overrides = {}) => ({
  hash: "",
  addEventListener() {},
  removeAttribute() {},
  setAttribute() {},
  focus() {},
  querySelector: () => null,
  querySelectorAll: () => [],
  ...overrides,
});
const grid = element();
const context = {
  URL,
  matchMedia: () => ({ matches: false, addEventListener() {} }),
  document: {
    activeElement: null,
    querySelector: selector => selector === "#resource-grid" ? grid : element(),
    querySelectorAll: () => [],
    getElementById: () => null,
  },
};
vm.runInNewContext(script.replace("load();", "Object.assign(globalThis, { renderCard, renderResources });"), context);
const { renderCard, renderResources } = context;
const williston = facilities.find(item => item.id === "private-the-williston-harbour-landing");
const collegePark = facilities.find(item => item.id === "sk-pch-8457");
const collapsed = item => renderCard(item).split("<details")[0];
const calls = card => Array.from(card.matchAll(/<a href="(tel:[^"]+)">([^<]+)/g), m => [m[2], m[1]]);
const count = (text, part) => text.split(part).length - 1;

test("Williston has separate local and toll-free actions in published order", () => {
  const card = renderCard(williston);
  assert.deepEqual(calls(card), [
    ["Call 306-209-5414", "tel:3062095414"],
    ["Call 877-361-7833", "tel:8773617833"],
  ]);
  assert.doesNotMatch(card, /30620954148773617833/);
});

test("single numbers keep their spelling and maps follow contacts", () => {
  for (const [phone, dial] of [
    ["306-564-1210", "3065641210"], ["1-306-559-0160", "13065590160"],
    ["+1 (639) 571-2700", "+16395712700"], ["(306) 564-1210", "3065641210"],
  ]) {
    const item = facilities.find(row => row.phone === phone);
    const card = collapsed(item);
    if (Array.isArray(item.contact_methods)) {
      assert.deepEqual(calls(card), item.contact_methods.filter(method => method.type === "phone").map(method => {
        const dial = method.value.replace(/[^+\d]/g, "");
        return [`${method.source_label} — call ${method.value}`, `tel:${dial}`];
      }));
      continue;
    }
    const label = item.category === "public" && item.record_type === "special_care_home"
      ? "Facility enquiries — call" : "Call";
    assert.deepEqual(calls(card), [[`${label} ${phone}`, `tel:${dial}`]]);
  }
  const mapped = facilities.find(item => item.coordinates && item.phone === "(306) 586-0689");
  assert.match(collapsed(mapped), /tel:3065860689.*Open map/s);
});

test("empty, repeated and unrecognized pieces", () => {
  const card = phone => collapsed({ name: "Test", phone });
  for (const empty of [undefined, null, " ", "; ;"]) assert.doesNotMatch(card(empty), /card-actions/);
  const pair = ["Call 3062095414", "tel:3062095414"];
  assert.deepEqual(calls(card(" ; 3062095414;;3062095414 ;")), [pair, pair]);
  for (const bad of ["30620954148773617833", "(3062095414", "306)2095414", "+3062095414", "306--209-5414"]) {
    assert.ok(card(bad).includes(`<span>${bad}</span>`));
    assert.deepEqual(calls(card(bad)), []);
  }
  const mixed = card("3062095414; <b>room42@example.org</b>");
  assert.deepEqual(calls(mixed), [pair]);
  assert.match(mixed, /<span>&lt;b&gt;room42@example.org&lt;\/b&gt;<\/span>/);
});

test("mixed contacts and navigation fax stay separate", () => {
  const mixed = facilities.filter(item => item.phone?.includes("@"));
  assert.equal(mixed.length, 5);
  for (const item of mixed) {
    const [phone, email] = item.phone.split("; ");
    const card = collapsed(item);
    assert.deepEqual(calls(card), [[`Call ${phone}`, `tel:${phone.replace(/[^+\d]/g, "")}`]]);
    assert.ok(card.includes(`<span>${email}</span>`));
  }
  const resource = navigation_resources.find(item => item.phone === "306-766-2918");
  renderResources([resource]);
  assert.deepEqual(calls(grid.innerHTML), [["Call 306-766-2918", "tel:3067662918"]]);
  assert.ok(grid.innerHTML.includes(`<span class="sr-only"> for ${resource.name}</span>`));
  assert.match(grid.innerHTML, /Fax: 306-766-7222/);
});

test("field-level contact methods retain source labels and independent email", () => {
  const helpingHands = facilities.find(item => item.id === "sk-pch-9237");
  const helpingCard = collapsed(helpingHands);
  assert.deepEqual(calls(helpingCard), [
    ["Registry-listed number — call 306-501-3936", "tel:3065013936"],
    ["Operator-listed Regina office — call 306-545-7733", "tel:3065457733"],
  ]);
  assert.doesNotMatch(helpingCard, /different phone numbers|confirm which reaches/);

  const riseAgain = facilities.find(item => item.id === "sk-pch-9233");
  const riseCard = collapsed(riseAgain);
  assert.deepEqual(calls(riseCard), [
    ["Saskatchewan registry — call +1 (639) 571-2700", "tel:+16395712700"],
    ["Rise Again operator site — call 306-559-3290", "tel:3065593290"],
  ]);
  assert.match(riseCard, /mailto:info@riseagainsl\.com/);
  assert.match(riseCard, /Rise Again operator site — email info@riseagainsl\.com/);

  const handoutFixture = { name: "Fixture", contact_methods: [
    { type: "phone", value: "306-333-4444", source_label: "SHA social-worker handout" },
    { type: "phone", value: "306-555-6666", source_label: "SHA social-worker handout" },
    { type: "email", value: "admissions@example.org", source_label: "Facility site" },
  ] };
  const card = collapsed(handoutFixture);
  assert.deepEqual(calls(card), [
    ["SHA social-worker handout — call 306-333-4444", "tel:3063334444"],
    ["SHA social-worker handout — call 306-555-6666", "tel:3065556666"],
  ]);
  assert.match(card, /mailto:admissions@example\.org/);
  const emailOnly = collapsed({ name: "Legacy fallback", phone: "306-777-8888",
    field_notes: [{ field: "phone", text: "Facility phone attribution remains in Sources.", source_urls: [] }],
    contact_methods: [{ type: "email", value: "admissions@example.org", source_label: "Facility site" }] });
  assert.deepEqual(calls(emailOnly), [["Call 306-777-8888", "tel:3067778888"]]);
  assert.match(emailOnly, /Facility site — email admissions@example\.org/);
});

test("undated vacancies stay unknown and separate report, retrieval and import dates", () => {
  const helpingHands = facilities.find(item => item.id === "sk-pch-9237");
  const card = renderCard(helpingHands);
  assert.match(card, /<strong>Current availability unknown<\/strong>/);
  assert.match(card, /Reported vacancy for an individual or a couple\. The report was not independently confirmed\. The source gave no report date\. Ask whether a suitable room is available today\./);
  assert.doesNotMatch(card, /Reported (?:November|December|January|February)/);
  assert.match(card, /Source retrieved November 25, 2026/);
  assert.match(card, /Registry-listed number — call 306-501-3936/);
  assert.match(card, /Operator-listed Regina office — call 306-545-7733/);
  assert.match(card, /At our Regina Helping Hands Care Home.*306-545-7733/s);

  const dated = { ...helpingHands, availability_reports: [{
    kind: "vacancy", text: "Reported vacancy for one person.", reported_on: "2026-11-20",
    source_refs: ["private:private-helping-hands-personal-care-home:operator-vacancy"],
  }] };
  const datedCard = renderCard(dated);
  assert.match(datedCard, /Reported November 20, 2026/);
  assert.doesNotMatch(datedCard, /Current availability unknown/);

  const waitlist = facilities.find(item => item.id === "private-queen-victoria-estates");
  assert.match(renderCard(waitlist), /Waitlist listed for select apartments/);
  assert.doesNotMatch(renderCard(waitlist), /Current availability unknown|vacancy/i);
});

test("College Park II attributes its first memory-care mention and scopes capacity", () => {
  const card = collapsed(collegePark);
  const firstMemory = card.toLowerCase().indexOf("memory care");
  assert.ok(firstMemory >= 0);
  assert.match(card.slice(0, firstMemory), /<strong>Care options:<\/strong> All Seniors Care advertises assisted living,/i);
  assert.match(card, /Service note:<\/strong> Not specified: The operator page does not say which Alzheimer’s or dementia-related needs it can support\. Ask whether a suitable room is available\./);
  assert.match(card, /Published capacity: 58<br>The registry lists 58 residents as this home’s overall capacity; it does not identify memory-care capacity\./);
  assert.doesNotMatch(card, /May offer memory support/);
  assert.match(renderCard(collegePark), /Our secure neighbourhood provides a structured environment/);
});

test("College Park II missing evidence does not become an affirmative memory-service claim", () => {
  const item = { ...collegePark, care_types: [], memory_support_evidence: null, has_memory_support_evidence: false,
    field_notes: collegePark.field_notes.filter(note => note.field === "capacity") };
  const card = collapsed(item);
  assert.doesNotMatch(card, /memory care|May offer memory support|Not specified:/i);
});

test("explicit exclusions stay notes and qualified notes do not regain an offer prefix", () => {
  const excluded = { ...collegePark, care_types: [], memory_support_evidence: "The operator does not offer memory care.",
    has_memory_support_evidence: true, field_notes: [] };
  const excludedCard = collapsed(excluded);
  assert.match(excludedCard, /Service note:<\/strong> The operator does not offer memory care\./);
  assert.doesNotMatch(excludedCard, /May offer memory support/);

  const qualified = { ...collegePark, memory_support_evidence: "Memory care is listed; eligibility is unspecified.",
    has_memory_support_evidence: true, field_notes: collegePark.field_notes.map(note => note.field === "memory"
      ? { ...note, text: "Memory care is listed; the operator does not specify Alzheimer’s/dementia eligibility." }
      : note) };
  assert.match(collapsed(qualified), /May offer memory support\.<\/strong> Memory care is listed; the operator does not specify/);
});

const warning = "Operator pages disagree on all-inclusive rates.";
test("Williston separates rent from conflicting rates and keeps evidence intact", () => {
  const lifestyle = '<a href="https://thewilliston.ca/retirement-lifestyle">Retirement Lifestyle</a>';
  const listing = '<a href="https://www.thewilliston.ca/your-next-home/harbour-landing-regina/">Harbour Landing listing</a>';
  const expected = [
    `<strong>Approx. cost:</strong> Independent apartments from $2,125/month · ${lifestyle}`,
    `<strong>${warning}</strong>`,
    `<strong>Approx. cost:</strong> All-inclusive senior living from $2,950/month · ${lifestyle}`,
    `<strong>Approx. cost range:</strong> All-inclusive senior living $2,850–$6,950/month · ${listing}. The operator pages conflict.`,
  ].join("<br>");
  const summary = collapsed(williston);
  assert.ok(summary.includes(expected));
  assert.equal(count(summary, "Approx. cost"), 3);
  assert.ok(!summary.includes(williston.price_as_published));
  assert.equal(collapsed({ ...williston, sources: [...williston.sources].reverse(), cost_display: [] }), summary);
  const disclosure = renderCard(williston).split("<details")[1];
  assert.equal(disclosure, renderCard({ ...williston, id: "ordinary" }).split("<details")[1]);
  for (const source of williston.sources) assert.ok(disclosure.includes(source.evidence_excerpt));
});

test("ambiguous or inconsistent evidence preserves ordinary costs", () => {
  const ordinary = williston.cost_display.map(entry => entry.text);
  for (const change of [
    item => item.sources.shift(),
    item => item.sources.push(item.sources[1]),
    item => item.sources[2].url = "javascript:alert(1)",
    item => item.sources[0].evidence_excerpt = item.sources[0].evidence_excerpt.replace("2125", "2200"),
    item => item.price_as_published = item.price_as_published.replace("2,950", "3,950"),
    item => item.sources[1].supports += " extra",
  ]) {
    const item = structuredClone(williston);
    change(item);
    const summary = collapsed(item);
    for (const text of ordinary) assert.ok(summary.includes(text));
    assert.doesNotMatch(summary, /thewilliston\.ca|Operator pages disagree/);
  }
});

test("other facilities retain waitlist exclusions and simple costs", () => {
  const queen = facilities.find(item => item.name === "Queen Victoria Estates");
  const card = collapsed(queen);
  assert.equal(count(card, queen.price_as_published), 1);
  assert.equal(count(card, warning), 0);
  assert.match(collapsed(facilities.find(item => item.name === "Harvest Haven")),
    /<strong>Approx. cost:<\/strong> \$4,799\/month/);
});

test("Pioneer Village keeps its 93 beds scoped across three units", () => {
  const pioneer = facilities.find(item => item.id === "sha-regina-pioneer-village");
  const summary = collapsed(pioneer);
  assert.match(summary, /May offer memory support\..*Dementia Unit/);
  assert.match(summary, /Published beds \/ capacity: specialized total: 93.*This specialized total spans the Dementia, Complex Behavioural and Mental Health units; the source gives no unit-by-unit counts or current openings\. Ask SHA about assessment for the appropriate unit\./);
  assert.equal(count(summary, "specialized total: 93"), 1);
  assert.doesNotMatch(summary, /93 (?:Dementia|Complex Behavioural|Mental Health) beds|0 beds|No openings/);
  assert.match(summary, /current openings/);
  assert.doesNotMatch(summary, /Sources \(/);

  const booth = facilities.find(item => item.id === "william-booth-special-care-home");
  assert.deepEqual(JSON.parse(JSON.stringify(booth.capacity_as_published)), {
    long_term_care: 51, convalescent_care: 18, palliative_care: 10,
  });
  assert.match(collapsed(booth), /Published beds \/ capacity: long term care: 51 · convalescent care: 18 · palliative care: 10/);
});
