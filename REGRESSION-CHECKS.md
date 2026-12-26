# Browser verification after PRs #64 and #65 merged · December 26, 2026

Tested the combined tree of current `main` (`6ba65e3a44480f1f49aa46c42c1874bfda940b64`) and PR #66 test changes (`b64ba864958312845ada39ae6b64fcdfc47900ae`) in a disposable checkout. SHA-256 verified all three pinned offline Leaflet assets. The standard Playwright browser download returned HTTP 403; a temporary, separate Chromium 152.0.7977.0 executable from `@sparticuz/chromium@152.0.0` was used with Python Playwright 1.62.0 and Node Playwright 1.62.1. The repository's pinned Playwright 1.58.0/Chromium 145 setup was not exercised on this run. No production page, data or deployed site was changed.

| Command | Actual result |
| --- | --- |
| `CHROMIUM_PATH=/tmp/chromium python3 -B scripts/check_directory.py` | Exit 0; `RELEASE CHECKS: PASS`. Data: 70 listings / 62 mapped / 153 source excerpts; duplicate report current; 22 Python unit tests, 7 Node rendering tests, 12 browser accessibility tests passed; narrow 375px map-fallback smoke passed. |
| `CHROMIUM_PATH=/tmp/chromium python3 -B -m unittest discover -s browser_tests -v` | 12/12 passed independently, repeat pass in full runner. |
| `CHROMIUM_PATH=/tmp/chromium node tests/browser.cjs` with loopback server, local Leaflet 1.9.4 and the default two cases | PASS America/Regina 1440 (map enabled); PASS Pacific/Kiritimati 375 (map blocked). |
| `git diff --check` | Exit 0. |

The initial browser run on the same page exposed four failing subcases (two stale copy assertions at desktop and phone widths). The current page's source disclosure uses “Sources (N) for [facility]” and empty results say “Clear filters or try a broader search.” Both were already present before PRs #64 and #65; assertions were aligned without removing keyboard, source, status or content checks. Added a browser regression verifying the visible disabled feedback invite, no mailto or focusable placeholder, normal mobile footer flow and no horizontal overflow at 1280, 390 and 320 CSS px. Python browser suite now honors the same optional `CHROMIUM_PATH` as the Node suite.

Map/list synchronization, search/filter/reset, keyboard navigation, source details, touch emulation, delayed/failure recovery and responsive reflow passed on the local copy. Real device, screen reader audio, live external map tiles and deployed-site parity remain unverified. The still-open owner decisions in P0 #1 and #6 and deployed parity for #8 are not resolved by this test run. This record supersedes the blocked browser status directly below.

---

# Initial release-check runner (historical blocked run) · December 26, 2026

This is the current run record on top of `main` revision `b1943783ba0934c46dde1d934c90a83bc4d37cca`. The older sections below are dated historical runs; in particular, older statements that no tracked browser harness existed or that customer-facing checks were absent do not describe the current `main`.

## Commands and outcomes

| Command | Outcome |
| --- | --- |
| `python3 -B scripts/check_directory.py --data-only` | Pass. Validator: 70 unique listings, 62 mapped, 153 source excerpts; duplicate report current; 19 Python tests and 7 card-render tests passed. |
| `python3 -B scripts/check_directory.py` | Data checks above passed. Browser checks were blocked: the three ignored Leaflet test assets in `browser_tests/SHA256SUMS` were absent, so the Python accessibility suite ran 0 tests and raised `FileNotFoundError`; Playwright's Chromium executable was absent, so the Chromium interaction smoke test could not launch. The command correctly exits nonzero. |
| `git diff --check` | Pass. |

The runner starts and stops its own ephemeral loopback server for the JavaScript smoke test. The default browser test covers the map-enabled desktop case and narrow-screen map fallback; the runner selects the fallback-only case so it does not require the separately installed Node Leaflet package. Map/list count synchronization is covered by the Python accessibility suite and was not verified in this run. README documents the local setup for the pinned Leaflet assets and Playwright browser.

