# CareMap Regina research repository

[CareMap Regina](https://caremap-regina.pages.dev/) is a public information directory for families exploring care options in Regina, Saskatchewan. This repository contains the research records, source snapshots, and static site files related to the directory.

The research is incomplete and reflects what was documented in the sources reviewed on the dates shown below. CareMap does not rank facilities, assess individual care needs, recommend placements, or provide live availability information. Confirm current details with the facility or Saskatchewan Health Authority before making decisions.

## Current snapshot

All files below are dated **November 25, 2026**. Counts are dataset rows, not unique facilities across files; the same residence can appear in a provincial registry snapshot and a supplemental profile.

| File | Snapshot | What it contains |
|---|---:|---|
| [`data/licensed-personal-care-homes.json`](data/licensed-personal-care-homes.json) | 51 listings | Regina results from the Saskatchewan Personal Care Homes Registry, preserving facility number, published address/phone, authorized capacity, published licence attributes, source URL, retrieval date, and exact registry row.[73][74][75] |
| [`data/public-special-care-homes.json`](data/public-special-care-homes.json) | 10 entries | SHA/public special-care-home and related mixed-care residence profiles, plus a separately identified Regina Grace Hospice program. Includes facility-level evidence, pathway notes, and unresolved conflicts. |
| [`data/private-senior-residences.json`](data/private-senior-residences.json) | 18 profiles | An initial, explicitly partial scan of privately operated senior residences and care options. Ten profiles cross-reference a licensed personal care home in the registry dataset. |
| [`data/care-navigation-resources.json`](data/care-navigation-resources.json) | 3 resources | Regina palliative home-care contact, Pasqua Hospital palliative-care unit, and the provincial special-care-home assessment/admission pathway. |
| [`site/index.html`](site/index.html) | 1-page directory source | Responsive, source-linked directory page with a Regina map, care-setting and evidence filters, search, and care-pathway guidance. |
| [`site/facilities.json`](site/facilities.json) | 70 unique listings | Generated website dataset; 62 have a geocoded map point, with precision and notes preserved. Eight are intentionally unpinned because a usable facility match was not established or the published address was not a residence location. |
| [`data/osm-geocodes.json`](data/osm-geocodes.json) | Geocoding cache | OpenStreetMap/Nominatim match details, query, date, and precision used by the website-data builder. It is a research cache, not independent address verification. |

The generated directory dataset contains 70 unique listings. Counts in the research files are not additive: some private-residence profiles cross-reference licensed personal care homes, and related programs or services can be recorded separately from a facility listing. The data files retain those source-specific records rather than flattening their meanings.

The provincial categories are not interchangeable. Personal care homes are privately owned and operated businesses licensed and monitored by the Ministry; special care homes (nursing homes) are run by SHA or by a contracted provider and use an assessment/admission pathway.[64][65] Keep these distinctions visible in any future filters and explain that a residence's advertised service label does not necessarily establish the provincial placement or funding route.

## Data cautions

- The personal-care-home registry warns that its information is not a guarantee of a home's conditions at all times and recommends contacting the licensee directly.[42] This research pass did not contact facilities.
- Source labels identify the captured source type. SHA facility webpages are not the separate SHA social-worker placement handout; that handout and its row qualifiers are not present in this repository snapshot.
- These are dated research snapshots, not vacancy or availability feeds. Confirm current contact details, prices, care scope, admission criteria, and availability with the relevant facility or SHA before making decisions.
- `null` and values such as `not_verified_in_this_source_review` mean the reviewed sources did not establish that feature; they do **not** mean the facility lacks memory/dementia, palliative/end-of-life, or other care.
- A source quote proves what that source said when retrieved, not that the information is complete or still current. Conflicting and legacy information is preserved rather than silently reconciled. Notable issues include the William Booth long-term-care bed-count difference, the Parkside street-number conflict, Qu'Appelle House's address/current-arrangement uncertainty, and Regina Lutheran Home's unresolved operating transition.
- Published prices can be selective, stale, unit-specific, or exclude care and additional fees. An advertised vacancy is not independently confirmed.
- The 18 private-residence profiles are a partial scan, not an exhaustive inventory. Do not add counts across JSON files as though they were unique locations; use `registry_cross_reference` to join overlapping personal-care-home profiles.
- Wascana Rehabilitation Centre appears in the Ministry inspection inventory, but this pass did not verify it as a general adult long-term-care placement, so it is not counted as a confirmed long-term-care option.

## Research standards

- Prefer SHA, Government of Saskatchewan, and first-party facility/operator sources. Label secondary directories and local guides; preserve source conflicts.
- Each facility/resource record keeps direct source URLs, retrieval dates, and supporting source text. Claims should not outgrow the evidence, and unknowns should stay unknown.
- Keep public special care homes, licensed personal care homes, private retirement/supportive/assisted living, and hospice or hospital-based palliative programs distinguishable. They may overlap at a physical location but are not automatically the same service or admission pathway.
- Do not treat a listing as a quality ranking, recommendation, endorsement, or statement of suitability for a particular person.

## Public directory source

The public directory is available at [caremap-regina.pages.dev](https://caremap-regina.pages.dev/). The `site/` directory contains its static page source and generated facility dataset. The page includes a Leaflet/OpenStreetMap location map, care-setting filters, source-backed memory and palliative/end-of-life evidence filters, search, source excerpts, care-pathway distinctions, navigation resources and a Family FAQ. Use `#faq` for help or `#saskatchewan-special-care-home-admission` for the assessment steps. The capability filters are conservative: a missing positive source note stays unknown, not “not offered.”

At viewport widths above 920 CSS px and heights of at least 600 CSS px, the listing panel is capped at the viewport height minus 96 CSS px. Cards scroll within the panel while the heading, result count and return link stay above them. The page can still scroll outside the cards or when the list reaches an edge. At narrower widths or shorter heights, the cards scroll with the page.

The site dataset is regenerated from the research snapshots and cached geocodes with:

```bash
python3 scripts/build_site_data.py
python3 scripts/validate_site_data.py
```

`python3 scripts/geocode_site_data.py` refreshes missing or street-level address matches using rate-limited OpenStreetMap Nominatim requests; review the precision and notes before publishing any changed coordinates. The map is not entrance-verified, and eight records are currently unpinned. Publishing uses a manual Cloudflare Pages Direct Upload; Git pushes to this repository do not deploy changes automatically.

## Local regression checks

Run from the repository root with Python and its standard library.

```bash
python3 -B scripts/validate_site_data.py
python3 -B scripts/report_duplicates.py --check
python3 -B -m unittest discover -s tests -v
```

The validator checks the generated schema, counts, dated sources and report citations, then compares the snapshot with a rebuild from the local inputs. The tests exercise corrupt copies and verify an isolated CLI rebuild matches `site/facilities.json` byte for byte. All three commands use the checked-in geocode cache and work offline.

After reviewing input changes, regenerate with `python3 -B scripts/build_site_data.py` and then `python3 -B scripts/report_duplicates.py`. Review the [candidate pairs](DUPLICATES.md) and record decisions separately in [the run record](REGRESSION-CHECKS.md). The report compares all raw pairs and all displayed pairs separately. Only explicit registry links combine evidence. Check mode fails on a missing or changed report and leaves it untouched.

The card rendering checks need only Node.js and its built-in test runner:

```bash
node --test tests/test_card_rendering.cjs tests/test_service_labels.cjs tests/test_source_provenance.cjs
```

Serve the production page for a browser walkthrough, following the local setup in [the accessibility audit](ACCESSIBILITY-AUDIT.md).

```bash
python3 -B -m http.server 18765 --bind 127.0.0.1 --directory site
```

For the automated family navigation check, leave that server running and use a second terminal with a Python virtual environment. Install Playwright and its Chromium browser once. The standard-library tests above work without either dependency.

```bash
python3 -m pip install playwright
python3 -m playwright install chromium
python3 -B tests/check_family_navigation.py
```

This check blocks external requests and exercises keyboard routes, source-backed cards, filtering, delayed loads and unavailable data at desktop and phone widths.

For the automated browser regression, leave the server running and use a second terminal at the repository root. Install Node.js dependencies in a disposable local folder. Skip the browser install if you set `CHROMIUM_PATH` to an existing Chromium executable.

```bash
npm install --prefix .browser playwright leaflet@1.9.4
.browser/node_modules/.bin/playwright install chromium
NODE_PATH="$PWD/.browser/node_modules" node tests/browser.cjs
```

The suite serves Leaflet from the local package, blocks other external requests and checks a second layout with all map assets blocked. Synthetic data changes are confined to intercepted browser responses. The Python suite needs none of these packages.

For a manual walkthrough, open <http://127.0.0.1:18765/>. Use `site/facilities.json` for expected card IDs and counts. Each listing has a `data-id` attribute, and the result count settles after the search input debounce.

1. Compare the initial cards, result count, navigation resources and snapshot date with the JSON.
2. Search for `  qUEEn vICToria  `, `4518 Montague` and a no-match term. Check results and the settled count. Select Private and Public together to verify category OR. Toggle Memory and Palliative independently and together to verify both evidence requirements. Add a name query with active filters. Clear all and verify the input and pressed states reset and the full list returns.
3. Open **Sources (N)** on Helping Hands and Queen Victoria Estates. Compare the report wording, source links, source retrieval dates, excerpts and report limitations. Helping Hands has an unconfirmed operator report. Queen Victoria lists select apartments with unknown estimated wait and join status, two checked citations and the exact price with exclusions. Both fixtures omit a publisher report date.
4. Inspect Harvest Haven's published monthly price, the Williston's conflicting prices and leasing address, Queen Victoria's report-linked rates, and Archangels' qualified “May offer” descriptions. In Care navigation, compare the provincial assessment resource's conditional waitlist guidance, government source link and retrieval date.
5. With map assets loaded, count coordinates in the full list and in Private results and compare them with the map status. Search for the Williston and verify one card and zero pins. In a fresh browser context, block `unpkg.com` and reload. Verify the map fallback appears and search and category filtering still work. Stop the server when finished.

See [the regression run record](REGRESSION-CHECKS.md) for outcomes and coverage gaps.

### Offline accessibility journey

The separate [browser suite](browser_tests/test_accessibility.py) uses Python 3.13.7, Playwright 1.58.0 and its headless Chromium 145.0.7632.6 (build 1208) on Linux. Set up once with network access and Chromium system dependencies installed. The assets match the production URLs for Leaflet 1.9.4 and Leaflet.markercluster 1.5.3. Both Leaflet files also undergo the page’s browser integrity checks.

```bash
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r browser_tests/requirements.txt
python3 -m playwright install chromium
mkdir -p browser_tests/assets
for asset in leaflet@1.9.4/dist/leaflet.css leaflet@1.9.4/dist/leaflet.js leaflet.markercluster@1.5.3/dist/leaflet.markercluster.js; do
  curl -fsSL "https://unpkg.com/$asset" -o "browser_tests/assets/${asset##*/}" || exit 1
done
sha256sum -c browser_tests/SHA256SUMS
```

From the root with that environment active, run twice for fresh contexts.

```bash
python3 -B -m unittest discover -s browser_tests -v
```

The suite verifies SHA-256 before launch, serves only `site/` on an ephemeral loopback port, fulfills library requests from disk, substitutes blank tiles and rejects other destinations. Missing assets or browser binaries fail setup. No live map, calls or external guide visits are required. See the [December 17 audit](ACCESSIBILITY-AUDIT.md#december-17-2026-review) for the tested combinations, remaining manual work and the resolution of the initial snapshot-parity failure.

## Geography and next scope

Initial geography is Regina proper. Nearby communities should be labeled separately rather than silently mixed in. Useful future work: re-check the dated entries, reconcile official facility lists and registry records, clarify the unresolved conflicts, and systematically research additional residential options before treating the directory as broadly comprehensive.

## Sources

[42] http://personalcarehomes.saskatchewan.ca
    > "This information is not intended to guarantee the conditions of a home at all times and should not be relied upon for that purpose. Persons wishing to use the information provided within or through this website in selecting a personal care home, or with questions about the inspection results for a particular home, should contact the personal care home licensee directly."
[64] https://www.saskatchewan.ca/residents/health/accessing-health-care-services/care-at-home-and-outside-the-hospital/personal-care-homes
    > "Personal care homes provide lodging, meals and assistance with or supervision of the activities of daily living. They are privately owned and operated businesses, licensed and monitored by the Ministry of Health."
[65] https://www.saskatchewan.ca/residents/health/accessing-health-care-services/care-at-home-and-outside-the-hospital/special-care-homes
    > "Special care homes – also called nursing homes – provide care when your needs can no longer be met in the community. Special care homes are run by the Saskatchewan Health Authority or operated by a provider that has a contract with the health authority."
[73] https://personalcarehomes.saskatchewan.ca/PersonalCareHomes/Table?searchText=Regina&pageNumber=1
    > "106\tRegina\tVictoria Park Personal Care Community\t2400 E Arens Rd Regina SK S4V 3G6\tRegina Assisted Group Ltd.\t(306) 522-4300\t8221"
[74] https://personalcarehomes.saskatchewan.ca/PersonalCareHomes/Table?searchText=Regina&pageNumber=2
    > "10\tRegina\tL & S Lifestyle Support Inc.\t4024 Delhaye Way Regina SK S4W 0N5\tArlene Lagrimas\t(306) 216-6122\t9167\tInitial Licence Date: 2023-06-01."
[75] https://personalcarehomes.saskatchewan.ca/PersonalCareHomes/Table?searchText=Regina&pageNumber=3
    > "85\tRegina\tGreen Falls Landing\t3850 Green Falls Drive, 1st And 2nd Floor Regina SK S4V 3M1\tRevera Retirement Genpar Inc.\t(306) 559-5657\t9093"
