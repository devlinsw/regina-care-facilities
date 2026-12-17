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
| #2 | The browser verified positive capability labels and unknown capability wording. The handout service presentation is absent. |
| #3 | Existing displayed capability and unknown wording was exercised. The owner-specified handout wording is absent. |
| #4 | Exact published cost strings survived normalization and rendering, including the Williston range and Queen Victoria's multiple amounts and exclusions. The requested approximate-cost labels for single amounts and ranges and the page-level cost caveat are absent. The current UI uses “Price published” and can show card-level confirmation wording. |
| #5 | The tests compare local notes, registry attributes, published addresses and source excerpts verbatim and exercise a synthetic note containing `?`. The handout's original notes and literal question marks remain unavailable. |
| #6 | The tests cover explicit registry joins and the associated evidence. Field-level contact provenance and the owner-specified precedence remain unavailable in the local data model. |
| #7 | Checked through data validation and the browser for Helping Hands and Queen Victoria. Tests also reject malformed or unresolvable dates and citations. |
| #8 | Checked through data validation and the browser for the provincial assessment resource, conditional wording and checked government citation. |

The automated suite covers persisted retrieval dates. These inputs have no separate import timestamp. Browser cases are repeatable using the README walkthrough. The repository has no tracked automated browser harness. Live-site parity and provider freshness remain unverified.
