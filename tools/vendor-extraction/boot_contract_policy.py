#!/usr/bin/env python3
"""NX809J-only experimental vendor filesystem contract, fail closed."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys
import tempfile
import xml.etree.ElementTree as ET

MOUNT_DIRS = ("firmware_mnt", "bt_firmware", "soccp_firmware", "dsp", "vm-system")
QSPA_LIB = "lib64/vendor.qti.hardware.qspa-V1-ndk.so"
QSPA_LIB_SHA = "a80a0e542534665eb9b754176d6268f812cd0eab4e93c01efbac68ec5f08d336"
QSPA = ("bin/vendor.qti.qspa-service", "etc/init/vendor.qti.qspa-service.rc",
        "etc/init/qspa_vendor.rc", "etc/vintf/manifest/vendor.qti.qspa-service.xml", QSPA_LIB)
CONFIG = "etc/qspa_application_packages.xml"
VERSIONS = ("etc/selinux/plat_sepolicy_vers.txt", "etc/selinux/genfs_labels_version.txt")
MODULE = "nx809j_stock_qspa_vintf"
ANCHOR = '\tcase "vendor":\n\t\tfsProps.Gen_aconfig_flags_pb = proptools.BoolPtr(true)'


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def regular(root, rel):
    p = root / rel
    require(p.is_file() and not p.is_symlink() and p.resolve() == root.resolve() / rel,
            "Missing or non-regular stock contract file: " + str(p))
    return p


def patch_fsgen(text):
    require(text.count(ANCHOR) == 1, "Unexpected Soong vendor filesystem creator")
    require(text.index("func partitionSpecificFsProps(") < text.index(ANCHOR),
            "Vendor filesystem anchor outside expected function")
    require("NX809J stock firmware mount directories" not in text, "Already patched")
    return text.replace(ANCHOR, ANCHOR.split("\n")[0] + """
		// NX809J stock firmware mount directories (experimental probe only).
		if ctx.Config().DeviceName() == "NX809J" {
			fsProps.Dirs.AppendSimpleValue([]string{
				"firmware_mnt", "bt_firmware", "soccp_firmware", "dsp", "vm-system",
			})
		}
