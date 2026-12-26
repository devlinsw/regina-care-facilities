"""Local regression checks for the CareMap research snapshot."""
import copy
import json
from html.parser import HTMLParser
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from build_site_data import build_snapshot, normalize_evidence, resolve_contact_methods
from validate_site_data import ADMISSION_ID, RESOURCE_IDS, validate_against_inputs, validate_snapshot

PCH = "licensed-personal-care-homes.json"
PRIVATE = "private-senior-residences.json"
PUBLIC = "public-special-care-homes.json"
NAV = "care-navigation-resources.json"
OUTPUT = ROOT / "site" / "facilities.json"


class PageHeadParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.title_parts = []
        self.meta = {}
        self.canonical_urls = []
        self.in_title = False

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "title":
            self.in_title = True
        elif tag == "meta" and attributes.get("name"):
            self.meta[attributes["name"].lower()] = attributes.get("content", "")
        elif tag == "link" and "canonical" in attributes.get("rel", "").lower().split():
            self.canonical_urls.append(attributes.get("href", ""))

    def handle_data(self, data):
        if self.in_title:
            self.title_parts.append(data)

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False


class PageMetadataRegressions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.page = (ROOT / "site" / "index.html").read_text(encoding="utf-8")
        cls.head = PageHeadParser()
        cls.head.feed(cls.page)
        cls.head.close()

    def test_production_page_title_matches_approved_copy(self):
        self.assertEqual(
            "".join(self.head.title_parts),
            "CareMap Regina | Explore Senior Care Options in Regina",
        )

    def test_production_page_description_matches_approved_copy(self):
        self.assertEqual(
            self.head.meta.get("description"),
            "Explore Regina care homes and support services, compare source-backed information, and find next steps for families.",
        )

    def test_production_page_canonical_uses_public_site_url(self):
        self.assertEqual(self.head.canonical_urls, ["https://caremap-regina.pages.dev/"])

    def test_preview_page_remains_noindex(self):
        self.assertEqual(self.head.meta.get("robots"), "noindex, nofollow")

    def test_page_metadata_avoids_unsupported_claims(self):
        metadata = " ".join(("".join(self.head.title_parts), self.head.meta.get("description", ""))).lower()
        for claim in (
            "complete directory",
            "all care homes",
            "live vacancies",
            "current vacancies",
            "available now",
            "personalized matching",
            "personalized match",
            "we recommend",
        ):
            with self.subTest(claim=claim):
                self.assertNotIn(claim, metadata)


class ContactPrecedenceRegressions(unittest.TestCase):
    def test_handout_numbers_take_precedence_and_keep_distinct_values(self):
        sources = [
            {"id": "registry", "source_type": "official_registry", "source_name": "Registry"},
            {"id": "operator", "source_type": "official_facility_or_operator", "source_name": "Operator"},
            {"id": "handout", "source_type": "sha_social_worker_handout", "source_name": "SHA social-worker handout"},
        ]
        normalized = [{**source, "id": f"private:test:{source['id']}"} for source in sources]
        fields = {
            "phone": [
                {"value": "306-111-2222", "source_ref": "registry", "source_label": "Registry"},
                {"value": "306-999-0000", "source_ref": "operator", "source_label": "Operator site"},
                {"value": "306-333-4444", "source_ref": "handout", "source_label": "SHA handout"},
                {"value": "+1 (306) 333-4444", "source_ref": "handout", "source_label": "SHA handout"},
                {"value": "306-555-6666", "source_ref": "handout", "source_label": "SHA handout"},
            ],
            "email": [{"value": "admissions@example.org", "source_ref": "operator", "source_label": "Operator site"}],
        }
        result = resolve_contact_methods(fields, sources, normalized, "test")
        self.assertEqual([(item["type"], item["value"], item["source_ref"]) for item in result], [
            ("phone", "306-333-4444", "private:test:handout"),
            ("phone", "306-555-6666", "private:test:handout"),
            ("email", "admissions@example.org", "private:test:operator"),
        ])

    def test_facility_fallback_keeps_distinct_sources_and_deduplicates_numbers(self):
        sources = [
            {"id": "registry", "source_type": "official_registry", "source_name": "Registry"},
            {"id": "operator", "source_type": "official_facility_or_operator", "source_name": "Operator"},
        ]
        normalized = [{**source, "id": f"private:test:{source['id']}"} for source in sources]
        fields = {"phone": [
            {"value": "306-111-2222", "source_ref": "registry", "source_label": "Registry"},
            {"value": "+1 (306) 111-2222", "source_ref": "operator", "source_label": "Operator site"},
            {"value": "306-999-0000", "source_ref": "operator", "source_label": "Operator site"},
        ]}
        result = resolve_contact_methods(fields, sources, normalized, "test")
        self.assertEqual([item["value"] for item in result], ["306-111-2222", "306-999-0000"])


