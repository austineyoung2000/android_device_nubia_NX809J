#!/usr/bin/env python3
"""Build a reviewable TheMuppets-style candidate from the pinned NX809J July vendor."""
import argparse
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys

DEVICE = Path("device/nubia/NX809J")
VENDOR = Path("vendor/nubia/NX809J")
RECIPE = Path("firmware/11.5.6/vendor-delta.json")
CONTRACT = Path("native-display-v5.json")
CANDIDATE = Path("proprietary-files-11.5.6-source.txt")
MAKEFILES = ("Android.bp", "Android.mk", "BoardConfigVendor.mk", "NX809J-vendor.mk")

def require(condition, message):
    if not condition:
        raise RuntimeError(message)

def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()

def dump_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")

def run(*args, **kwargs):
    print("+", " ".join(map(str, args)), flush=True)
    subprocess.run([str(x) for x in args], check=True, **kwargs)

def safe_rel(s):
    p = Path(s)
    require(not p.is_absolute() and ".." not in p.parts and s.startswith("vendor/") and len(p.parts) > 1,
            "Unsafe or non-vendor blob path: " + s)
    return p

def file_list(path):
    result = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        spec = line.split("|", 1)[0].split(";", 1)[0].lstrip("-")
        source, sep, dest = spec.partition(":")
        src, dst = safe_rel(source), safe_rel(dest if sep else source)
        require(dst not in result, "Duplicate target " + str(dst))
        result[dst] = src
    return result

def regular(root, rel):
    p = root / rel
    return p.is_file() and not p.is_symlink() and p.resolve() == p.absolute()

