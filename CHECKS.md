# Local directory check record

Run started at 2026-12-13T05:44:37Z on `7f417a1a9c0bafba63d34290a843a1de8480c29c` on branch `sleepytoken/2026-12-13/add-local-directory-regression-checks`. The implementation was uncommitted. The following paths were reported by `git status --short` at the start of the final run.

```text
 M README.md
 M scripts/validate_site_data.py
?? .gitignore
?? requirements-browser.txt
?? scripts/check_directory.py
?? tests/
```

`git diff --check` and `git diff --exit-code HEAD -- site data` exited 0. Browser provisioning was local to the worktree. The smoke suite served the static draft over loopback, fulfilled the map library requests from local files, and blocked other external requests.

## Final pristine run

`python3 scripts/validate_site_data.py` exited 0.

```text
PASS: v1 schema and inputs; 70 unique listings; 62 mapped; 153 source excerpts; 10 registry merges; 3 resources.
PASS: retrieval and geocode dates, qualified claims, prices, and dated availability evidence.
```

`python3 scripts/check_directory.py` exited 0.

```text
Python 3.13.7
PASS: v1 schema and inputs; 70 unique listings; 62 mapped; 153 source excerpts; 10 registry merges; 3 resources.
PASS: retrieval and geocode dates, qualified claims, prices, and dated availability evidence.
Built 70 unique directory records; 62 currently have geocoded points.
PASS: v1 schema and inputs; 70 unique listings; 62 mapped; 153 source excerpts; 10 registry merges; 3 resources.
PASS: retrieval and geocode dates, qualified claims, prices, and dated availability evidence.
PASS: isolated rebuild matches site/facilities.json.
Playwright 1.51.0; Chromium 134.0.6998.35; Leaflet 1.9.4; markercluster 1.5.3.
PASS: Chromium cards, search, filter combinations, reset, map counts and marker popup.
PASS: Chromium dates, scoped sources, qualifiers, prices and navigation resources.
PASS: Chromium map-unavailable fallback retains searchable listings.
```

## Negative probes

Each probe ran against a disposable copy with one fault present. Data probes used the standalone validator with `--snapshot-dir` and `--generated-data`. The reset probe ran the Chromium smoke module against a copied site after removing the assignment that clears the search input.

```text
removed source date (exit 1) — FAIL: sk-pch-9237.sources[0].retrieved_on: expected YYYY-MM-DD
impossible date (exit 1) — FAIL: sk-pch-9237.sources[0].retrieved_on: invalid calendar date 2026-02-30
changed qualifier (exit 1) — FAIL: sk-pch-9237.memory_support_evidence: qualified wording changed
removed vacancy source (exit 1) — FAIL: sk-pch-9237.sources: provenance differs from raw source tuples
broken merged identity (exit 1) — FAIL: facility membership differs: missing ['sk-pch-9237'], unexpected ['private-duplicate-helping-hands']
wrong map count (exit 1) — FAIL: directory.mapped_count: expected integer 62
deleted admission resource (exit 1) — FAIL: navigation_resources: expected all three resources, including provincial admission
dangling registry cross-reference (exit 1) — FAIL: private-helping-hands-personal-care-home.registry_cross_reference: invalid or repeated target 'sk-pch-missing'
broken filter reset (exit 1)
FAIL: Clear filters must reset search input
Expected value: '<None>'
Actual value: no-such-regina-record [trailing space]
Call log:
  - LocatorAssertions.to_have_value with timeout 5000ms
  -   - waiting for get_by_role("searchbox")
  -     9 × locator resolved to <input id="search" type="search" autocomplete="off" aria-label="Search care options" placeholder="Search name, address, or care type"/>
  -       - unexpected value "no-such-regina-record"
```

## Owner acceptance inventory

The case definitions and activation criteria are in [GRILL.md, question 15](GRILL.md#round-4--make-each-test-repeatable-612).

| Case | Local result | Pending activation |
| --- | --- | --- |
| #1 SHA source | Validated local provenance and evidence dates. Chromium confirmed that unknown Queen Victoria services have no positive evidence badge. | The source snapshots lack the SHA handout and its document date, exact item values, question marks, exceptions, and blanks. |
| #2 Service labels | Chromium showed the current named memory badge and funding-to-confirm category. | The new service taxonomy and its desktop/mobile styling, contrast, and text cues are absent. |
| #3 Service wording | Helping Hands retained the exact dementia qualifier and rendered its supporting source details. | Item-level service rendering and the May offer wording are absent. |
| #4 Costs | Queen Victoria retained starting prices, monthly billing, exclusions, and the current price caution in Chromium. | The two Approx. cost labels and shared caveat require the new cost renderer. |
| #5 Verbatim notes | Compared registry and supplemental notes with the raw snapshots and checked representative visible notes in Chromium. | Verbatim SHA handout notes require the handout entries. |
| #6 Contact precedence | Pending. | Handout phone precedence, site fallback, independent email evidence, and per-field contact provenance require the missing handout and contact fields. |
| #7 Availability | Helping Hands vacancy and Queen Victoria waitlist retained the dated operator excerpts. Chromium displayed the scoped source links, dates, excerpts, and qualification or price copy. | Structured status rendering with visibly associated source, date, and operator or waitlist scope is absent. |
| #8 Admission | The provincial admission resource rendered with its government link and the waitlist caveat. | The design recorded that the public artifact omitted this resource. This run exercised the local draft. |
| Import date | Canonical snapshot, source, and geocode dates passed. The maximum raw snapshot date matched the generated date and both visible date labels. | The inputs lack dedicated import metadata. |