## Owner decisions and acceptance limits

Existing local checks exercise data/source references, required fields and dates, qualifier and note preservation, approximate-cost formatting, availability citations, duplicate dispositions, resource counts, card source details, search, filters, clear/reset and navigation. Browser execution is still required to verify those rendered journeys and map/list synchronization as a release run.

P0 #1 and #6 remain open and are not guessed by these checks: the handout-specific authority/exception values and field-level contact precedence need owner-approved source facts or behavior. P0 #2's restrained service-category labels are tested against existing source-backed card data; the original handout and its rows were not available for this run. P0 #3, #4, #5 and #7 have existing local regressions for their customer copy and preservation rules. P0 #8's repository resource and conditional waitlist citation are checked locally; deployed-site parity remains unverified.

---

# Family FAQ and navigation · December 17, 2026

Ran the README loopback server and `python3 -B tests/check_family_navigation.py` with Playwright 1.58.0 and headless Chromium 145.0.7632.6. Both 1280 × 800 and 320 × 700 passed with external requests blocked. Applying scroll margin before focus fixed a slight heading clip on mobile direct entry.

- Keyboard routes from the hero, filters, FAQ and resources reached unique, fully visible headings. Next Tab, Back, zero matches, retained query and pressed filters, Clear filters and horizontal fit passed. Direct admission entry and reload worked with JSON held back. Navigating to the FAQ before releasing JSON preserved that destination.
- All three resource cards matched local purposes, actions, source links and retrieval dates by ID. The admission card separately cites the conditional wait list. Only the home team had a phone and fax. Missing admission left the other two cards usable. Empty resources and failed fetches showed unavailable messages. In all three cases shortcuts stayed hidden and provincial guidance remained available.
- Checked Public and Private together and both support filters. Helping Hands qualified its vacancy as unconfirmed. Queen Victoria Estates limited the waitlist to select apartments and excluded care and medication management from quoted rates. Neither displayed a publisher date. The Williston showed conflicting prices and no pin. The FAQ explains those uncertainties and makes no placement or vacancy promises. Both snapshot labels agree with the latest dataset retrieval date.
- The README build, validator and eight unit tests passed, including isolated byte parity. Compared generated JSON with the pre-change file. All 70 facilities (62 mapped, 153 source excerpts) and all fields outside the six resource prose values matched.

Issue #8 reported two live resources including Regina Intermediate Care Services. The local three are special care home admission, the Regina Palliative Home Care Team and Pasqua Hospital Palliative Care Unit. Live parity and the reason for the difference remain unknown. An authorized release review should compare served JSON, visible cards and the direct admission journey. No live site, online map, external destination, screen reader or other browser was tested in this run.

# CareMap local regression run

Run on December 14, 2026 with Python 3.13.7 and headless Chromium 153.0.8010.12. The worktree was based on `4e7ce24c0b49f07f988fe795448db0190a48d250` with local regression changes in the scripts, tests and documentation. The research inputs, geocode cache, generated snapshot and page were the checked-in versions. The deployed source revision is unknown.

## Commands and outcomes

| Command | Outcome |
| --- | --- |
| `python3 -B scripts/validate_site_data.py` | Exit 0. `PASS: 70 unique listings; 62 mapped; 153 source excerpts; input and output checks passed.` |
| `python3 -B -m unittest discover -s tests -v` | Exit 0. Seven tests passed, including targeted mutations, accepted qualifiers and omissions, field-by-field preservation, explicit merge dispositions, and byte parity. The parity test copies all local inputs into a disposable worktree directory, runs `python3 -B scripts/build_site_data.py` and `python3 -B scripts/validate_site_data.py` there, then compares bytes and removes the directory. |
| `python3 -B -m http.server 18765 --bind 127.0.0.1 --directory site` | Served the production page and JSON on loopback. Ran the README walkthrough using a temporary assertion script with the machine's existing Playwright driver and cached Chromium. Port 18765 was used after a port 8765 bind collision. The server and scratch script were removed after the run. |
| `git status --short` and `git diff --check` | Reviewed the intended local changes. No diff whitespace errors. |

