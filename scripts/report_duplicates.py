#!/usr/bin/env python3
"""Review raw and displayed identities without changing the directory."""
import argparse
from dataclasses import dataclass
from html import escape
from itertools import combinations, product
import re
import unicodedata

from build_site_data import ROOT, build_snapshot
from validate_site_data import read_json, require, validate_against_inputs, validate_snapshot

TYPES = dict(zip("st ave rd dr blvd cres pl".split(),
                 "street avenue road drive boulevard crescent place".split()))
COMMON = set("the care home personal special residence".split())
LEGAL = re.compile(r"(?:^| )(?:ltd|limited|inc|incorporated|corporation)$")
QUALIFIER = re.compile(r"\b(?:unit|suite|apt|apartment|floor) \w+\b|"
                       r"\b\d+(?:st|nd|rd|th)?(?: and \d+(?:st|nd|rd|th)?)? floor\b")
POSTAL = re.compile(r"\b[a-z]\d[a-z]\s?\d[a-z]\d\b")
GROUPS = ("Declared joins", "Related programs", "Unresolved exact", "Likely overlaps")


def fold(text, street=False):
    text = unicodedata.normalize("NFKC", text or "").casefold()
    text = re.sub("['’‘ʼ]", "", text)
    # Keep numeric separators only inside civic numbers, including spaced pairs.
    if street:
        text = re.sub(r"(?<=\d)\s*([/&‐‑–—-])\s*(?=\d)",
                      lambda m: m[1] if m[1] in "/&" else "-", text)
        text = re.sub(r"(?<!\d)&|&(?!\d)", " and ", text)
        text = re.sub(r"(?<!\d)[/-]", " ", text)
        return " ".join(re.findall(r"[^\W_]+(?:[/&-](?=\d)[^\W_]+)*", text))
    return " ".join(re.findall(r"[^\W_]+", text.replace("&", " and ")))


def address_keys(address):
    text = fold(address, True)
    postal = {p.replace(" ", "") for p in POSTAL.findall(text)}
    street = re.split(r"\bregina\b|\bsaskatchewan\b|\bsk\b|" + POSTAL.pattern,
                      fold(re.split(r"[;(]", address or "")[0], True))[0]
    full = " ".join(TYPES.get(t, t) for t in street.split())
    return full, " ".join(QUALIFIER.sub("", full).split()), postal, QUALIFIER.findall(full)


@dataclass
class Identity:
    path: str
    row: dict
    card: str

    def __post_init__(self):
        self.id = self.row["id"]
        self.address = self.row.get("location", {}).get("address_as_published", self.row.get("address"))
        self.street, self.building, self.postal, self.units = address_keys(self.address)
        self.names = [self.row["name"], *self.row.get("alternate_names", [])]
        self.keys = [fold(name) for name in self.names]
        self.role = self.row.get("address_role")
        if self.id == "private-the-williston-harbour-landing":
            self.role = "leasing"

    def describe(self):
        field = "source_refs" if "source_refs" in self.row else "sources"
        names = ", ".join(f"{n} → {k}" for n, k in zip(self.names, self.keys))
        return (f"[{self.path}]({self.path}) {safe(self.id)}.{field} → card {safe(self.card)}"
                f"<br>{safe(names)}<br>{safe(self.address or 'unknown')}<br>"
                f"Street / building: {safe(self.street)} / {safe(self.building)}")


def safe(value):
    return re.sub(r"([\\|`*_\[\]~])", r"\\\1", escape(value)).replace("\n", "<br>")


