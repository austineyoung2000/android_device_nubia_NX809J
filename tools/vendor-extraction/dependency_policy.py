#!/usr/bin/env python3
"""Explicit ownership of twelve stock libraries referenced by the NX809J stage."""
from collections import defaultdict
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

SOURCE = {
    "android.hardware.boot-V1-ndk": "hardware/interfaces/boot/aidl",
    "android.hardware.graphics.allocator-V1-ndk": "hardware/interfaces/graphics/allocator/aidl",
    "android.hardware.security.keymint-V4-ndk": "hardware/interfaces/security/keymint/aidl",
    "android.hardware.security.sharedsecret-V2-ndk": "hardware/interfaces/security/sharedsecret/aidl",
    "android.hardware.thermal-V3-ndk": "hardware/interfaces/thermal/aidl",
    "android.hardware.weaver-V2-ndk": "hardware/interfaces/weaver/aidl",
    "libkeymaster_messages": "system/keymaster",
    "libkeystore-wifi-hidl": "system/security/keystore",
    "vendor.qti.hardware.camera.offlinecamera-V2-ndk": "vendor/qcom/opensource/interfaces/camera/offlinecamera/aidl",
    "vendor.qti.hardware.display.config-V2-ndk": "vendor/qcom/opensource/commonsys-intf/display/aidl/config",
}
# These stock full libraries have no co-installing vendor Soong recipe.
# libcamera_metadata's LLNDK vendor link stub is not a runtime library.
STOCK = ("libcamera_metadata", "libskia")
API = "202504"
def rel(module):
    return Path("lib64") / (module + ".so")

def install_package(module):
    # vendor:true, not a vendor_available dual-variant module.
    # Kati exports the unsuffixed Wi-Fi keystore package name.
    return module if module == "libkeystore-wifi-hidl" else module + ".vendor"
PATHS = {Path("vendor") / rel(n) for n in (*SOURCE, *STOCK)}

def need(condition, message):
    if not condition:
        raise RuntimeError(message)

def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def regular(p):
    return p.is_file() and not p.is_symlink() and p.resolve() == p.absolute()

def elf(path):
    with path.open("rb") as f:
        h = f.read(20)
    need(h[:6] == b"\x7fELF\x02\x01" and h[18:20] == b"\xb7\x00",
         "Expected AArch64 ELF64: " + str(path))

def properties(path):
    return dict(line.split("=", 1) for line in path.read_text().splitlines()
                if line and not line.startswith("#") and "=" in line)

def receipt(dump):
    raw = dump / "vendor"
    props = properties(raw / "build.prop")
    need(props.get("ro.board.api_level") == API and
         props.get("ro.vendor.build.version.sdk") == "36", "Unexpected stock API contract")
    result = {}
    for module in (*SOURCE, *STOCK):
        path = rel(module)
        stock = raw / path
        need(regular(stock), "Missing verified stock library: " + str(stock))
        elf(stock)
        result[str(path)] = {
            "stock_sha256": digest(stock),
            "module": module,
            "provider": SOURCE.get(module),
            "owner": "source-vendor-module" if module in SOURCE else "stock-copy",
        }
    return {"stock_board_api": API, "libraries": result}

def generate(stage, dump, policy):
    bp = (stage / "Android.bp").read_text()
    mk = stage / "NX809J-vendor.mk"
    for path, entry in policy["libraries"].items():
        module = entry["module"]
        need(not (stage / "proprietary/vendor" / path).exists(),
             "Existing proprietary provider: " + path)
        need(not re.search(r'(?m)^\s*name:\s*"' + re.escape(module) + r'",', bp),
             "Existing generated Blueprint module: " + module)
    with mk.open("a") as f:
        f.write("\n# Stock ELF closure: explicit source vendor variants and exact stock-only libraries.\n")
        for path, entry in policy["libraries"].items():
            if entry["owner"] == "source-vendor-module":
                f.write("PRODUCT_PACKAGES += " + install_package(entry["module"]) + "\n")
            else:
                dest = stage / "stock-runtime" / path
                need(not dest.exists() and not dest.is_symlink(), "Duplicate stock-runtime path: " + path)
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(dump / "vendor" / path, dest)
                need(digest(dest) == entry["stock_sha256"], "Stock copy changed: " + path)
                f.write("PRODUCT_COPY_FILES += vendor/nubia/NX809J/stock-runtime/" + path +
                        ":$(TARGET_COPY_OUT_VENDOR)/" + path + "\n")

def verify_candidate(work):
    inv = json.loads((work / "inventory.json").read_text())
    dump = Path(inv["raw_dump_path"])
    policy = inv["runtime_dependency_policy"]
    need(policy == receipt(dump), "Runtime dependency receipt changed")
    stage = work / "source-root/vendor/nubia/NX809J"
    mk = (stage / "NX809J-vendor.mk").read_text()
    for path, entry in policy["libraries"].items():
        if entry["owner"] == "source-vendor-module":
            need("PRODUCT_PACKAGES += " + install_package(entry["module"]) + "\n" in mk,
                 "Missing source package selection: " + path)
            source_bp = Path(entry["provider"]) / "Android.bp"
            need(source_bp.is_file(), "Missing source provider: " + entry["provider"])
            if entry["module"] == "libkeystore-wifi-hidl":
                blocks = re.findall(r"(?m)^cc_library(?:_shared)?\s*\{\n[\s\S]*?^\}", source_bp.read_text())
                matches = [b for b in blocks if 'name: "libkeystore-wifi-hidl",' in b]
                need(len(matches) == 1 and re.search(r"\bvendor:\s*true\s*,", matches[0]),
                     "Wi-Fi keystore is no longer vendor-specific; review package name")
        else:
            f = stage / "stock-runtime" / path
            need(regular(f) and digest(f) == entry["stock_sha256"], "Bad stock copy: " + path)
    print("Verified dependency policy inputs: 10 RR source modules, 2 stock ELF copies.")
    return policy