## Browser results

| Case | Outcome |
| --- | --- |
| Startup | Pass. All 70 card IDs in snapshot order, settled count, the Nov 25, 2026 snapshot label, and all three navigation resource names. |
| Search | Pass. Padded mixed-case Queen Victoria (`private-queen-victoria-estates`), 4518 Montague (`sk-pch-8401`), and an unmatched query. Compared the rendered IDs and settled count. |
| Filters and reset | Pass. Private alone and Private OR Public, each of Memory and Palliative independently, both evidence filters together, and Archangels (`sk-pch-9224`) with search, category and capability filters active. Clear restored the full listing, count, blank input and unpressed controls. |
| Facility availability | Pass. Helping Hands (`sk-pch-9237`) showed the unconfirmed operator vacancy. Queen Victoria showed the select-apartment waitlist, unknown wait and join status, and exact prices with exclusions. Opened both source disclosures and checked linked citations and excerpts, checked dates and absence of a publisher date. The cards showed the availability caveat. |
| Other consequential displays | Pass. Harvest Haven (`sk-pch-7960`) showed its published monthly rate and confirmation wording. The Williston (`private-the-williston-harbour-landing`) showed the conflicting price text and note. Queen Victoria showed unknown capability wording. Archangels showed positive memory and palliative labels. The provincial assessment resource showed the conditional waitlist wording and dedicated government citation with its checked date. |
| Map available | Pass. Leaflet loaded. The map status matched the snapshot-derived pin counts for all results (62 of 70), Private (51 of 59) and the unpinned Williston (0 of 1). Tile rendering and marker geometry were outside this walkthrough. |
| Map assets blocked | Pass. In a fresh context with `unpkg.com` blocked, the interactive map was hidden and the status directed users to the listings. The initial list, Queen Victoria search and Public filter remained usable. |

## Owner decisions and coverage gaps

| Issue | Local disposition |
| --- | --- |
| #1 | The SHA handout is absent. Its rows and field values remain unverified. |
| #2 | Memory, palliative, mobility / physical, and other service mentions keep their existing wording and qualifiers with matching restrained color and visible category text. Memory and palliative filter colors match their card categories; administrative notes stay unbadged. The original handout rows were unavailable and were not tested. |
| #3 | Existing displayed capability and unknown wording was exercised. The owner-specified handout wording is absent. |
| #4 | Exact published cost strings survived normalization and rendering, including the Williston range and Queen Victoria's multiple amounts and exclusions. The requested approximate-cost labels for single amounts and ranges and the page-level cost caveat are absent. The current UI uses “Price published” and can show card-level confirmation wording. |
| #5 | The tests compare local notes, registry attributes, published addresses and source excerpts verbatim and exercise a synthetic note containing `?`. The handout's original notes and literal question marks remain unavailable. |
| #6 | The tests cover explicit registry joins and the associated evidence. Field-level contact provenance and the owner-specified precedence remain unavailable in the local data model. |
| #7 | Checked through data validation and the browser for Helping Hands and Queen Victoria. Tests also reject malformed or unresolvable dates and citations. |
| #8 | Checked through data validation and the browser for the provincial assessment resource, conditional wording and checked government citation. |
| #18 | Classified the 29 previously ambiguous card source refs from their captured URLs and excerpts: 10 SHA facility pages, 7 Government of Saskatchewan guidance sources, 2 government inspection listings, and 10 facility/operator sources. Unknown and legacy ambiguous types render as “Source type unknown”; the validator rejects `official_or_unspecified`. The separate SHA social-worker handout is absent, so P0 #1 remains open. |

The automated suite covers persisted retrieval dates. These inputs have no separate import timestamp. Browser cases are repeatable using the README walkthrough. The repository has no tracked automated browser harness. Live-site parity and provider freshness remain unverified.

### Issue #18 source-provenance audit

