#!/usr/bin/env python3
"""Read-only retained runtime audit, including rechecking an existing vendor build."""
from pathlib import Path
import argparse, hashlib, json, os, re, sys
import xml.etree.ElementTree as ET
from mapper_vintf import native_mapper_signature
from bt_config_policy import verify_installed as verify_bt_installed, verify_source as verify_bt_source

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--work", type=Path, required=True)
parser.add_argument("--product", type=Path, required=True)
parser.add_argument("--out", type=Path)
parser.add_argument("--expected-image-sha256")
parser.add_argument("--image-root", type=Path, help="Read-only extracted final vendor image (content parity only)")
args = parser.parse_args()
work, product = args.work.resolve(), args.product.resolve()
inventory = json.loads((work / "inventory.json").read_text())
candidate = work / "source-root/vendor/nubia/NX809J"
contract = json.loads((candidate / "native-display-v5.json").read_text())
dump = Path(inventory["raw_dump_path"]) / "vendor"
stage = product / "vendor"
image = product / "vendor.img"
out = args.out.resolve() if args.out else work / "installed-audit"
out.mkdir(exist_ok=True)

def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

if not image.is_file() or image.is_symlink() or not stage.is_dir():
    sys.exit("Missing regular vendor image or vendor stage")
image_digest = sha(image)
if args.expected_image_sha256 and image_digest != args.expected_image_sha256:
    sys.exit("Vendor image changed since reviewed build")
if inventory.get("status") != "generated-candidate-needs-build-and-runtime-review":
    sys.exit("Unverified extraction inventory")
for name, expected in inventory["generated_makefiles"].items():
    if sha(candidate / name) != expected:
        sys.exit("Generated makefile changed: " + name)
verify_bt_source(Path.cwd(), inventory["source_bt_config_providers"],
                 inventory["runtime_retention"]["configs"], candidate)

def paths(root):
    found, links = set(), {}
    for base, dirs, files in os.walk(root, followlinks=False):
        for name in dirs + files:
            p = Path(base) / name
            rel = str(p.relative_to(root))
            if p.is_symlink():
                links[rel] = os.readlink(p)
                found.add(rel)
            elif p.is_file():
                found.add(rel)
    return found, links

def describe(rel):
    s, b = dump / rel, stage / rel
    def digest(p):
        return sha(p) if p.is_file() and not p.is_symlink() else None
    stock, built = digest(s), digest(b)
    return {"stock_sha256": stock, "installed_sha256": built,
            "stock_match": bool(stock and built and stock == built)}

stock, sl = paths(dump)
installed, il = paths(stage)
missing = sorted(stock - installed)
extra = sorted(installed - stock)
link_missing = sorted(set(sl) - set(il))
link_changed = sorted(p for p in sl.keys() & il.keys() if sl[p] != il[p])
(out / "missing-stock-paths.txt").write_text("".join(p + "\n" for p in missing))
(out / "extra-installed-paths.txt").write_text("".join(p + "\n" for p in extra))
(out / "missing-stock-symlinks.txt").write_text("".join(f"{p}\t{sl[p]}\n" for p in link_missing))
(out / "changed-stock-symlinks.txt").write_text("".join(f"{p}\t{sl[p]}\t{il[p]}\n" for p in link_changed))

v5 = {}
for rel, expected in contract["files"].items():
    p = stage / rel
    actual = sha(p) if p.is_file() and not p.is_symlink() else None
    v5[rel] = {"expected": expected["sha256"], "installed": actual, "matches": actual == expected["sha256"]}
review = [
    "lib64/libtensorflowlite_gpu_jni.so",
    "lib64/libmodem_device_ids_bindgen.dylib.so",
    "lib64/android.hardware.usb-V3-ndk.so",
    "etc/qspa_application_packages.xml",
    "bin/hw/vendor.qti.hardware.display.allocator-service",
    "bin/hw/vendor.qti.hardware.display.demura-service",
    "lib64/vendor.qti.hardware.display.snapalloc-impl.so",
    "lib64/hw/mapper.qti.so",
    "etc/vintf/manifest/mapper.qti.xml",
]
retention = inventory["runtime_retention"]
retention_failures = []
bt_result = verify_bt_installed(Path.cwd(), product, work, inventory["source_bt_config_providers"])
(out / "bluetooth-config-audit.json").write_text(json.dumps(bt_result, indent=2, sort_keys=True) + "\n")
retention_failures.extend("bluetooth:" + rel for rel in bt_result["failures"])
print("Bluetooth source config audit:", out / "bluetooth-config-audit.json")
mapper = "etc/vintf/manifest/mapper.qti.xml"
mapper_result = {"stock_sha256": retention["configs"][mapper],
                 "installed_sha256": describe(mapper)["installed_sha256"],
                 "provider": inventory["source_mapper_vintf_provider"],
                 "declaration_matches": False}

try:
    if (mapper_result["installed_sha256"] is not None
            and sha(dump / mapper) == mapper_result["stock_sha256"]
            and native_mapper_signature(dump / mapper) == native_mapper_signature(stage / mapper)):
        mapper_result["declaration_matches"] = True