""" + ANCHOR.split("\n")[1])


def qspa_receipt(stock):
    paths = {rel: regular(stock, rel) for rel in QSPA}
    data = paths[QSPA[0]].read_bytes()
    require(data[:6] == b"\x7fELF\x02\x01" and data[18:20] == b"\xb7\x00",
            "QSPA service is not a little-endian AArch64 ELF")
    library = paths[QSPA_LIB]
    with library.open("rb") as f:
        header = f.read(20)
    require(header[:6] == b"\x7fELF\x02\x01" and header[16:20] == b"\x03\x00\xb7\x00",
            "QSPA AIDL dependency is not a little-endian AArch64 shared object")
    require(sha(library) == QSPA_LIB_SHA, "QSPA AIDL dependency differs from the audited 11.5.6 stock hash")
    require(re.search(r"(?m)^service\s+vendor\.qspa-service\s+/vendor/bin/vendor\.qti\.qspa-service(?:\s|$)",
                      paths[QSPA[1]].read_text()), "Unexpected QSPA service init declaration")
    manifest = ET.parse(paths[QSPA[3]]).getroot()
    require(manifest.tag == "manifest" and manifest.findall("hal"), "Invalid QSPA VINTF fragment")
    return {rel: sha(p) for rel, p in paths.items()}


def generate_qspa(stage, stock, receipt):
    require(qspa_receipt(stock) == receipt, "Stock QSPA receipt mismatch")
    mk, bp = stage / "NX809J-vendor.mk", stage / "Android.bp"
    text = mk.read_text() + bp.read_text()
    require(not any(rel in text for rel in QSPA) and MODULE not in text,
            "Potential duplicate QSPA provider; review source rules")
    for rel in QSPA:
        dst = stage / "stock-runtime" / rel
        require(not dst.exists() and not dst.is_symlink(), "Duplicate stock QSPA path: " + rel)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(regular(stock, rel), dst)
    with mk.open("a") as f:
        f.write("\n# Pinned NX809J stock QSPA runtime service and init files.\n")
        for rel in (*QSPA[:3], QSPA_LIB):
            f.write("PRODUCT_COPY_FILES += vendor/nubia/NX809J/stock-runtime/" + rel
                    + ":$(TARGET_COPY_OUT_VENDOR)/" + rel + "\n")
        f.write("PRODUCT_PACKAGES += " + MODULE + "\n")
    with bp.open("a") as f:
        f.write('\n// Stock QSPA HAL declaration, native VINTF install rule.\n'
                'vintf_fragment {\n    name: "' + MODULE + '",\n'
                '    src: "stock-runtime/' + QSPA[3] + '",\n    vendor: true,\n}\n')


def verify_generated(work):
    report = json.loads((work / "inventory.json").read_text())
    receipt = report.get("boot_contract_qspa")
    require(receipt is not None, "Fresh QSPA-aware extraction required")
    stock = Path(report["raw_dump_path"]) / "vendor"
    require(qspa_receipt(stock) == receipt, "Stock QSPA receipt mismatch")
    root = work / "source-root/vendor/nubia/NX809J"
    for rel, digest in receipt.items():
        require(sha(regular(root / "stock-runtime", rel)) == digest, "Generated QSPA mismatch: " + rel)


def stock_contract(root, inventory):
    for rel in MOUNT_DIRS:
        require(inventory.get(rel, {}).get("type") == stat.S_IFDIR,
                "Missing real mount directory: " + rel)
    receipt = qspa_receipt(root)
    receipt[CONFIG] = sha(regular(root, CONFIG))
    for rel in VERSIONS:
        require(regular(root, rel).read_text().strip() == "202504",
                "Stock vendor policy version mismatch: " + rel)
    return receipt


def contract_differences(stock, candidate, pins):
    """Review common filesystem metadata, missing contract nodes and V5 hashes."""
    errors = []
    for rel in MOUNT_DIRS:
        if candidate.get(rel, {}).get("type") != stat.S_IFDIR:
            errors.append("missing mount directory: " + rel)
    for rel in QSPA + (CONFIG,) + VERSIONS:
        if stock.get(rel, {}).get("sha256") != candidate.get(rel, {}).get("sha256"):
            errors.append("stock runtime/policy file differs: " + rel)
    for rel, expected in pins.items():
        if candidate.get(rel, {}).get("sha256") != expected:
            errors.append("V5 digest differs: " + rel)
    for rel in sorted(stock.keys() & candidate.keys()):
        a, b = stock[rel], candidate[rel]
        fields = [key for key in ("type", "uid", "gid") if a.get(key) != b.get(key)]
        ax, bx = dict(a.get("xattrs", ())), dict(b.get("xattrs", ()))
        for key in ("security.selinux", "security.capability"):
            if ax.get(key) != bx.get(key):
                fields.append(key)
        if fields:
            errors.append(rel + ": " + ", ".join(fields))
    for rel in sorted(stock):
        if rel.startswith("etc/selinux/") and stock[rel].get("sha256") is not None:
            if candidate.get(rel, {}).get("sha256") != stock[rel]["sha256"]:
                errors.append("stock policy file differs: " + rel)
    return errors


def effective_lines(path):
    return [" ".join(line.split("#", 1)[0].split()) for line in path.read_text().splitlines()
            if line.split("#", 1)[0].strip()]


def runtime_config_differences(a, b):
    errors = []
    # Treat different comments/spacing as equivalent, retain active mount and ueventd rules.
    fstab = "etc/fstab.qcom"
    if effective_lines(regular(a, fstab)) != effective_lines(regular(b, fstab)):
        errors.append("Effective fstab rules differ")
    ueventd = "etc/ueventd.rc"
    for root in (a, b):
        require(regular(root, ueventd).is_file(), "Missing ueventd rules")
    # Stock names the actual UFS BSG node, not "rpmb" in the active rule.
    rpmb = lambda root: [line for line in effective_lines(root / ueventd)
                         if line.split()[0] == "/dev/0:0:0:49476"]
    if not rpmb(a) or rpmb(a) != rpmb(b):
        errors.append("RPMB permissions differ or missing")
    for rel in ("etc/init/qseecomd.rc",
                "etc/init/android.hardware.security.onekeymint-service-qti.rc",
                "etc/init/android.hardware.gatekeeper-service-qti.rc"):
        if effective_lines(regular(a, rel)) != effective_lines(regular(b, rel)):
            errors.append("Secure-service init rules differ: " + rel)
    return errors


def audit(stock, candidate):
    helper = Path(__file__).resolve().parents[2] / "patches/rr-sm8850-experimental/native-display-v5.py"
    spec = importlib.util.spec_from_file_location("v5", helper)
    v5 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(v5)
    require(sha(stock) == v5.NEW_VENDOR["sha256"], "Stock input digest differs")
    temp = Path(tempfile.mkdtemp(prefix="nx809j-contract-", dir="/var/tmp"))
    try:
        with v5.mounted(stock, temp/"stock") as a, v5.mounted(candidate, temp/"candidate") as b:
            before, after = v5.inventory(a), v5.inventory(b)
            stock_contract(a, before)
            errors = contract_differences(before, after, v5.PINS)
            errors.extend(runtime_config_differences(a, b))
            result = {"status": "blocked" if errors else "static-contract-only-not-boot-verified",
                      "candidate_sha256": sha(candidate), "errors": errors,
                      "stock_paths_missing": sorted(before.keys()-after.keys()),
                      "candidate_only_paths": sorted(after.keys()-before.keys())}
            print(json.dumps(result, indent=2), flush=True)
            return 1 if errors else 0
    finally:
        if any(os.path.ismount(temp / name) for name in ("stock", "candidate")):
            print("Mount remains active; inspect before cleanup: " + str(temp), file=sys.stderr)
        else:
            shutil.rmtree(temp)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    patch = sub.add_parser("fsgen")
    patch.add_argument("source", type=Path)
    patch.add_argument("output", type=Path)
    verify = sub.add_parser("verify")
    verify.add_argument("work", type=Path)
    check = sub.add_parser("audit")
    check.add_argument("stock", type=Path)
    check.add_argument("candidate", type=Path)
    a = p.parse_args()
    if a.command == "fsgen":
        a.output.write_text(patch_fsgen(a.source.read_text()))
    elif a.command == "verify":
        verify_generated(a.work)
    else:
        return audit(a.stock, a.candidate)
    return 0

if __name__ == "__main__":
    sys.exit(main())