This audit classifies the November 25, 2026 captured source records. The SHA facility pages document individual homes; they are not the SHA-provided social-worker placement handout described in P0 #1. The handout itself and its per-row `?` / exception qualifiers are not present in this repository snapshot. No handout rows or authority claims were inferred from facility webpages. A separate provincial wait-list guidance reference is also explicitly classified as government guidance.

## Duplicate review · December 18, 2026

[Generated comparisons](DUPLICATES.md) cover 3,160 raw pairs (19 candidates) and 2,415 displayed pairs (7 candidates). No unresolved exact pair in either layer. These decisions apply to both layers wherever the pair survives. The ten declared joins below are keyed by registry ID, each with one private profile as shown in the report.

| Pair or pairs | Decision and evidence |
| --- | --- |
| sk-pch-7960 Harvest Haven, sk-pch-8221 Victoria Park, sk-pch-8457 College Park II, sk-pch-9090 Harbour Landing Village, sk-pch-9224 Archangels, sk-pch-9233 Rise Again 3 | Retain each declared join. Each profile matches its own registry name and full street without conflict. |
| sk-pch-8399 Wintergreene Development Corporation / Wintergreene Estates Retirement Residence | Retain explicit join and alias. Different names, same 4950 Pasqua Street. |
| sk-pch-9093 Green Falls Landing / private-green-falls-landing | Retain explicit join at 3850 Green Falls Drive. Registry specifies floors and S4V 3M1. Operator address cites S4V 3N5. Postal and floor scope unresolved. |
| sk-pch-9118 Trinity Manor / private-trinity-manor-at-westerra and sk-pch-9237 Helping Hands / private-helping-hands-personal-care-home | Retain each explicit join. Same respective street and names after legal suffix removal. Preserve Helping Hands’ contact conflict. |
| regina-wascana-grace-hospice / william-booth-special-care-home | Separate program and parent at 50 Angus Road. Shared building is expected. |
| private-broadway-terrace / sk-pch-7960 and private-broadway-terrace / private-harvest-haven | Unresolved. Both raw comparisons and the surviving Broadway Terrace / Harvest Haven cards share 1150 Broadway Avenue. No explicit cross-link between the two names. Keep separate. |
| private-college-park-retirement-residence-college-park-i / sk-pch-8457 and / private-college-park-ii-retirement-residence | Keep separate pending review. Shared prefix, distinct I and II and different streets. |
| sk-pch-9131 / sk-pch-9220 | Keep separate. J and C prefix at 3217 Green Water Drive and 2315 E Arens Road. |
| sha-elmview / sha-parkside, sha-elmview / sha-sunset, sha-parkside / sha-sunset | Keep each separate. The common tokens name the health authority. Each facility has a distinct name and building. |

Similarity is a review heuristic. Unlisted aliases or unusual address formats can escape it. No evidence was deleted and no new relationship was inferred.

## PR #54 integration · December 18, 2026

At PR head `8f78285`, the builder began emitting every non-null `service_display`, `cost_display` and `inspection_on` value. The checked-in snapshot was built with selective projection (`service_display` only for multiple entries, `cost_display` only for a single entry, and `inspection_on` when present), so the strict parity check correctly stopped at `facilities sk-pch-9224.cost_display differs from rebuilt inputs`; dependent unit tests then reported three failures and one error from that same first mismatch. This was a builder regression, not stale source data. Integrating current `main` (including merged PRs #53 and #55) restored the existing projection rules; the validator was not weakened and no data edit was needed to fix this parity issue.

The merged FAQ added a filter-top link and additional focusable content, so two keyboard-test assumptions were updated to traverse those links rather than skipping them. Final integration checks: validator PASS (70 listings, 62 mapped, 153 excerpts); duplicate-report check PASS; 12/12 standard-library tests PASS; browser accessibility suite 11/11 PASS twice (Python 3.14.9, Playwright 1.58.0, Chromium 145.0.7632.6); family-navigation test PASS at 1280 × 800 and 320 × 700. Screen-reader, physical-device, actual zoom/text scaling and live-tile checks remain unverified.
