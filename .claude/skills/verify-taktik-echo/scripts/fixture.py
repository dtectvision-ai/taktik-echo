#!/usr/bin/env python3
"""Anonymize captured hierarchy dumps into a checkout's test fixtures and record them in manifest.json.

    fixture.py --mapping .claude/proofs/device/verifai-211-fixture-map.json \
        --checkout <checkout> --platform facebook --review

The mapping is a local JSON file kept under the evidence root, never in the repo, because it holds
the real names:

    {"sources":  {"home-shared-tall-0": "RUN:0054", ...},          output name -> dump reference
     "evidence": {"home-shared-tall-*": "Live Home advance ..."},  output name or glob -> note
     "whole":    {"hello": "Outer commentary", ...},               whole attribute values
     "parts":    [["The Real Name", "Fixture Outer Author"], ...]} substrings, in order

Only the text, content-desc and hint attributes change: whole values first, then substrings,
then built-in patterns for clocks, battery, wifi and notification labels. The tree, geometry and
every other attribute stay as captured. Each output gets a manifest entry with sha256,
source_sha256, synthetic_variant false, anonymized true and its evidence note. Afterwards the
script fails if any original value from the mapping, or any --forbid word, remains in an output.
--review prints every distinct text value left in the outputs so a person can read them all.
"""

import argparse
import fnmatch
import hashlib
import json
import re
import sys
from pathlib import Path

from lxml import etree

import evidence
import paths

ATTRIBUTES = ("text", "content-desc", "hint")
PATTERNS = [
    (re.compile(r"^\d{1,2}:\d{2}( PM| AM)?$"), lambda m: "12:00" + (m.group(1) or "")),
    (re.compile(r"^\d{1,3}%$"), lambda m: "100%"),
    (
        re.compile(r"^Battery charging, \d+ percent\.$"),
        lambda m: "Battery charging, 100 percent.",
    ),
    (re.compile(r"^Wifi \w+ bars\.$"), lambda m: "Wifi two bars."),
    (re.compile(r"^\w+ notification: .+$"), lambda m: "Fixture notification"),
]


def anonymize(value, mapping):
    value = mapping["whole"].get(value, value)
    for old, new in mapping["parts"]:
        value = value.replace(old, new)
    for pattern, replacement in PATTERNS:
        value = pattern.sub(replacement, value)
    return value


def rewrite(raw, mapping):
    root = etree.fromstring(raw)
    for node in root.iter("node"):
        for attribute in ATTRIBUTES:
            if node.get(attribute):
                node.set(attribute, anonymize(node.get(attribute), mapping))
    return etree.tostring(root, xml_declaration=True, encoding="utf-8") + b"\n"


def note(name, notes):
    matches = [text for key, text in notes.items() if key == name or fnmatch.fnmatchcase(name, key)]
    if len(matches) != 1:
        raise SystemExit(f"{name}: {len(matches)} evidence notes match; give exactly one")
    return matches[0]


def leaks(data, mapping, forbid):
    """Original values still present: whole values exactly, substrings and forbidden words anywhere."""
    whole = set(mapping["whole"]) - set(mapping["whole"].values())
    words = [old for old, _ in mapping["parts"]] + forbid
    found = set()
    for node in etree.fromstring(data).iter("node"):
        for value in node.attrib.values():
            found.update(v for v in [value] if v in whole)
            found.update(word for word in words if word.lower() in value.lower())
    return found


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--mapping", required=True, type=Path, help="local JSON mapping (see above)"
    )
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument(
        "--checkout",
        type=Path,
        help="worktree whose tests/unit/social_media/<platform>/fixtures/ to write",
    )
    target.add_argument("--fixtures", type=Path, help="write into this fixtures directory instead")
    parser.add_argument("--platform", default="facebook")
    parser.add_argument(
        "--forbid",
        action="append",
        default=[],
        metavar="WORD",
        help="fail if WORD remains (repeatable)",
    )
    parser.add_argument(
        "--review",
        action="store_true",
        help="print every distinct text value left in the outputs",
    )
    parser.add_argument(
        "--allow-primary",
        action="store_true",
        help="allow writing into the primary checkout",
    )
    args = parser.parse_args()
    out = (
        (args.fixtures or args.checkout / "tests/unit/social_media" / args.platform / "fixtures")
        .expanduser()
        .resolve()
    )
    if (
        not args.allow_primary
        and out.is_relative_to(paths.main_checkout())
        and not out.is_relative_to(paths.main_checkout() / ".claude")
    ):
        raise SystemExit(
            f"Refusing to write fixtures into the primary checkout ({out}); use a worktree"
        )
    mapping = {
        "whole": {},
        "parts": [],
        "evidence": {},
        **json.loads(args.mapping.read_text(encoding="utf-8")),
    }
    manifest_path = out / "manifest.json"
    manifest = (
        json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest_path.exists()
        else {"files": {}}
    )
    failed = False
    remaining = {}
    for name, ref in mapping["sources"].items():
        raw = evidence.dump(ref).read_bytes()
        data = rewrite(raw, mapping)
        (out / f"{name}.xml").write_bytes(data)
        manifest["files"][f"{name}.xml"] = {
            "sha256": hashlib.sha256(data).hexdigest(),
            "source_sha256": hashlib.sha256(raw).hexdigest(),
            "synthetic_variant": False,
            "anonymized": True,
            "evidence": note(name, mapping["evidence"]),
        }
        left = leaks(data, mapping, args.forbid)
        if left:
            failed = True
            print(f"LEAK {name}.xml still contains {sorted(left)}")
        for node in etree.fromstring(data).iter("node"):
            for attribute in ATTRIBUTES:
                if node.get(attribute):
                    remaining.setdefault(node.get(attribute), set()).add(name)
        print(f"wrote {out / name}.xml sha256 {manifest['files'][f'{name}.xml']['sha256'][:12]}")
    manifest_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    if args.review:
        for value in sorted(remaining):
            print(f"{value!r}  ({len(remaining[value])} files)")
    print(
        "FAILED: original values remain; extend the mapping"
        if failed
        else f"OK: {len(mapping['sources'])} fixtures, no mapped or forbidden value remains"
    )
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
