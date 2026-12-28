#!/usr/bin/env python3
"""Offline comparison of the pinned 11.5.9 stock and RR/vendor images.
Reads existing firmware only. No devices, mounts, flashing or source writes.
"""
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

BASE = Path.home() / "Desktop/RM 11 PR0"
HOST = Path.home() / "android/ressurected/out/host/linux-x86/bin"
STOCK_SHA = "f3429fea93381b5cf09d97b0e3682aed3f4b999203e5315baf7cac5900509013"
HYBRID_SHA = "bc9afa4c5f3fdb22b9ed84c5db2030a2f59f1fb1da83eeb037de9cbbc554c164"
V1156_SHA = "cbffe84c5e349c48dcec5d2ccb2c93de217bf368fbb722f0fd5b9ce8afcd3016"
# Only these differences are authorized by the already-reviewed hybrid recipe.
DISPLAY = set("""lib64/libsdmcore.so lib64/libsdmclient.so lib64/libsdmdal.so
lib64/libsdmutils.so lib64/libdrmutils.so lib64/libsdedrm.so
lib64/libgpu_tonemapper.so bin/hw/vendor.qti.hardware.display.composer-service
etc/display/sdm_display_resolution_extn.xml""".split())
INTEREST = re.compile(r"charg|batt|health|thermal|pmic|glink|ucsi|usb|\bpd\b|pps|adsp|dsp|power.?supply", re.I)
PROPERTY = re.compile(r"charg|batt|health|thermal|pmic|usb|pps|adsp", re.I)
PROPS = ("build.prop", "etc/build.prop", "default.prop", "etc/default.prop")

def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()

def inventory(root):
    result = {}
    for p in sorted(root.rglob("*")):
        name = p.relative_to(root).as_posix()
        if p.is_symlink():
            result[name] = "link:" + os.readlink(p)
        elif p.is_file():
            result[name] = "sha256:" + sha(p)
    return result

def changed(a, b):
    return {k for k in set(a) | set(b) if a.get(k) != b.get(k)}

def capture(image, expected, label, work):
    if not image.is_file() or image.is_symlink() or sha(image) != expected:
        raise ValueError("Missing or wrong pinned " + label + ": " + str(image))
    dest = work / label
    subprocess.run([str(HOST / "fsck.erofs"), "--extract=" + str(dest), str(image)],
                   check=True)
    try:
        result = inventory(dest)
        print("\n===== " + label + " =====")
        print("Image:", image, "SHA256:", expected, "files:", len(result))
        for n in PROPS:
            p = dest / n
            if p.is_file() and not p.is_symlink():
                for l in p.read_text(errors="replace").splitlines():
                    if "=" in l and not l.startswith("#") and PROPERTY.search(l.split("=", 1)[0]):
                        print(n, l)
        return result
    finally:
        shutil.rmtree(dest)

def main():
    if os.geteuid() == 0:
        raise SystemExit("Run as your regular build user")
    stock = BASE / "Vendor/Stock/11.5.9-GB/vendor_a.img"
    older = BASE / "Vendor/Hybrid-11.5.6-V5/Boot-Verified-20261227/vendor.img"
    hybrids = sorted((BASE / "Vendor/Hybrid-11.5.9-V5").glob("build.*/vendor.img"))
    hybrid = next((p for p in hybrids if p.is_file() and not p.is_symlink()
                   and p.stat().st_size == 1387360256 and sha(p) == HYBRID_SHA), None)
    if hybrid is None:
        raise SystemExit("Missing trusted 11.5.9 hybrid")
    if not (HOST / "fsck.erofs").is_file():
        raise SystemExit("Missing RR fsck.erofs")
    scratch = Path.home() / ".cache/nx809j/charging-audit"
    scratch.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="compare-", dir=scratch) as t:
        t = Path(t)
        a = capture(stock, STOCK_SHA, "stock-11.5.9", t)
        b = capture(hybrid, HYBRID_SHA, "RR-11.5.9", t)
        delta = changed(a, b)
        print("\n===== STOCK VS RR 11.5.9 CONTENT DIFFERENCES =====")
        for n in sorted(delta):
            print(n, "authorized display/config" if n in DISPLAY else "UNEXPECTED", a.get(n), b.get(n))
        unexpected = delta - DISPLAY
        print("Unexpected non-display differences:", len(unexpected))
        if older.is_file():
            c = capture(older, V1156_SHA, "RR-11.5.6", t)
            print("\n===== CHARGING-RELATED 11.5.6 VS 11.5.9 FILE DIFFERENCES =====")
            for n in sorted(changed(c, b)):
                if INTEREST.search(n):
                    print(n, c.get(n), "->", b.get(n))
        else:
            print("11.5.6 reference missing; skipped")
    print("\n===== LOCAL FIRMWARE REFERENCE HASHES (IF AVAILABLE) =====")
    for folder in (BASE / "Firmware/11.0.18-GB", BASE / "Firmware/11.5.9-GB",
                   BASE / "Vendor/Stock/11.5.9-GB"):
        print(folder)
        for part in ("dsp", "modem", "boot", "vendor_boot", "dtbo", "odm", "vendor_dlkm"):
            for suffix in ("_a", "_b", ""):
                p = folder / (part + suffix + ".img")
                if p.is_file() and not p.is_symlink():
                    print(p.name, p.stat().st_size, sha(p))
    print("No images changed. Differences are evidence, not permission to mix firmware.")
    if unexpected:
        raise SystemExit("STOP: stock/hybrid content differs outside approved display files")

if __name__ == "__main__":
    main()
