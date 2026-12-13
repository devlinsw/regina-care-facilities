# Regina Care Facilities — research repository

An evidence-first working directory for families researching care options in Regina, Saskatchewan. A one-page, early draft site has been built from these source-backed snapshots; it is an aid to exploration, not a complete live directory, quality ranking, placement decision, or care recommendation service.

## Current snapshot

All files below are dated **November 25, 2026**. Counts are dataset rows, not unique facilities across files; the same residence can appear in a provincial registry snapshot and a supplemental profile.

| File | Snapshot | What it contains |
|---|---:|---|
| [`data/licensed-personal-care-homes.json`](data/licensed-personal-care-homes.json) | 51 listings | Regina results from the Saskatchewan Personal Care Homes Registry, preserving facility number, published address/phone, authorized capacity, published licence attributes, source URL, retrieval date, and exact registry row.[73][74][75] |
| [`data/public-special-care-homes.json`](data/public-special-care-homes.json) | 10 entries | SHA/public special-care-home and related mixed-care residence profiles, plus a separately identified Regina Grace Hospice program. Includes facility-level evidence, pathway notes, and unresolved conflicts. |
| [`data/private-senior-residences.json`](data/private-senior-residences.json) | 18 profiles | An initial, explicitly partial scan of privately operated senior residences and care options. Ten profiles cross-reference a licensed personal care home in the registry dataset. |
| [`data/care-navigation-resources.json`](data/care-navigation-resources.json) | 3 resources | Regina palliative home-care contact, Pasqua Hospital palliative-care unit, and the provincial special-care-home assessment/admission pathway. |
| [`site/index.html`](site/index.html) | 1-page draft | Responsive, source-linked directory with a Regina map, care-setting and evidence filters, search, and care-pathway guidance. |
| [`site/facilities.json`](site/facilities.json) | 70 unique listings | Generated website dataset; 62 have a geocoded map point, with precision and notes preserved. Eight are intentionally unpinned because a usable facility match was not established or the published address was not a residence location. |
| [`data/osm-geocodes.json`](data/osm-geocodes.json) | Geocoding cache | OpenStreetMap/Nominatim match details, query, date, and precision used by the website-data builder. It is a research cache, not independent address verification. |

The provincial categories are not interchangeable. Personal care homes are privately owned and operated businesses licensed and monitored by the Ministry; special care homes (nursing homes) are run by SHA or by a contracted provider and use an assessment/admission pathway.[64][65] Keep these distinctions visible in any future filters and explain that a residence's advertised service label does not necessarily establish the provincial placement or funding route.

## Data cautions

- The personal-care-home registry warns that its information is not a guarantee of a home's conditions at all times and recommends contacting the licensee directly.[42] This research pass did not contact facilities.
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

## Draft website

`site/` is a static, single-page draft. It includes a Leaflet/OpenStreetMap location map, care-setting filters, source-backed memory and palliative/end-of-life evidence filters, search, source excerpts, care-pathway distinctions, and navigation resources. The capability filters are conservative: a missing positive source note stays unknown, not “not offered.”

The site dataset is regenerated from the research snapshots and cached geocodes with:

```bash
python3 scripts/build_site_data.py
python3 scripts/validate_site_data.py
```

`python3 scripts/geocode_site_data.py` refreshes missing or street-level address matches using rate-limited OpenStreetMap Nominatim requests; review the precision and notes before publishing any changed coordinates. The map is not entrance-verified, and eight records are currently unpinned. The HTML includes `noindex`/`nofollow` because this is an early review draft. Cloudflare Pages Direct Upload is static/manual: future Git pushes will not deploy automatically.

## Local regression checks

From the repository root, provision the pinned browser and map assets once. The
setup downloads dependencies into the ignored `.directory-checks/` directory
and uses the host's existing Chromium runtime libraries.

```bash
mkdir -p .directory-checks/tmp
export TMPDIR="$PWD/.directory-checks/tmp"
python3 -m venv .directory-checks/venv
.directory-checks/venv/bin/python -m pip --disable-pip-version-check --no-cache-dir install -r requirements-browser.txt
PLAYWRIGHT_BROWSERS_PATH="$PWD/.directory-checks/browsers" \
  .directory-checks/venv/bin/python -m playwright install chromium --only-shell

for asset in leaflet@1.9.4/{leaflet.js,leaflet.css} \
  leaflet.markercluster@1.5.3/{leaflet.markercluster.js,MarkerCluster.css,MarkerCluster.Default.css}; do
  package=${asset%/*}
  file=${asset##*/}
  mkdir -p ".directory-checks/assets/$package"
  curl -fsSL "https://unpkg.com/$package/dist/$file" -o ".directory-checks/assets/$asset" || break
done
```

Run the full check from the repository root. After setup it uses a loopback
server and local assets. It validates the snapshots and generated data, runs
the builder in a disposable directory, compares the parsed output in array
order, and exercises the committed site in Chromium. Missing browser
dependencies fail the full check. See [CHECKS.md](CHECKS.md) for the recorded
run and pending acceptance cases.

```bash
python3 scripts/check_directory.py
```

The data validator can also run independently. Pass `--snapshot-dir` and
`--generated-data` to validate isolated inputs, such as a candidate rebuild.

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