def by_id(rows):
    return {row["id"]: row for row in rows}


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


class CareMapRegressions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.snapshot = read(OUTPUT)
        cls.expected = build_snapshot(ROOT / "data")

    def setUp(self):
        scratch = tempfile.TemporaryDirectory(prefix=".caremap-", dir=ROOT)
        self.addCleanup(scratch.cleanup)
        self.worktree = Path(scratch.name)
        self.data = self.worktree / "data"
        shutil.copytree(ROOT / "data", self.data)

    def write(self, filename, document):
        (self.data / filename).write_text(json.dumps(document), encoding="utf-8")

    def test_cli_rebuild_matches_checked_in_bytes(self):
        self.assertEqual(validate_snapshot(self.snapshot)[0], len(self.snapshot["facilities"]))
        validate_against_inputs(self.snapshot, self.expected)
        (self.worktree / "scripts").mkdir()
        scripts = ("build_site_data.py", "validate_site_data.py")
        for script in scripts:
            shutil.copy2(ROOT / "scripts" / script, self.worktree / "scripts" / script)
        for script in scripts:
            result = subprocess.run([sys.executable, "-B", f"scripts/{script}"],
                                    cwd=self.worktree, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.worktree / "site" / OUTPUT.name).read_bytes(), OUTPUT.read_bytes())

    def test_each_input_record_preserves_evidence_and_disposition(self):
        pch = by_id(read(self.data / PCH)["facilities"])
        private = by_id(read(self.data / PRIVATE)["facilities"])
        public_doc = read(self.data / PUBLIC)
        public = by_id(public_doc["facilities"])
        programs = by_id(public_doc["related_palliative_programs"])
        profiles = {row["registry_cross_reference"]: row for row in private.values()
                    if row["registry_cross_reference"] is not None}
        standalone = {key: row for key, row in private.items() if row["registry_cross_reference"] is None}
        facilities = by_id(self.snapshot["facilities"])
        self.assertEqual(facilities.keys(), (pch | standalone | public | programs).keys())

        for identifier, row in (pch | standalone | public | programs).items():
            with self.subTest(identifier=identifier):
                actual = facilities[identifier]
                profile = profiles.get(identifier, standalone.get(identifier, {}))
                raw_groups = [("public", row["source_refs"], row)] if identifier in public or identifier in programs else []
                if identifier in pch:
                    raw_groups.append(("pch", row["sources"], row))
                    self.assertEqual(actual["registry_notes"], row["registry"].get("attributes_as_published"))
                    self.assertEqual(actual["capacity_as_published"], row["registry"].get("authorized_capacity_residents"))
                if profile:
                    raw_groups.append(("private", profile["sources"], profile))
                    for field in ("operator", "services"):
                        self.assertEqual(actual[field], profile.get(field))
                    self.assertEqual(actual["care_types"], profile["care_type"])
                self.assertEqual(actual["address"], row.get("location", {}).get("address_as_published", row.get("address")))
                self.assertEqual(actual["notes"], (profile or row).get("notes"))
                self.assertEqual(actual["price_as_published"], profile.get("price"))
                self.assertEqual(actual["parent_facility_id"], row.get("parent_facility_id"))
                for field in ("service_display", "cost_display", "field_notes"):
                    entries = [entry for _, _, original in raw_groups for entry in original.get(field, [])]
                    self.assertEqual(actual.get(field), entries or None)
                inspection = row.get("registry", {}).get("inspection_on") or row.get("inspection_on") or profile.get("inspection_on")
                self.assertEqual(actual.get("inspection_on"), inspection)
                expected_sources = []
                expected_reports = []
                for kind, sources, original in raw_groups:
                    prefix = f"{kind}:{original['id']}:"
                    for source in sources:
                        expected_sources.append((source["url"], source["retrieved_on"], source["evidence_excerpt"],
                                                 prefix + source["id"] if "id" in source else None))
                    for report in original.get("availability_reports", []):
                        expected_reports.append({**report, "source_refs": [prefix + ref for ref in report["source_refs"]]})
                self.assertEqual([(s["url"], s["retrieved_on"], s["evidence_excerpt"], s.get("id"))
                                  for s in actual["sources"]], expected_sources)
                self.assertEqual(actual.get("availability_reports", []), expected_reports)

        williston = facilities["private-the-williston-harbour-landing"]
        self.assertIn("$2,850–$6,950/month", williston["price_as_published"])
        self.assertIn("no effective date resolves the discrepancy", williston["notes"])
        self.assertIsNone(williston["coordinates"])
        queen = facilities["private-queen-victoria-estates"]
        for text in ("$2,945/month", "$5,495/month", "exclude care and medication-management"):
            self.assertIn(text, queen["price_as_published"])
        hospice = facilities["regina-wascana-grace-hospice"]
        self.assertIn(hospice["parent_facility_id"], facilities)
        self.assertNotEqual(hospice["id"], hospice["parent_facility_id"])
        self.assertEqual(self.snapshot["navigation_resources"], read(self.data / NAV)["resources"])

    def test_literal_question_mark_positive_qualifier_and_optional_report_date(self):
        document = read(self.data / PRIVATE)
        queen = by_id(document["facilities"])["private-queen-victoria-estates"]
        queen["notes"] = "Respite? Ask the operator before assuming access."
        queen["memory_care"] = "Memory care is offered for early memory loss only."
        queen["palliative_end_of_life"] = "Unknown; ask the operator."
        queen["retrieved_on"] = "2026-12-01"
        queen["availability_reports"][0]["reported_on"] = "2024-02-29"
        document["retrieved_on"] = "2026-12-01"
        self.write(PRIVATE, document)
        snapshot = build_snapshot(self.data)
        actual = by_id(snapshot["facilities"])[queen["id"]]
        self.assertEqual(actual["notes"], queen["notes"])
        self.assertEqual(actual["memory_support_evidence"], queen["memory_care"])
        self.assertIs(actual["has_memory_support_evidence"], True)
        self.assertIsNone(actual["end_of_life_evidence"])
        self.assertIs(actual["has_end_of_life_evidence"], False)
        self.assertEqual(snapshot["retrieved_on"], "2026-12-01")
        self.assertEqual(actual["availability_reports"][0]["reported_on"], "2024-02-29")
        self.assertEqual(actual["sources"][0]["retrieved_on"], queen["sources"][0]["retrieved_on"])

    def test_navigation_contract(self):
        resources = self.snapshot["navigation_resources"]
        self.assertEqual(set(by_id(resources)), RESOURCE_IDS)
        for resource in resources:
            for field in ("service_description", "eligibility_or_access"):
                for value in (None, "   "):
                    with self.subTest(resource=resource["id"], field=field, value=value):
                        document = read(ROOT / "data" / NAV)
                        row = by_id(document["resources"])[resource["id"]]
                        if value is None:
                            del row[field]
                        else:
                            row[field] = value
                        self.write(NAV, document)
                        with self.assertRaisesRegex(SystemExit, f"{field} missing for {row['id']}"):
                            build_snapshot(self.data)

    def test_source_provenance_is_classified_and_missing_types_stay_unknown(self):
        source_types = [source.get("source_type") for item in self.snapshot["facilities"]
                        for source in item["sources"]]
        self.assertNotIn("official_or_unspecified", source_types)
        self.assertEqual(source_types.count("sha_facility_page"), 10)
        self.assertEqual(source_types.count("government_guidance"), 7)
        self.assertEqual(source_types.count("government_inspection_listing"), 2)
        self.assertEqual(source_types.count("official_facility_or_operator"), 61)
        facilities = by_id(self.snapshot["facilities"])
        sha_sources = [source for item in facilities.values() for source in item["sources"]
                       if source.get("source_type") == "sha_facility_page"]
        operator_sources = [source for identifier in (
            "quappelle-house", "santa-maria-senior-citizens-home", "regina-wascana-grace-hospice")
            for source in facilities[identifier]["sources"]
            if source.get("source_type") == "official_facility_or_operator"]
        self.assertEqual(len(sha_sources), 10)
        self.assertEqual(len(operator_sources), 10)

        document = read(self.data / PUBLIC)
        quappelle = by_id(document["facilities"])["quappelle-house"]
        quappelle["source_refs"][0].pop("source_type")
        self.write(PUBLIC, document)
        snapshot = build_snapshot(self.data)
        source = by_id(snapshot["facilities"])["quappelle-house"]["sources"][0]
        self.assertEqual(source["source_type"], "unknown")
        validate_snapshot(snapshot)

        ambiguous = copy.deepcopy(self.snapshot)
        by_id(ambiguous["facilities"])["quappelle-house"]["sources"][0]["source_type"] = "official_or_unspecified"
        with self.assertRaisesRegex(SystemExit, "source type must be explicit and supported"):
            validate_snapshot(ambiguous)

    def test_explicit_handout_type_is_not_rewritten_as_registry(self):
        source = {
            "url": "https://example.org/sha-handout.pdf",
            "retrieved_on": "2026-11-25",
            "evidence_excerpt": "Example excerpt from an explicitly identified handout.",
            "source_name": "SHA social-worker handout",
            "source_type": "sha_social_worker_handout",
        }
        normalized = normalize_evidence({"id": "test", "sources": [source]}, "pch")["sources"][0]
        self.assertEqual(normalized["source_type"], "sha_social_worker_handout")
        self.assertEqual(normalized["name"], "SHA social-worker handout")

    def test_registry_inspection_and_merged_display(self):
        document = read(self.data / PCH)
        row = by_id(document["facilities"])["sk-pch-9224"]
        row["registry"]["inspection_on"] = "2024-02-29"
        row["service_display"] = [{"phrase": "Respite?", "note": "Weekdays only."}]
        self.write(PCH, document)
        actual = by_id(build_snapshot(self.data)["facilities"])[row["id"]]
        self.assertEqual(actual["inspection_on"], "2024-02-29")
        self.assertEqual(actual["service_display"], row["service_display"] +
                         by_id(self.snapshot["facilities"])[row["id"]]["service_display"])

    def test_public_admission_contacts_have_matching_local_evidence(self):
        records = by_id(self.snapshot["facilities"])
        source = read(ROOT / "data" / PUBLIC)
        homes = by_id(source["facilities"])
        expected = {
            "santa-maria-senior-citizens-home": "306-766-7200",
            "william-booth-special-care-home": "306-766-7200",
        }
        for identifier, phone in expected.items():
            with self.subTest(identifier=identifier):
                contact = records[identifier]["admission_contact"]
                self.assertEqual(contact["phone"], phone)
                excerpts = " ".join(item["evidence_excerpt"] for item in records[identifier]["sources"])
                self.assertIn("".join(filter(str.isdigit, phone)), "".join(filter(str.isdigit, excerpts)))
                self.assertEqual(homes[identifier]["admission_contact"]["phone"], phone)
        for item in source["facilities"]:
            if item["id"] not in expected:
                self.assertNotIn("admission_contact", item)

        changed = read(self.data / PUBLIC)
        by_id(changed["facilities"])["william-booth-special-care-home"]["admission_contact"]["phone"] = "306-000-0000"
        self.write(PUBLIC, changed)
        with self.assertRaisesRegex(SystemExit, "lacks matching source evidence"):
            build_snapshot(self.data)

    def test_invalid_display_and_field_references(self):
        for field, value in (
            ("inspection_on", "2026-02-29"),
            ("service_display", [{"phrase": " "}]),
            ("service_display", [{"phrase": "Respite?", "note": ""}]),
            ("cost_display", [{"kind": "estimate", "text": "$1"}]),
            ("cost_display", [{"kind": "range", "text": " "}]),
            ("cost_display", [{"kind": "amount", "text": "$1", "secondary_directory_date": "2024-04-31"}]),
            ("field_notes", [{"field": "phone", "text": "Numbers differ.", "source_urls": ["foreign"]}]),
        ):
            with self.subTest(field=field, value=value):
                document = read(ROOT / "data" / PRIVATE)
                document["facilities"][0][field] = value
                self.write(PRIVATE, document)
                with self.assertRaises(SystemExit):
                    build_snapshot(self.data)
                snapshot = copy.deepcopy(self.snapshot)
                snapshot["facilities"][0][field] = value
                with self.assertRaises(SystemExit):
                    validate_snapshot(snapshot)

    def test_rejects_corrupt_inputs(self):
        cases = [
            (PRIVATE, "schema_version", lambda d: d.update(schema_version=1)),
            (PRIVATE, "retrieved_on", lambda d: d.update(retrieved_on="2026-02-29")),
            (PRIVATE, "retrieved_on", lambda d: d["facilities"][0].pop("retrieved_on")),
            (PRIVATE, "invalid registry_cross_reference", lambda d: d["facilities"][0].update(registry_cross_reference="missing")),
            (PRIVATE, "duplicates registry_cross_reference", lambda d: d["facilities"][0].update(registry_cross_reference="sk-pch-8457")),
            (PUBLIC, "parent_facility_id", lambda d: d["related_palliative_programs"][0].update(parent_facility_id="missing")),
            (NAV, "wait-list guidance", lambda d: by_id(d["resources"])["saskatchewan-special-care-home-admission"].pop("waitlist_guidance")),
            ("osm-geocodes.json", "cached geocode retrieval date", lambda d: next(row for row in d.values() if row.get("status") == "ok").update(retrieved_on="2026-13-01")),
        ]
        for filename, diagnostic, mutate in cases:
            with self.subTest(filename=filename, diagnostic=diagnostic):
                document = read(ROOT / "data" / filename)
                mutate(document)
                self.write(filename, document)
                with self.assertRaisesRegex(SystemExit, diagnostic):
                    build_snapshot(self.data)
                shutil.copy2(ROOT / "data" / filename, self.data / filename)

    def test_contact_values_must_match_their_cited_source_excerpt(self):
        document = read(self.data / PRIVATE)
        helping = by_id(document["facilities"])["private-helping-hands-personal-care-home"]
        helping["contact_fields"]["phone"][1]["value"] = "306-000-0000"
        self.write(PRIVATE, document)
        with self.assertRaisesRegex(SystemExit, "lacks matching source evidence"):
            build_snapshot(self.data)

    def test_rejects_corrupt_raw_reports(self):
        for diagnostic, replacement in (
            ("nonempty source references", None),
            ("nonempty source references", []),
            ("unresolved source reference", ["foreign"]),
            ("duplicate source reference", ["saskatchewan-listing", "saskatchewan-listing"]),
        ):
            with self.subTest(replacement=replacement):
                document = read(self.data / PRIVATE)
                queen = by_id(document["facilities"])["private-queen-victoria-estates"]
                report = queen["availability_reports"][0]
                if replacement is None:
                    del report["source_refs"]
                else:
                    report["source_refs"] = replacement
                self.write(PRIVATE, document)
                with self.assertRaisesRegex(SystemExit, diagnostic):
                    build_snapshot(self.data)

    def test_rejects_corrupt_output(self):
        cases = [
            ("schema_version", lambda d, q: d.update(schema_version=True)),
            ("needs a name", lambda d, q: q.update(name=" ")),
            ("parent_facility_id", lambda d, q: q.update(parent_facility_id="missing")),
            ("record_type", lambda d, q: q.pop("record_type")),
            ("care types", lambda d, q: q.update(care_types=[7])),
            ("flag/evidence mismatch", lambda d, q: q.update(has_memory_support_evidence=0)),
            ("source evidence required", lambda d, q: q.update(sources=[])),
            ("absolute HTTPS", lambda d, q: q["sources"][0].update(url="https:///missing")),
            ("source 1 retrieval date", lambda d, q: q["sources"][0].update(retrieved_on="2026-04-31")),
            ("display name", lambda d, q: q["sources"][0].pop("name")),
            ("duplicate source ID", lambda d, q: q["sources"].append(q["sources"][0])),
            ("nonempty source references", lambda d, q: q["availability_reports"][0].pop("source_refs")),
            ("unresolved source reference", lambda d, q: q["availability_reports"][0].update(source_refs=["foreign"])),
            ("duplicate source reference", lambda d, q: q["availability_reports"][0]["source_refs"].extend(
                q["availability_reports"][0]["source_refs"][:1])),
            ("publisher report date", lambda d, q: q["availability_reports"][0].update(reported_on="2026-02-29")),
            ("invalid report price flag", lambda d, q: q["availability_reports"][0].update(includes_published_price=1)),
            ("needs published price", lambda d, q: q.update(price_as_published=" ")),
            ("mapping_note", lambda d, q: by_id(d["facilities"])["private-the-williston-harbour-landing"].update(mapping_note=None)),
            ("nonblank id", lambda d, q: d["navigation_resources"][0].pop("id")),
            ("duplicate ID", lambda d, q: d["navigation_resources"].append(d["navigation_resources"][0])),
            ("unresolved source reference", lambda d, q: by_id(d["navigation_resources"])[ADMISSION_ID].update(waitlist_source_ref="unknown")),
            ("missing navigation resources", lambda d, q: d["navigation_resources"].pop()),
            ("mapped_count", lambda d, q: d.update(mapped_count=0)),
            ("record_count", lambda d, q: d.update(record_count=0)),
            ("duplicate ID", lambda d, q: d["facilities"].append(q)),
        ]
        for diagnostic, mutate in cases:
            with self.subTest(diagnostic=diagnostic):
                snapshot = copy.deepcopy(self.snapshot)
                mutate(snapshot, by_id(snapshot["facilities"])["private-queen-victoria-estates"])
                with self.assertRaisesRegex(SystemExit, diagnostic):
                    validate_snapshot(snapshot)

    def test_rejects_stale_or_changed_output(self):
        cases = [
            ("retrieved_on", lambda d, q: d.update(retrieved_on="2026-12-01")),
            (r"private-queen-victoria-estates\.notes", lambda d, q: q.update(notes="Changed qualifier")),
            (r"private-queen-victoria-estates\.price_as_published", lambda d, q: q.update(price_as_published="$2,945")),
            (r"private-queen-victoria-estates\.availability_reports",
             lambda d, q: q["availability_reports"][0].update(text="Waitlist open.")),
            ("IDs differ from inputs", lambda d, q: by_id(d["facilities"])["sk-pch-9237"].update(id="split-merge")),
        ]
        for diagnostic, mutate in cases:
            with self.subTest(diagnostic=diagnostic):
                snapshot = copy.deepcopy(self.snapshot)
                mutate(snapshot, by_id(snapshot["facilities"])["private-queen-victoria-estates"])
                validate_snapshot(snapshot)
                with self.assertRaisesRegex(SystemExit, diagnostic):
                    validate_against_inputs(snapshot, self.expected)


if __name__ == "__main__":
    unittest.main()
