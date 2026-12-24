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
    parser.add_argument("--expect-retention-collisions", action="store_true",
                        help="Verify the previously observed 84 RFS and one CNE duplicate recipes")
    parser.add_argument("--expect-mapper-failure", action="store_true",
                        help="Verify only the previously observed mapper VINTF duplicate remains")
    args = parser.parse_args()
    policy = json.loads(Path(__file__).with_name("runtime-retention.json").read_text())
    duplicates = duplicate_recipes(args.installs)
    rfs = {p: rules for p, rules in duplicates.items()
           if p.startswith("rfs/") and p in policy["symlinks"]}
    cne_path = "app/CneApp/lib/arm64/libvndfwk_detect_jni.qti_vendor.so"
    cne_rules = duplicates.get(cne_path, [])
    stock_target = policy["symlinks"][cne_path]
    # Only classify the CNE collision as understood if both recipes contain
    # the exact stock absolute link target, not merely the destination.
    cne_matches_stock = len(cne_rules) == 2 and all(
        re.search(r"(?<![\w./-])" + re.escape(stock_target) + r"(?![\w./-])",
                  "\n".join(rule["recipe"])) for rule in cne_rules)
    known_cne = {cne_path: cne_rules} if cne_matches_stock else {}
    other = {p: rules for p, rules in duplicates.items() if p not in rfs and p not in known_cne}
    observed = "rfs/mdm/tn/shared" in rfs
    report = {"status": "generated-rule-audit-not-complete-runtime-validation",
              "rfs_duplicate_count": len(rfs), "other_duplicate_count": len(other),
              "known_previous_failure_reproduced": observed,
              "cne_duplicate_stock_target_matches": cne_matches_stock,
              "rfs_duplicates": rfs, "cne_duplicates": cne_rules, "other_duplicates": other}
    args.out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print("RFS duplicate recipe destinations:", len(rfs))
    print("CNE duplicate recipe destinations matching stock:", len(known_cne))
    print("Other duplicate recipe destinations:", len(other))
    if cne_rules:
        print("CNE recipes:")
        for rule in cne_rules:
            print(rule["line"], rule["rule"])
            print("\n".join(rule["recipe"]))
    for name, rules in sorted(other.items()):
        print(name, "lines:", ", ".join(str(item["line"]) for item in rules))
    print("Report:", args.out)
    if args.expect_mapper_failure:
        mapper_path = "etc/vintf/manifest/mapper.qti.xml"
        if set(duplicates) != {mapper_path} or len(duplicates[mapper_path]) != 2:
            sys.exit("Mapper duplicate was not the sole identified collision; review report before rebuilding.")
        for rule in duplicates[mapper_path]:
            print(rule["line"], rule["rule"])
            print("\n".join(rule["recipe"]))
        print("Verified previous graph has only the known mapper VINTF destination collision.")
        return
    if args.expect_retention_collisions:
        expected_rfs = {p for p in policy["symlinks"] if p.startswith("rfs/")}
        if set(rfs) != expected_rfs or len(expected_rfs) != 84 or not cne_matches_stock:
            sys.exit("Previous collision inventory or stock CNE target differs; inspect the report before rebuilding.")
    elif args.expect_rfs_failure and not observed:
        sys.exit("Known Kati duplicate was not identified; inspect the generated rules before rebuilding.")
    elif not args.expect_rfs_failure and duplicates:
        sys.exit("Duplicate install recipes detected in new build graph.")
    if other:
        sys.exit("Other duplicate install recipes detected; review report before rebuilding.")

if __name__ == "__main__":
    main()