def verify_graph(work, installs):
    policy = verify_candidate(work)
    spec = importlib.util.spec_from_file_location("owners", Path(__file__).with_name("audit-install-owners.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    owners = mod.install_recipes(installs)
    errors = []
    for path, entry in policy["libraries"].items():
        rules = owners.get(path, [])
        marker = "/" + str(entry["provider"]) + "/" + entry["module"] + "/android_vendor_"
        if entry["owner"] == "source-vendor-module":
            if len(rules) != 1 or marker not in rules[0]["rule"]:
                errors.append(path + ": unexpected source install owner")
        elif rules:
            errors.append(path + ": stock copy now collides with a Soong recipe")
    need(not errors, "\n".join(errors))
    print("Verified exactly 10 source vendor install owners and no stock-copy collisions.")

def readelf(p, *flags):
    return subprocess.check_output(["readelf", *flags, str(p)], text=True,
                                   env=dict(os.environ, LC_ALL="C"))

def symbols(p):
    defined, undefined = set(), set()
    for line in readelf(p, "--dyn-syms", "--wide").splitlines():
        fields = line.split(None, 7)
        if len(fields) != 8 or not re.fullmatch(r"\d+:", fields[0]):
            continue
        _, _, _, typ, bind, vis, ndx, name = fields
        if bind not in ("GLOBAL", "WEAK", "UNIQUE") or vis not in ("DEFAULT", "PROTECTED"):
            continue
        name = re.sub(r"\s+\(\d+\)$", "", name)
        if ndx == "UND":
            if bind != "WEAK":
                undefined.add(name)
        else:
            defined.add(name.replace("@@", "@"))
            if "@@" in name:
                defined.add(name.split("@@", 1)[0])
    return defined, undefined

def dynamic(p):
    data = readelf(p, "-d")
    return (re.findall(r"\(SONAME\).*?\[([^\]]+)\]", data),
            re.findall(r"\(NEEDED\).*?\[([^\]]+)\]", data))

def audit(work, product):
    policy = verify_candidate(work)
    inv = json.loads((work / "inventory.json").read_text())
    raw = Path(inv["raw_dump_path"]) / "vendor"
    vendor = product / "vendor"
    errors, result = [], {}
    refs = defaultdict(set)
    names = {Path(p).name for p in policy["libraries"]}
    for folder, _, files in os.walk(vendor, followlinks=False):
        for file in files:
            p = Path(folder) / file
            if p.is_symlink() or not p.is_file():
                continue
            with p.open("rb") as stream:
                if stream.read(4) != b"\x7fELF":
                    continue
            deps = names.intersection(dynamic(p)[1])
            if deps:
                imports = symbols(p)[1]
                for name in deps:
                    refs[name].update(imports)
    for path, entry in policy["libraries"].items():
        stock, actual = raw / path, vendor / path
        if not regular(actual):
            errors.append(path + ": not installed")
            continue
        elf(actual)
        old, new = symbols(stock)[0], symbols(actual)[0]
        stock_soname, stock_needed = dynamic(stock)
        new_soname, new_needed = dynamic(actual)
        missing = sorted((old & refs[actual.name]) - new)
        same = digest(actual) == entry["stock_sha256"]
        result[path] = {"installed_sha256": digest(actual), "stock_sha256": entry["stock_sha256"],
                        "stock_match": same, "stock_soname": stock_soname, "installed_soname": new_soname,
                        "stock_needed": stock_needed, "installed_needed": new_needed,
                        "missing_stock_exports_used_by_direct_consumers": missing,
                        "stock_exports_not_in_installed": sorted(old-new)}
        if stock_soname != new_soname or missing or (entry["owner"] == "stock-copy" and not same):
            errors.append(path + ": SONAME, symbol or stock copy mismatch")
    props = properties(vendor / "build.prop")
    api = props.get("ro.board.api_level")
    if api != API:
        errors.append("ro.board.api_level: expected " + API + ", found " + str(api))
    report = {"status": "static-stage-check-only", "libraries": result,
              "vendor_build_properties": {k: v for k, v in props.items()
                  if k.startswith("ro.vendor.build.") or k == "ro.board.api_level"},
              "errors": errors}
    output = work / "installed-audit/dependency-provider-audit.json"
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print("Dependency provider report:", output)
    for path, entry in result.items():
        print(path, "stock match:", entry["stock_match"],
              "missing used exports:", len(entry["missing_stock_exports_used_by_direct_consumers"]))
    print("Board API property:", api)
    need(not errors, "\n".join(errors))
    print("All 12 provider paths and direct symbol checks passed; not a linker namespace or runtime guarantee.")

if __name__ == "__main__":
    try:
        mode, work, *args = sys.argv[1:]
        work = Path(work).resolve()
        if mode == "graph":
            verify_graph(work, Path(args[0]))
        elif mode == "installed":
            audit(work, Path(args[0]).resolve())
        else:
            raise RuntimeError("Unknown mode")
    except (RuntimeError, OSError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit("STOP: " + str(exc))