def compare(a, b):
    reasons = []
    flags = []
    join = a.row.get("registry_cross_reference") == b.id or b.row.get("registry_cross_reference") == a.id
    parent = a.row.get("parent_facility_id") == b.id or b.row.get("parent_facility_id") == a.id
    if join:
        reasons.append("explicit registry link")
    if parent:
        reasons.append("parent link")
    same = bool(a.keys[0] and a.keys[0] == b.keys[0])
    street = bool(a.street and a.street == b.street)
    if same:
        reasons.append("canonical name")
    if street:
        reasons.append("full street")
    if a.building and a.building == b.building:
        reasons.append("building")
    for (i, x), (j, y) in product(enumerate(a.keys), enumerate(b.keys)):
        if not x or not y:
            continue
        if x == y and (i or j):
            reasons.append("alias " + x)
        left, right = (LEGAL.sub("", key) for key in (x, y))
        if left and left == right and (x != left or y != right):
            reasons.append("legal suffix " + left)
        u, v = ([t for t in name.split() if t not in COMMON] for name in (left, right))
        shared = set(u) & set(v)
        if len(shared) >= 2 and len(shared) / len(set(u) | set(v)) >= .6:
            reasons.append("near name " + " ".join(sorted(shared)))
        if len(u) >= 2 and u[:2] == v[:2]:
            reasons.append("prefix " + " ".join(u[:2]))
    if not reasons:
        return None
    if len(a.postal | b.postal) > 1:
        flags.append("postal conflict")
    if a.units != b.units:
        flags.append("different qualifiers")
    if a.role or b.role:
        flags.append("non-residential role")
    if a.building and b.building and a.building != b.building:
        flags.append("different buildings")
    strength = "exact" if same and street and not flags else "review"
    group = GROUPS[0] if join else GROUPS[1] if parent else GROUPS[2] if strength == "exact" else GROUPS[3]
    return group, strength, list(dict.fromkeys(reasons)), flags


def render(layers):
    lines = ["# CareMap duplicate review", "",
             "Keys use NFKC, case folding, punctuation and street-type normalization. "
             "Compare canonical and alternate names, terminal legal suffixes, full streets and buildings. "
             "Near names share ≥2 distinct meaningful tokens at ≥60% Jaccard overlap or the first two meaningful tokens. "
             "Exact requires canonical and full street agreement without conflicts. Links determine disposition. "
             "Keep all other candidates separate pending review. See [decisions](REGRESSION-CHECKS.md)."]
    for layer, rows in layers.items():
        groups = {name: [] for name in GROUPS}
        for a, b in combinations(sorted(rows, key=lambda r: (r.path, r.id)), 2):
            result = compare(a, b)
            if result:
                group, strength, reasons, flags = result
                groups[group].append(f"| {a.describe()} | {b.describe()} | {strength}: "
                                     f"{safe(', '.join(reasons))} | {', '.join(flags) or 'none'} |")
        n = len(rows)
        lines.extend(["", f"## {layer} · {n} records · {n*(n-1)//2} pairs · {sum(map(len, groups.values()))} candidates"])
        for name, pairs in groups.items():
            lines.extend(["", f"### {name} ({len(pairs)})"])
            if pairs:
                lines.extend(["", "| Original → card | Original → card | Strength and reasons | Flags |",
                              "|---|---|---|---|", *pairs])
    return "\n".join(lines) + "\n"


def generate(root):
    snapshot = read_json(root / "site/facilities.json")
    validate_snapshot(snapshot)
    validate_against_inputs(snapshot, build_snapshot(root / "data"))
    raw = []
    for filename in ("licensed-personal-care-homes", "private-senior-residences", "public-special-care-homes"):
        path = f"data/{filename}.json"
        doc = read_json(root / path)
        for row in doc["facilities"] + doc.get("related_palliative_programs", []):
            raw.append(Identity(path, row, row.get("registry_cross_reference") or row["id"]))
    cards = [Identity("site/facilities.json", row, row["id"]) for row in snapshot["facilities"]]
    return render({"Raw": raw, "Displayed": cards})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    path = ROOT / "DUPLICATES.md"
    content = generate(ROOT).encode()
    if args.check:
        require(path.is_file() and path.read_bytes() == content, "DUPLICATES.md missing or stale")
        print("PASS: DUPLICATES.md is current")
    else:
        path.write_bytes(content)
        print("Wrote DUPLICATES.md")


if __name__ == "__main__":
    main()
