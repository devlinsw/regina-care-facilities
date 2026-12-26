const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

const html = fs.readFileSync(require.resolve("../site/index.html"), "utf8");
const script = html.match(/<script>([\s\S]*?)<\/script>/)[1];
const element = () => ({ addEventListener() {}, setAttribute() {}, removeAttribute() {} });
const context = {
  URL,
  matchMedia: () => ({ matches: false, addEventListener() {} }),
  document: { activeElement: null, querySelector: () => element(), querySelectorAll: () => [], getElementById: () => null },
};
vm.runInNewContext(script.replace("load();", "Object.assign(globalThis, { sourceLabel });"), context);
const { sourceLabel } = context;

test("provenance labels identify each supported source type in plain language", () => {
  for (const [source_type, label] of [
    ["sha_social_worker_handout", "SHA social-worker handout"],
    ["sha_facility_page", "SHA facility page"],
    ["government_guidance", "Government guidance"],
    ["government_inspection_listing", "Government inspection listing"],
    ["official_registry", "Government registry"],
    ["government_registry", "Government registry"],
    ["government", "Government source"],
    ["official_facility_or_operator", "Facility or operator source"],
    ["secondary_directory", "Secondary source"],
    ["secondary_local_guide", "Secondary source"],
  ]) assert.equal(sourceLabel({ source_type }), label);
});

test("missing, legacy ambiguous, and unknown source types stay explicitly unknown", () => {
  for (const source_type of [undefined, "unknown", "official_or_unspecified", "unrecognized_type"]) {
    assert.equal(sourceLabel({ source_type }), "Source type unknown");
  }
});