except (ValueError, ET.ParseError, OSError) as exc:
    mapper_result["error"] = str(exc)
for rel, expected in retention["configs"].items():
    if rel == mapper:
        if not mapper_result["declaration_matches"]:
            retention_failures.append("vintf_fragment:" + rel)
        if not describe("lib64/hw/mapper.qti.so")["stock_match"]:
            retention_failures.append("mapper:stock-binary-parity")
    elif rel in inventory["source_bt_config_providers"] and inventory["source_bt_config_providers"][rel]["policy"] == "rr-generated-schema-validate-stock-json":
        # Only the two source schema binaries may differ from stock, and
        # verify_bt_installed must have validated the actual installed schema.
        if not bt_result["files"].get(rel, {}).get("validated"):
            retention_failures.append("schema:" + rel)
    elif describe(rel)["installed_sha256"] != expected:
        retention_failures.append("config:" + rel)
for rel, target in retention["symlinks"].items():
    if il.get(rel) != target:
        retention_failures.append("symlink:" + rel)
for rel in retention["extract_utils_libraries"]:
    if describe(rel)["installed_sha256"] != inventory["present"]["vendor/" + rel]["sha256"]:
        retention_failures.append("library:" + rel)
cne_source = describe("lib64/libvndfwk_detect_jni.qti.so")
if (cne_source["installed_sha256"] is None or cne_source["stock_sha256"] !=
        inventory["source_runtime_replacements"]["vendor/lib64/libvndfwk_detect_jni.qti.so"]["sha256"]):
    retention_failures.append("source-runtime:lib64/libvndfwk_detect_jni.qti.so")
# An extracted final filesystem can be compared to staging without assuming
# metadata/xattr equivalence. Do not follow symlinks in either tree.
final_content = None
if args.image_root:
    image_root = args.image_root.resolve()
    if not image_root.is_dir():
        sys.exit("Missing extracted image root")
    final, fl = paths(image_root)
    common_regular = (installed - il.keys()) & (final - fl.keys())
    changed_files = sorted(rel for rel in common_regular if sha(stage / rel) != sha(image_root / rel))
    changed_links = sorted(p for p in il.keys() & fl.keys() if il[p] != fl[p])
    changed_types = sorted((il.keys() & (final - fl.keys())) | (fl.keys() & (installed - il.keys())))
    final_content = {
        "status": "extracted-filesystem-content-review-only",
        "stage_paths": len(installed), "final_paths": len(final),
        "regular_file_bytes_checked": len(common_regular), "symlinks_checked": len(il.keys() & fl.keys()),
        "missing_final_paths": sorted(installed - final),
        "extra_final_paths": sorted(final - installed),
        "changed_regular_files": changed_files, "changed_symlinks": changed_links,
        "different_file_types": changed_types,
    }
    final_content["stage_content_matches"] = not any(final_content[key] for key in
        ("missing_final_paths", "extra_final_paths", "changed_regular_files",
         "changed_symlinks", "different_file_types"))
    (out / "final-filesystem-content.json").write_text(json.dumps(final_content, indent=2, sort_keys=True) + "\n")
    if not final_content["stage_content_matches"]:
        retention_failures.append("final-filesystem:stage-content-parity")

summary = {
    "source_cne_jni_provider": cne_source,
    "runtime_retention_configs": len(retention["configs"]),
    "runtime_retention_symlinks": len(retention["symlinks"]),
    "runtime_retention_source_rfs_symlinks": len(inventory["source_rfs_symlink_providers"]),
    "runtime_retention_existing_cne_symlink": inventory["source_cne_symlink_provider"],
    "runtime_retention_libraries": len(retention["extract_utils_libraries"]),
    "runtime_retention_failures": retention_failures,
    "mapper_vintf_fragment": mapper_result,
    "bluetooth_config_audit": bt_result,
    "status": "vendor-image-built-staging-review-only-not-flash-ready",
    "image": str(image), "image_size": image.stat().st_size, "image_sha256": image_digest,
    "final_filesystem_content": final_content,
    "v5_installed_contract_matches": all(x["matches"] for x in v5.values()),
    "v5_installed": v5,
    "selected_runtime_files": {rel: describe(rel) for rel in review},
    "stock_paths": len(stock), "installed_paths": len(installed),
    "stock_paths_not_in_stage": len(missing), "extra_stage_paths": len(extra),
    "stock_symlinks": len(sl), "installed_symlinks": len(il),
    "stock_symlink_paths_not_present_as_symlinks": len(link_missing),
    "stock_symlink_targets_changed": len(link_changed),
}
(out / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
print(json.dumps(summary, indent=2, sort_keys=True))
print("Reports:", out)
print("Staging and optional extracted content are not AVB, SELinux metadata, full VINTF, or runtime verification. Do not flash.")
if retention_failures:
    sys.exit("Retained stock runtime stage verification failed; review summary.json")
