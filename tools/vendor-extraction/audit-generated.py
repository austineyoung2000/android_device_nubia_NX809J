#!/usr/bin/env python3
"""Read-only parity review of an isolated NX809J vendor candidate (not a build gate)."""
import argparse
from collections import Counter, defaultdict
import difflib
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

FILES = ("Android.bp", "Android.mk", "BoardConfigVendor.mk", "NX809J-vendor.mk",
         "native-display-v5.mk", "native-display-v5.json")

def require(ok, message):
    if not ok:
        raise RuntimeError(message)

def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def git_text(repo, revision, name):
    return subprocess.check_output(["git", "-C", str(repo), "show", f"{revision}:{name}"],
                                   text=True)

def write_lines(path, lines):
    path.write_text("".join(str(line) + "\n" for line in lines))

def module_blocks(text):
    # Standard extract-utils generated Blueprint format. Not a general BP parser.
    blocks = defaultdict(list)
    anonymous = []
    for m in re.finditer(r"(?m)^([A-Za-z_][A-Za-z_0-9]*)[ \t]*\{[ \t]*\n"
                         r"([\s\S]*?)^}[ \t]*$", text):
        names = re.findall(r'(?m)^    name: "([^"]+)",[ \t]*$', m[2])
        if len(names) == 1:
            blocks[names[0]].append(m[0])
        else:
            anonymous.append(m[0])
    require(blocks, "No named Blueprint modules parsed")
    return blocks, anonymous

def top_properties(block):
    """Compare the top-level generated properties, including nested values."""
    matches = list(re.finditer(r"(?m)^    ([A-Za-z_][A-Za-z_0-9]*):", block))
    return {m[1]: re.sub(r"(?m)//.*$", "", block[m.end():matches[i+1].start() if i+1 < len(matches) else block.rfind("\n}")]).strip()
            for i, m in enumerate(matches)}

def module_changes(oldmods, newmods):
    fields = Counter()
    flags = Counter()
    detail = {}
    for name in sorted(oldmods.keys() & newmods.keys()):
        if len(oldmods[name]) != 1 or len(newmods[name]) != 1:
            continue
        before, after = top_properties(oldmods[name][0]), top_properties(newmods[name][0])
        delta = sorted(k for k in before.keys() | after.keys() if before.get(k) != after.get(k))
        if delta:
            detail[name] = delta
        fields.update(delta)
        for flag in ("prefer", "enabled", "check_elf_files"):
            if flag in delta:
                flags[f"{flag}: {before.get(flag, 'absent')} -> {after.get(flag, 'absent')}"] += 1
    return fields, flags, detail

def copy_rules(text, label):
    result = defaultdict(list)
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        for m in re.finditer(r'([^\s\\:]+):\$\((TARGET_COPY_OUT_VENDOR)\)/([^\s\\:]+)', line):
            path = "vendor/" + m[3]
            result[path].append(f"{label}: {m[1]}")
    return result

def packages(text):
    result = set()
    active = False
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not active:
            match = re.match(r"^PRODUCT_PACKAGES\s*(?:\+=|:=|=)\s*(.*)$", line)
            if not match:
                continue
            line = match[1]
        active = line.endswith("\\")
        result.update(line.rstrip("\\").split())
    return result

def symlinks(root):
    result = {}
    for base, dirs, files in os.walk(root, followlinks=False):
        for entry in dirs + files:
            path = Path(base) / entry
            if path.is_symlink():
                result[str(path.relative_to(root))] = os.readlink(path)
    return result