def copy_metadata(repo, stage):
    for name in ("native-display-v5.mk", "native-display-v5.json"):
        shutil.copy2(repo / name, stage / name)
    shutil.copytree(repo / "firmware/11.5.6", stage / "firmware/11.5.6")

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", type=Path, default=next((p for p in Path(__file__).resolve().parents if (p / DEVICE).is_dir()), Path.cwd()))
    source = ap.add_mutually_exclusive_group(required=True)
    source.add_argument("--super", type=Path, help="Original 11.5.6 raw super.img")
    source.add_argument("--vendor-image", type=Path, help="Exact audited extracted vendor_a.img")
    ap.add_argument("--bin", type=Path, help="RR host tools directory (default out/host/linux-x86/bin)")
    ap.add_argument("--work", type=Path, required=True, help="New directory OUTSIDE the RR checkout")
    ap.add_argument("--reuse-work", type=Path, help="Reuse an earlier verified raw dump and per-file inventory; does not reuse generated files")
    ap.add_argument("--generate", action="store_true", help="Generate blobs and makefiles only in the isolated staging root")
    a = ap.parse_args()
    root = a.root.resolve()
    device, vendor = root / DEVICE, root / VENDOR
    out = a.work.resolve()
    require(not a.work.exists() and not a.work.is_symlink() and not out.is_relative_to(root),
            "Choose a new work directory outside the source checkout")
    require((device / CANDIDATE).is_file(), "Sync the experimental device branch")
    require((vendor / RECIPE).is_file() and (vendor / CONTRACT).is_file(), "Missing pinned vendor contracts")
    b = (a.bin or root / "out/host/linux-x86/bin").resolve()
    tools = ["fsck.erofs", "avbtool"] + (["lpunpack"] if a.super else [])
    for name in tools:
        require(os.access(b / name, os.X_OK), "Missing host tool " + str(b / name))
    recipe = json.loads((vendor / RECIPE).read_text())
    contract = json.loads((vendor / CONTRACT).read_text())
    require(recipe["device"] == "NX809J" and recipe["target"] == "11.5.6MR1-GB" and
            recipe["android_vendor_sdk"] == 36, "Incorrect stock recipe")
    require(contract["baseline"] == "native-sm8850-v5" and len(contract["files"]) == 8,
            "Incorrect V5 contract")
    blobs = file_list(device / CANDIDATE)
    v5 = {Path("vendor") / p for p in contract["files"]}
    require(not v5.intersection(blobs), "Candidate attempts to replace an eight-file V5 target")
    out.mkdir(parents=True)
    images = out / "images"
    images.mkdir()
    if a.super:
        run(b / "lpunpack", "-p", "vendor_a", a.super.resolve(strict=True), images)
        image = images / "vendor_a.img"
    else:
        image = a.vendor_image.resolve(strict=True)
    expected = recipe["target_vendor"]
    require(image.is_file() and image.stat().st_size == expected["size"] and
            sha(image) == expected["sha256"], "Input is not the exact audited July 11.5.6 vendor")
    verify = images / "vendor.img"
    verify.symlink_to(image)
    run(b / "avbtool", "verify_image", "--image", verify)
    run(b / "fsck.erofs", image)
    reused = None
    if a.reuse_work:
        reused = a.reuse_work.resolve(strict=True)
        require(reused != out and not reused.is_relative_to(root), "Reuse an earlier external extraction directory")
        previous = json.loads((reused / "inventory.json").read_text())
        require(previous["device"] == "NX809J" and previous["input_sha256"] == expected["sha256"],
                "Earlier inventory does not match the pinned stock image")
        dump = reused / "dump"
        require(dump.is_dir() and not dump.is_symlink(), "Earlier raw dump is unavailable")
        # Rehash every current declared source and compare it to the recorded
        # verified stock extraction. Never reuse the partially generated vendor.
        recorded = previous["present"]
        for dst, src in blobs.items():
            entry = recorded.get(str(dst), {})
            require(entry.get("source") == str(src) and regular(dump, src)
                    and entry.get("sha256") == sha(dump / src),
                    "Earlier dump lacks a verified matching source: " + str(src)
                    + " (run a fresh extraction instead)")
        print("Reusing verified raw dump:", dump, flush=True)
    else:
        dump = out / "dump"
        dump.mkdir()
        run(b / "fsck.erofs", "--extract=" + str(dump / "vendor"), image)
    present, missing = {}, {}
    for dst, src in sorted(blobs.items()):
        if regular(dump, src):
            present[str(dst)] = {"source": str(src), "sha256": sha(dump / src)}
        else:
            missing[str(dst)] = str(src)
    selected = set(blobs.values()) | v5
    stock_unlisted = []
    for base, dirs, files in os.walk(dump / "vendor", followlinks=False):
        for name in files + [d for d in dirs if (Path(base) / d).is_symlink()]:
            rel = (Path(base) / name).relative_to(dump)
            if rel not in selected:
                stock_unlisted.append(str(rel))
    # List direct literal proprietary references in device makefiles outside
    # the extract-utils list. Never silently import them from the old repo.
    direct = {}
    pattern = re.compile(r"vendor/nubia/NX809J/proprietary/([A-Za-z0-9_./+@-]+)")
    for mk in device.rglob("*.mk"):
        for match in pattern.finditer(mk.read_text(errors="replace")):
            p = Path(match.group(1))
            direct.setdefault(str(p), set()).add(str(mk.relative_to(device)))
    direct_review = {
        p: {"referenced_by": sorted(refs),
            "in_candidate": Path(p) in blobs,
            "in_stock_vendor": regular(dump, Path(p)) if p.startswith("vendor/") else False}
        for p, refs in sorted(direct.items())
    }
    report = {
        "direct_device_makefile_references": direct_review,
        "input_sha256": expected["sha256"], "device": "NX809J",
        "candidate_entries": len(blobs), "present": present, "missing": missing,
        "stock_unlisted": sorted(stock_unlisted), "source_built_v5": sorted(map(str, v5)),
        "status": "inventory-only", "runtime_validated": False,
        "raw_dump_path": str(dump), "reused_work": str(reused) if reused else None,
    }
    dump_json(out / "inventory.json", report)
    (out / "missing.txt").write_text("".join(f"{d}\t{s}\n" for d, s in missing.items()))
    (out / "stock-unlisted.txt").write_text("".join(s + "\n" for s in sorted(stock_unlisted)))
    print(f"Declared: {len(blobs)}; stock files found: {len(present)}; missing: {len(missing)}")
    print("Inventory:", out / "inventory.json")
    if not a.generate:
        return
    require(not missing, "Unresolved source paths; review missing.txt (no old-blob fallback)")
    # Extract-utils derives the Android root from its own real path. Copy it
    # into staging (do not symlink it); only the read-only tools are shared.
    stage = out / "source-root"
    staged_device, staged_vendor = stage / DEVICE, stage / VENDOR
    staged_device.mkdir(parents=True)
    staged_vendor.mkdir(parents=True)
    utils = root / "tools/extract-utils"
    require((utils / "extract_utils/main.py").is_file(), "Missing RR tools/extract-utils")
    shutil.copytree(utils, stage / "tools/extract-utils",
                    ignore=shutil.ignore_patterns(".git", "__pycache__"))
    for name in ("prebuilts", "system", "lineage"):
        if (root / name).is_dir():
            (stage / name).symlink_to(root / name, target_is_directory=True)
    shutil.copy2(device / "extract-files.py", staged_device / "extract-files.py")
    shutil.copy2(device / CANDIDATE, staged_device / "proprietary-files.txt")
    if (device / "setup-makefiles.py").is_file():
        shutil.copy2(device / "setup-makefiles.py", staged_device / "setup-makefiles.py")
    env = os.environ.copy()
    env["PYTHONPATH"] = str(stage / "tools/extract-utils")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    print("Extract-utils detailed log:", out / "extract-utils.log", flush=True)
    with (out / "extract-utils.log").open("w") as log:
        run(sys.executable, staged_device / "extract-files.py", "--no-cleanup", dump,
            cwd=staged_device, env=env, stdout=log, stderr=subprocess.STDOUT)
    # Some extract-utils versions return zero on incomplete extraction.
    # An empty vendor stage ensures no stale fallback, and we check all files.
    absent = [str(p) for p in blobs if not regular(staged_vendor / "proprietary", p)]
    require(not absent, "Extraction incomplete: " + ", ".join(absent[:20]))
    for name in MAKEFILES:
        require((staged_vendor / name).is_file() and (staged_vendor / name).stat().st_size > 0,
                "Extraction did not generate " + name)
    for p in v5:
        require(not (staged_vendor / "proprietary" / p).exists(), "Unexpected V5 prebuilt " + str(p))
    copy_metadata(vendor, staged_vendor)
    mk = staged_vendor / "NX809J-vendor.mk"
    with mk.open("a") as f:
        f.write("\n# Preserve source-built V5 targets.\n$(call inherit-product, vendor/nubia/NX809J/native-display-v5.mk)\n")
    report["status"] = "generated-candidate-needs-build-and-runtime-review"
    report["generated_makefiles"] = {name: sha(staged_vendor / name) for name in MAKEFILES}
    report["unresolved_direct_device_paths"] = [
        p for p in direct_review if not regular(staged_vendor / "proprietary", Path(p))
    ]
    report["generated_blob_sha256"] = {
        str(p): sha(staged_vendor / "proprietary" / p) for p in sorted(blobs)
    }
    dump_json(out / "inventory.json", report)
    print("Generated candidate:", staged_vendor)
    print("Do NOT replace the production vendor or flash a build yet. Review generated rules and missing runtime paths first.")

if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, OSError, ValueError, subprocess.CalledProcessError) as e:
        sys.exit("STOP: " + str(e))
