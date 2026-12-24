#!/usr/bin/env python3
"""Inspect generated Soong Make install recipes for duplicate vendor destinations."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import sys

def duplicate_recipes(path):
    # Kati's duplicate-target diagnostic refers to a concrete file rule in
    # installs-*.mk. Distinguish repeated prerequisite-only rules from recipes.
    target_rule = re.compile(r"^([^\s:]+/target/product/NX809J/vendor/([^\s:]+)):(?![=])(?:\s|$)")
    records = defaultdict(list)
    pending = None
    continuation = False
    with path.open(errors="replace") as stream:
        for lineno, line in enumerate(stream, 1):
            match = target_rule.match(line)
            if match:
                pending = {"line": lineno, "rule": line.rstrip(), "recipe": []}
                records[match.group(2)].append(pending)
                continuation = line.rstrip().endswith("\\")
                if ";" in line:
                    pending["recipe"].append(line.split(";", 1)[1].strip())
                continue
            if pending is None:
                continue
            if continuation:
                pending["rule"] += "\n" + line.rstrip()
                continuation = line.rstrip().endswith("\\")
            elif line.startswith("\t"):
                pending["recipe"].append(line.rstrip())
            elif line.strip() and not line.startswith("#"):
                pending = None
    return {name: [item for item in rules if item["recipe"]]
            for name, rules in records.items() if sum(bool(item["recipe"]) for item in rules) > 1}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installs", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--expect-rfs-failure", action="store_true")
    args = parser.parse_args()
    policy = json.loads(Path(__file__).with_name("runtime-retention.json").read_text())
    duplicates = duplicate_recipes(args.installs)
    rfs = {p: rules for p, rules in duplicates.items()
           if p.startswith("rfs/") and p in policy["symlinks"]}
    other = {p: rules for p, rules in duplicates.items() if p not in rfs}
    observed = "rfs/mdm/tn/shared" in rfs
    report = {"status": "generated-rule-audit-not-complete-runtime-validation",
              "rfs_duplicate_count": len(rfs), "other_duplicate_count": len(other),
              "known_previous_failure_reproduced": observed,
              "rfs_duplicates": rfs, "other_duplicates": other}
    args.out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print("RFS duplicate recipe destinations:", len(rfs))
    print("Other duplicate recipe destinations:", len(other))
    for name, rules in sorted(other.items()):
        print(name, "lines:", ", ".join(str(item["line"]) for item in rules))
    print("Report:", args.out)
    if args.expect_rfs_failure and not observed:
        sys.exit("Known Kati duplicate was not identified; inspect the generated rules before rebuilding.")
    if other:
        sys.exit("Other duplicate install recipes detected; review report before rebuilding.")

if __name__ == "__main__":
    main()
