#!/usr/bin/env python3
"""Compare literal NX809J vendor copy destinations with explicit/checked Soong install ownership."""
import argparse
from collections import defaultdict
import importlib.util
import json
from pathlib import Path
import re
import sys
from bt_config_policy import PROVIDERS, BASE

spec = importlib.util.spec_from_file_location("audit_install_owners", Path(__file__).with_name("audit-install-owners.py"))
install = importlib.util.module_from_spec(spec)
spec.loader.exec_module(install)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--work", type=Path, required=True)
    p.add_argument("--installs", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--expect-bluetooth-collisions", action="store_true")
    mode.add_argument("--require-retained-providers", action="store_true")
    args = p.parse_args()
    candidate = args.work / "source-root/vendor/nubia/NX809J"
    copies = defaultdict(list)
    pattern = re.compile(r'([^\s:\\]+):(?:\$\(TARGET_COPY_OUT_VENDOR\)|vendor)/([^\s:\\]+)')
    for file in (candidate / "NX809J-vendor.mk", Path("device/nubia/NX809J/device.mk"),
                 Path("device/nubia/NX809J/firmware_pcf.mk")):
        for n, line in enumerate(file.read_text().splitlines(), 1):
            for src, dst in pattern.findall(line.split("#", 1)[0]):
                copies[dst].append({"source": src, "file": str(file), "line": n})
    owners = install.install_recipes(args.installs)
    collisions = {dst: {"copies": refs, "soong": owners[dst]}
                  for dst, refs in copies.items() if dst in owners}
    duplicates = {dst: rules for dst, rules in owners.items() if len(rules) > 1}
    report = {"status": "static-literal-copy-audit", "collisions": collisions,
              "other_soong_duplicates": duplicates}
    if args.require_retained_providers:
        mapper = "etc/vintf/manifest/mapper.qti.xml"
        cne = "app/CneApp/lib/arm64/libvndfwk_detect_jni.qti_vendor.so"
        expected = set(PROVIDERS) | {mapper, cne}
        report["retained_provider_rules"] = {path: owners.get(path, []) for path in sorted(expected)}
        errors = []
        for path in sorted(expected):
            rules = owners.get(path, [])
            if len(rules) != 1:
                errors.append(path + ": expected one install recipe")
                continue
            rule = rules[0]
            if path in PROVIDERS:
                module_path = "/" + BASE.as_posix() + "/" + PROVIDERS[path]["module"] + "/"
                if module_path not in rule["rule"]:
                    errors.append(path + ": unexpected Bluetooth module owner")
            elif path == mapper:
                if (rule["kind"] != "checked-vintf-copy-macro" or
                        "vendor/nubia/NX809J/stock-runtime/" + mapper not in rule.get("source", "")):
                    errors.append(path + ": expected checked copy of stock mapper fragment")
            else:
                target = "/vendor/lib64/libvndfwk_detect_jni.qti_vendor.so"
                if not re.search(r"(?<![\w./-])" + re.escape(target) + r"(?![\w./-])",
                                 "\n".join(rule["recipe"])):
                    errors.append(path + ": CNE symlink target differs from stock")
        report["retained_provider_errors"] = errors
    args.out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print("Literal copy/Soong overlap destinations:", len(collisions))
    for name, record in sorted(collisions.items()):
        print(name, "Soong rules:", ", ".join(str(x["line"]) for x in record["soong"]))
    print("Duplicate Soong recipe destinations:", len(duplicates))
    print("Report:", args.out)
    if duplicates:
        sys.exit("Duplicate Soong owners remain; inspect report.")
    if args.require_retained_providers:
        for error in report["retained_provider_errors"]:
            print(error)
        if report["retained_provider_errors"]:
            sys.exit("Retained provider recipes differ; inspect report before building.")
        print("Verified exactly one recipe for each of the seven missing stock paths.")
    if args.expect_bluetooth_collisions:
        if set(collisions) != set(PROVIDERS):
            sys.exit("Previous graph differs from the five reviewed Bluetooth overlaps.")
        for dst, record in collisions.items():
            module_path = "/" + BASE.as_posix() + "/" + PROVIDERS[dst]["module"] + "/"
            if (len(record["copies"]) != 1 or len(record["soong"]) != 1 or
                    record["copies"][0]["source"] != "vendor/nubia/NX809J/stock-runtime/" + dst or
                    module_path not in record["soong"][0]["rule"]):
                sys.exit("Unexpected overlapping owner for " + dst)
        print("Verified all five previously reviewed Bluetooth overlaps.")
    elif collisions:
        sys.exit("Unresolved vendor copy/Soong overlaps; inspect report.")
    else:
        print("No literal copy/Soong overlaps in the scanned graph.")

if __name__ == "__main__":
    main()