def category(p):
    return "/".join(p.split("/")[:3])

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", type=Path, required=True, help="RR checkout with production vendor Git history")
    ap.add_argument("--device", type=Path, required=True, help="Experimental device snapshot used for generation")
    ap.add_argument("--work", type=Path, required=True, help="Completed V4 extraction directory")
    ap.add_argument("--baseline", required=True, help="Exact production vendor commit")
    ap.add_argument("--out", type=Path, required=True, help="New external review directory")
    a = ap.parse_args()
    root, work, out = a.root.resolve(), a.work.resolve(), a.out.resolve()
    require(not out.is_relative_to(root) and not out.exists(), "Use a new audit directory outside RR checkout")
    vendor = work / "source-root/vendor/nubia/NX809J"
    repo = root / "vendor/nubia/NX809J"
    inv = json.loads((work / "inventory.json").read_text())
    require(inv["status"] == "generated-candidate-needs-build-and-runtime-review" and
            not inv["missing"] and not inv["direct_copy_missing"] and
            not inv["unresolved_direct_device_paths"], "Extraction V4 has not completed")
    dump = Path(inv["raw_dump_path"])
    require((dump / "vendor").is_dir(), "Raw dump unavailable")
    old = {name: git_text(repo, a.baseline, name) for name in FILES}
    new = {name: (vendor / name).read_text() for name in FILES}
    out.mkdir(parents=True)
    for name in FILES:
        (out / (name + ".diff")).write_text("".join(difflib.unified_diff(
            old[name].splitlines(keepends=True), new[name].splitlines(keepends=True),
            fromfile="production/" + name, tofile="candidate/" + name)))
    mismatches = []
    for name, expected in inv["generated_makefiles"].items():
        if sha(vendor / name) != expected:
            mismatches.append(name)
    for group in ("generated_blob_sha256", "generated_direct_copy_sha256"):
        for name, expected in inv[group].items():
            p = vendor / "proprietary" / name
            if not p.is_file() or p.is_symlink() or sha(p) != expected:
                mismatches.append(name)
    require(not mismatches, "Candidate changed since generation: " + ", ".join(mismatches[:20]))
    direct = inv["generated_direct_copy_sha256"]
    require(all(direct[p] == inv["direct_copy_present"][p]["sha256"] for p in direct),
            "Manual-copy digest mismatch in receipt")
    oldmods, oldanon = module_blocks(old["Android.bp"])
    newmods, newanon = module_blocks(new["Android.bp"])
    removed = sorted(set(oldmods) - set(newmods))
    added = sorted(set(newmods) - set(oldmods))
    changed = sorted(p for p in oldmods.keys() & newmods.keys() if oldmods[p] != newmods[p])
    duplicates = {p: len(b) for p, b in newmods.items() if len(b) > 1}
    write_lines(out / "modules-removed.txt", removed)
    write_lines(out / "modules-added.txt", added)
    write_lines(out / "modules-changed.txt", changed)
    property_changes, flag_changes, detail = module_changes(oldmods, newmods)
    (out / "module-property-changes.json").write_text(json.dumps(detail, indent=2) + "\n")
    (out / "modules-duplicate.json").write_text(json.dumps(duplicates, indent=2) + "\n")
    oldcopy = copy_rules(old["NX809J-vendor.mk"], "production")
    newcopy = copy_rules(new["NX809J-vendor.mk"], "candidate")
    allcopy = defaultdict(list, {k: list(v) for k, v in newcopy.items()})
    for name in ("device.mk", "firmware_pcf.mk"):
        for path, rules in copy_rules((a.device / name).read_text(), name).items():
            allcopy[path].extend(rules)
    conflicts = {p: rules for p, rules in allcopy.items() if len(rules) > 1}
    (out / "literal-copy-conflicts.json").write_text(json.dumps(conflicts, indent=2) + "\n")
    write_lines(out / "copy-targets-removed.txt", sorted(set(oldcopy) - set(newcopy)))
    write_lines(out / "copy-targets-added.txt", sorted(set(newcopy) - set(oldcopy)))
    pkg_removed = sorted(packages(old["NX809J-vendor.mk"]) - packages(new["NX809J-vendor.mk"]))
    pkg_added = sorted(packages(new["NX809J-vendor.mk"]) - packages(old["NX809J-vendor.mk"]))
    write_lines(out / "product-packages-removed.txt", pkg_removed)
    write_lines(out / "product-packages-added.txt", pkg_added)
    reserved = inv["source_built_v5"]
    v5_mods = {Path(p).name.removesuffix(".so") for p in reserved}
    v5_conflicts = sorted(p for p in reserved if
                         (vendor / "proprietary" / p).exists() or
                         (vendor / "proprietary" / p).is_symlink() or p in allcopy)
    v5_prebuilt_names = sorted(v5_mods & set(newmods))
    v5_metadata_same = all(old[name] == new[name] for name in FILES[-2:])
    v5_include = new["NX809J-vendor.mk"].count("vendor/nubia/NX809J/native-display-v5.mk")
    leftovers = sorted(inv["stock_unlisted"])
    counts = Counter(category(p) for p in leftovers)
    stock_links = symlinks(dump)
    candidate_links = symlinks(vendor / "proprietary")
    (out / "stock-symlinks.json").write_text(json.dumps(stock_links, indent=2, sort_keys=True) + "\n")
    (out / "candidate-symlinks.json").write_text(json.dumps(candidate_links, indent=2, sort_keys=True) + "\n")
    # Unlisted means not in inventory, not "missing from final installed vendor".
    # Source modules and image generation may provide many of these paths.
    prefixes = ("vendor/etc/init/", "vendor/etc/vintf/", "vendor/etc/selinux/",
                "vendor/firmware/", "vendor/firmware_mnt/", "vendor/bin/", "vendor/lib64/hw/")
    critical = [p for p in leftovers if p.startswith(prefixes)]
    write_lines(out / "unlisted-runtime-review.txt", critical)
    write_lines(out / "unlisted-stock.txt", leftovers)
    feature = re.compile(r"gameperf|gamecool|gaming|gpp|hwcontrol|trigger|fan|pump|charge|demura|snapalloc|ztedisp|udc|syna", re.I)
    write_lines(out / "hardware-feature-stock-review.txt",
                sorted(p for p in leftovers if feature.search(p)))
    write_lines(out / "hardware-feature-candidate-review.txt",
                sorted(p for p in [*inv["generated_blob_sha256"], *direct] if feature.search(p)))
    board = (a.device / "BoardConfig.mk").read_text()
    policy = [l.strip() for l in board.splitlines() if re.match(r"^\s*TARGET_USES_PREBUILT_VENDOR_SEPOLICY\s*[:?+]?=", l)]
    summary = {
        "baseline": a.baseline, "generated_blobs_verified": len(inv["generated_blob_sha256"]),
        "manual_copy_blobs_verified": len(direct), "named_blueprint_modules_old": len(oldmods),
        "named_blueprint_modules_new": len(newmods), "modules_removed": removed,
        "modules_added_count": len(added), "modules_changed_count": len(changed),
        "module_property_change_counts": property_changes.most_common(),
        "module_flag_transitions": dict(flag_changes),
        "preserved_build_selections": inv.get("preserved_build_selections"),
        "source_interface_replacements": inv.get("source_interface_replacements", {}),
        "source_config_replacements": inv.get("source_config_replacements", {}),
        "modem_bindgen_literal_copy": allcopy.get("vendor/lib64/libmodem_device_ids_bindgen.dylib.so", []),
        "modem_bindgen_module_candidates": sorted(p for p in newmods if "modem_device_ids_bindgen" in p),
        "anonymous_blueprint_blocks_changed": oldanon != newanon,
        "duplicate_blueprint_module_names": duplicates, "literal_copy_conflicts": conflicts,
        "copy_targets_removed_count": len(set(oldcopy) - set(newcopy)),
        "copy_targets_added_count": len(set(newcopy) - set(oldcopy)),
        "packages_removed": pkg_removed, "packages_added_count": len(pkg_added),
        "v5_metadata_matches_production": v5_metadata_same, "v5_inherit_count": v5_include,
        "v5_literal_path_conflicts": v5_conflicts, "v5_named_prebuilt_conflicts": v5_prebuilt_names,
        "stock_unlisted_count": len(leftovers), "unlisted_top_categories": counts.most_common(18),
        "stock_symlink_count": len(stock_links), "candidate_tree_symlink_count": len(candidate_links),
        "unlisted_runtime_review_count": len(critical), "board_prebuilt_policy": policy,
        "unlisted_display_init_vintf": [p for p in leftovers if p.startswith(
            ("vendor/etc/display/", "vendor/etc/init/", "vendor/etc/vintf/"))],
        "stock_symlinks_by_directory": Counter(category(p) for p in stock_links).most_common(20),
        "stock_display_files_review": {
            p: {"stock_present": (dump / p).is_file(), "candidate_present": (vendor / "proprietary" / p).is_file()}
            for p in ("vendor/bin/hw/vendor.qti.hardware.display.allocator-service",
                      "vendor/bin/hw/vendor.qti.hardware.display.demura-service",
                      "vendor/lib64/vendor.qti.hardware.display.snapalloc-impl.so",
                      "vendor/etc/vintf/manifest/mapper.qti.xml",
                      "vendor/lib64/libmodem_device_ids_bindgen.dylib.so")
        },
        "status": "static-review-only-not-build-or-runtime-validated",
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
    print(json.dumps(summary, indent=2, sort_keys=True))
    print("Detailed review:", out)
    print("No source checkout, firmware image, or device modified.")

if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.CalledProcessError) as e:
        sys.exit("STOP: " + str(e))
