"""Comparison rules and read-only report verification."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from report_duplicates import Identity, address_keys, compare, fold, render


def identity(key, name, address="", **extra):
    return Identity("sample.json", dict(id=key, name=name, address=address, **extra), key)


class DuplicateChecks(unittest.TestCase):
    def test_keys(self):
        self.assertEqual(fold("Ｓt. Mary’s & Co."), "st marys and co")
        self.assertEqual(address_keys("2nd Floor - 4000 James Hill Rd Regina SK")[:2],
                         ("2nd floor 4000 james hill road", "4000 james hill road"))
        self.assertEqual(len({address_keys(n + " Main St")[0] for n in
                              ("101", "101/103", "101-103", "101 & 103", "101 103")}), 5)
        self.assertIsNone(compare(identity("a", "Care Home"), identity("b", "Personal Care Home")))

    def test_strength_and_links(self):
        a = identity("a", "King’s", "Unit 2, 10 Main Ave Regina SK S4V 3N5")
        b = identity("b", "Kings", "Unit 2, 10 Main Avenue")
        self.assertEqual(compare(a, b)[1], "exact")
        for address in ("Unit 3, 10 Main Avenue", "Unit 2, 10 Main Ave Regina SK S4V 3M1"):
            self.assertEqual(compare(a, identity("c", "Kings", address))[1], "review")
        self.assertIn("building", compare(a, identity("d", "Else", "10 Main Ave"))[2])
        self.assertIn("alias kings", compare(a, identity("e", "Else", alternate_names=["Kings"]))[2])
        self.assertEqual(compare(a, identity("f", "Else", parent_facility_id="a"))[0], "Related programs")
        self.assertEqual(compare(a, identity("g", "Kings Ltd."))[1], "review")

    def test_order_and_escaping(self):
        rows = [identity("a", "A|B <test>"), identity("b", "A B test")]
        result = render({"raw": rows})
        self.assertEqual(result, render({"raw": rows[::-1]}))
        self.assertIn(r"A\|B &lt;test&gt;", result)

    def test_cli(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as folder:
            root = Path(folder)
            for path in ("data", "scripts", "site"):
                shutil.copytree(ROOT / path, root / path)
            report = root / "DUPLICATES.md"

            def run(*args, succeeds=True):
                proc = subprocess.run([sys.executable, "-B", "scripts/report_duplicates.py", *args],
                                      cwd=root, capture_output=True, text=True)
                self.assertEqual(proc.returncode == 0, succeeds, proc.stderr)

            run("--check", succeeds=False)
            self.assertFalse(report.exists())
            run()
            expected = (ROOT / report.name).read_bytes()
            self.assertEqual(report.read_bytes(), expected)
            run()
            run("--check")
            self.assertEqual(report.read_bytes(), expected)
            report.write_bytes(b"stale")
            run("--check", succeeds=False)
            self.assertEqual(report.read_bytes(), b"stale")
            report.write_bytes(expected)
            (root / "data/private-senior-residences.json").write_text("{}")
            run(succeeds=False)
            self.assertEqual(report.read_bytes(), expected)
