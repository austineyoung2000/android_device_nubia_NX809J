#!/usr/bin/env python3
"""Build a bounded 11.5.6 boot-contract bridge; never flash or sign an OTA.

The independently source-built vendor is an input, not the filesystem authority.
Restore all stock paths, configuration and Android filesystem metadata; use the
exact phone-tested V5 binaries and replay a small ABI-screened subset of changed
candidate libraries. This is an incremental experiment, NOT a pure source vendor.
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import boot_contract_policy as boot_contract

HELPER = Path(__file__).resolve().parents[2] / "patches/rr-sm8850-experimental/native-display-v5.py"
SPEC = importlib.util.spec_from_file_location("native_display_v5", HELPER)
v5 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(v5)

FAILED_SHA = "d8cc3066e332ab8edcff9ae556ce69f2406ec926824934f6df593279a378c0c5"
FAILED_SIZE = 1347694592
# Only top-level shared libraries with the ordinary stock vendor_file label.
# Keep low-level graphics, framework/Binder, hardware interfaces, security,
# boot, radio, power, and storage libraries on the known-good side.
PROTECTED = re.compile(
    r"display|sdm|sdedrm|gralloc|snapalloc|composer|demura|mapper|drm|gpu|"
    r"adreno|egl|gles|vulkan|kgsl|tonemap|opencl|libqd|libgsl|libllvm|"
    r"^lib(?:c\+\+|cutils|binder|hidl|base|utils|log|dl|c\.|m\.|"
    r"sepol|selinux|vndksupport|processgroup|fs_mgr|init|boot|avb|crypt|"
    r"ssl|protobuf|xml|json|unwind|z\.|spu|tee|qsee)|"
    r"keymint|keymaster|weaver|gatekeeper|sharedsecret|keystore|"
    r"^android\.|^vendor\.|^libvintf|modem|radio|qmi|ims|wlan|wifi|"
    r"thermal|power|perfd|storage|vold|keystore|nfc|usb|bluetooth|"
    r"fingerprint|biometric|sensor|firmware|rpc|dsp", re.I)
# First experiment restricts the selected set to media/camera/audio processing.
SCOPE = re.compile(r"^lib(?:cam|chi|audio|voice|codec|media|omx|stagefright|"
                   r"effect|image|nubiaimage|jpeg|video|avcodec|avutil)", re.I)
STOCK_LABEL = b"u:object_r:vendor_file:s0"


def abi(path, readelf, *, android=True):
    """Compare structural dynamic ABI, not implementation behavior."""
    result = subprocess.run([str(readelf), "-W", "-h", "-d", "--dyn-syms", str(path)],
                            text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            timeout=45, check=True, env=dict(os.environ, LC_ALL="C"))
    if result.stderr.strip():
        raise ValueError("readelf emitted warnings")
    headers = dict(re.findall(r"^\s*(Class|Data|Type|Machine):\s*(.+)$", result.stdout, re.M))
    if set(headers) != {"Class", "Data", "Type", "Machine"} or not headers["Type"].startswith("DYN"):
        raise ValueError("not a supported ELF shared object")
    if android and "AArch64" not in headers["Machine"] and "ARM" not in headers["Machine"]:
        raise ValueError("not an Android ARM ELF")
    tags = []
    symbols = []
    for line in result.stdout.splitlines():
        tag = re.search(r"\((NEEDED|SONAME|RPATH|RUNPATH|FLAGS|FLAGS_1)\)\s+(.*)$", line)
        if tag:
            tags.append(tag.groups())
        sym = re.match(r"^\s*\d+:\s+\S+\s+(\d+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(\S+)\s+(.+)$", line)
        if sym:
            size, typ, bind, vis, ndx, name = sym.groups()
            if bind in ("GLOBAL", "WEAK", "UNIQUE"):
                name = re.sub(r"\s+\(\d+\)$", "", name).strip()
                symbols.append((name, typ, bind, vis, "UND" if ndx == "UND" else "DEF",
                                int(size) if typ in ("OBJECT", "TLS") else 0))
    if not symbols or not any(k == "SONAME" for k, _ in tags):
        raise ValueError("missing dynamic symbols or SONAME")
    return headers, tuple(tags), tuple(sorted(symbols))


def reason(rel, stock, source):
    p = Path(rel)
    if len(p.parts) != 2 or p.parts[0] not in ("lib", "lib64") or p.suffix != ".so":
        return "outside-top-level-library-scope"
    if PROTECTED.search(p.name) or not SCOPE.match(p.name):
        return "outside-initial-media-scope-or-protected"
    if (stock["type"] != stat.S_IFREG or source["type"] != stat.S_IFREG
            or stock.get("hardlinks") or source.get("hardlinks")):
        return "non-regular-or-hardlinked"
    attrs = dict(stock["xattrs"])
    label = bytes.fromhex(attrs.get("security.selinux", "")).rstrip(b"\0")
    if label != STOCK_LABEL or "security.capability" in attrs or stock["mode"] & 0o6000:
        return "special-stock-label-or-privileges"
    if stock["sha256"] == source["sha256"]:
        return "identical"
    return None


def pinned_bytes(rel, candidate_root, v5_root, archive):
    expected = v5.PINS[rel]
    for name, root in (("candidate", candidate_root), ("reference", v5_root)):
        if root is None:
            continue
        p = root / rel
        if p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(root.resolve()):
            data = p.read_bytes()
            if hashlib.sha256(data).hexdigest() == expected:
                return data, name
    if rel in archive:
        return archive[rel], "verified-v5-archive"
    raise ValueError("No exact phone-tested V5 reference for " + rel)


def verify_stock_avb(stock, avbtool):
    """AVB hashtree descriptors resolve partition names relative to the image."""
    # The audited donor is vendor_a.img, while the descriptor names vendor.
    # A private read-only input alias avoids a second copy or a rename.
    with tempfile.TemporaryDirectory(prefix="nx809j-avb-alias-", dir="/var/tmp") as tmp:
        alias = Path(tmp) / "vendor.img"
        alias.symlink_to(stock.resolve(strict=True))
        v5.run(avbtool, "verify_image", "--image", alias)


def build(args):
    v5.check(os.geteuid() == 0 and int(os.environ.get("SUDO_UID", "0")) > 0,
             "Run via sudo from the normal build account")
    uid, gid = int(os.environ["SUDO_UID"]), int(os.environ["SUDO_GID"])
    stock, source = args.stock.resolve(), args.candidate.resolve()
    out, report = args.output.absolute(), args.report.absolute()
    for p in (out, report):
        v5.check(p.parent.is_dir() and not os.path.lexists(p), "Existing output or missing parent: " + str(p))
    v5.check(len({stock, source, out, report}) == 4, "Inputs and outputs must be distinct")
    for p in (stock, source):
        v5.regular(p)
    v5.check(stock.stat().st_size == v5.NEW_VENDOR["size"] and v5.sha(stock) == v5.NEW_VENDOR["sha256"],
             "Stock vendor differs from audited 11.5.6 image")
    v5.check(source.stat().st_size == FAILED_SIZE and v5.sha(source) == FAILED_SHA,
             "Candidate differs from audited failed source-vendor image; do not reuse a different image")
    tools = args.bin.resolve()
    for n in ("mkfs.erofs", "fsck.erofs", "avbtool"):
        v5.check(os.access(tools/n, os.X_OK), "Missing host tool: " + n)
    readelf = Path("/usr/bin/readelf")
    v5.check(os.access(readelf, os.X_OK), "Install host binutils")
    v5.check(1 <= args.max_replay <= 12, "Max replay must be 1-12")
    limit = None if args.all_eligible else args.max_replay
    archive = v5.input_archive(args.archive) if args.archive else {}
    verify_stock_avb(stock, tools/"avbtool")
    v5.run(tools/"fsck.erofs", source)
    work = Path(tempfile.mkdtemp(prefix="nx809j-boot-contract-", dir="/var/tmp"))
    published = []
    try:
        tree = work/"tree"
        image = work/"vendor.img"
        replacements, held, replay, provenance = {}, {}, {}, {}
        with v5.mounted(stock, work/"stock") as a, v5.mounted(source, work/"candidate") as b:
            before, rebuilt = v5.inventory(a), v5.inventory(b)
            qspa = boot_contract.stock_contract(a, before)
            v5.check(set(v5.PINS) <= before.keys(), "Missing stock V5 paths")
            for path in ("etc/selinux/plat_sepolicy_vers.txt", "etc/selinux/genfs_labels_version.txt"):
                v5.check((a/path).read_text().strip() == "202504", "Unexpected stock policy version: "+path)
            v5.check(any("security.selinux" in dict(r["xattrs"]) for r in before.values()),
                     "Stock file labels are unreadable")
            if not args.plan_only:
                v5.run("cp", "-a", "--preserve=all", a, tree)
                v5.matched(before, v5.inventory(tree), {})
            for rel, digest in v5.PINS.items():
                data, origin = pinned_bytes(rel, b, args.v5_root, archive)
                if not args.plan_only:
                    v5.replace_file(tree, rel, data)
                replacements[rel] = digest
                provenance[rel] = origin
            for rel in sorted(before.keys() & rebuilt.keys()):
                if rel in v5.PINS or before[rel].get("sha256") == rebuilt[rel].get("sha256"):
                    continue
                why = reason(rel, before[rel], rebuilt[rel])
                if why is None and limit is not None and len(replay) >= limit:
                    why = "bounded-replay-limit"
                if why is None:
                    try:
                        if abi(a/rel, readelf) != abi(b/rel, readelf):
                            why = "dynamic-abi-differs"
                    except (ValueError, OSError, subprocess.SubprocessError):
                        why = "dynamic-abi-unverified"
                if why is not None:
                    held[rel] = why
                    continue
                data = (b/rel).read_bytes()
                digest = hashlib.sha256(data).hexdigest()
                v5.check(digest == rebuilt[rel]["sha256"], "Candidate library changed: " + rel)
                if not args.plan_only:
                    v5.replace_file(tree, rel, data)
                replacements[rel] = digest
                replay[rel] = {"stock_sha256": before[rel]["sha256"], "source_sha256": digest,
                               "dynamic_abi_equal": True}
            result = {
                "format": 1, "status": "boot-contract-bridge-not-flash-ready",
                "stock_sha256": v5.NEW_VENDOR["sha256"], "failed_source_sha256": FAILED_SHA,
                "v5": v5.PINS, "v5_reference_sources": provenance,
                "replayed_candidate_libraries": replay, "stock_retained_reasons": held,
                "stock_paths_missing_from_source": sorted(before.keys()-rebuilt.keys()),
                "source_only_paths_not_replayed": sorted(rebuilt.keys()-before.keys()),
                "stock_path_count": len(before), "source_path_count": len(rebuilt),
                "stock_policy_version": "202504", "avb_footer": False,
                "scope": "stock 11.5.6 contract plus pinned V5 plus ABI-screened source-candidate media library replay",
                "replay_limit": limit, "all_eligible": args.all_eligible,
                "stock_qspa_sha256": qspa, "stock_firmware_mount_dirs": boot_contract.MOUNT_DIRS,
                "not_validated": ["VINTF against actual OTA", "boot", "runtime", "complete source-vendor equivalence"]
            }
        receipt = work/"report.json"
        if args.plan_only:
            result["status"] = "offline-plan-only-not-boot-verified" if replay else "no-eligible-source-library-replay-no-image"
            v5.check(v5.sha(stock) == v5.NEW_VENDOR["sha256"] and v5.sha(source) == FAILED_SHA,
                     "Input image changed during preflight")
            receipt.write_text(json.dumps(result, indent=2, sort_keys=True)+"\n")
            v5.export_new(receipt, report, uid, gid)
            print("Offline plan:", report, "| eligible libraries:", len(replay), "| no vendor image generated.")
            return 0 if replay else 2
        if not replay:
            result["status"] = "no-eligible-source-library-replay-no-image"
            receipt.write_text(json.dumps(result, indent=2, sort_keys=True)+"\n")
            v5.export_new(receipt, report, uid, gid)
            print("No eligible changed source libraries. Inspect report; no image generated.")
            return 2
        v5.matched(before, v5.inventory(tree), replacements)
        print("Replaying", len(replay), "source-candidate libraries:", *replay, sep="\n", flush=True)
        v5.run(tools/"mkfs.erofs", "-zlz4hc,level=9", "-b4096", "--preserve-mtime",
               "-U"+v5.NEW_VENDOR["uuid"], image, tree)
        v5.check(0 < image.stat().st_size <= v5.NEW_VENDOR["size"], "Bridge exceeds stock extent")
        with image.open("r+b") as f:
            f.truncate(v5.NEW_VENDOR["size"])
        v5.run(tools/"fsck.erofs", image)
        with v5.mounted(image, work/"final") as final:
            final_inventory = v5.inventory(final)
            normalizations = v5.matched(before, final_inventory, replacements)
            v5.check(boot_contract.stock_contract(final, final_inventory) == qspa,
                     "Final stock firmware/QSPA contract mismatch")
            v5.check(not boot_contract.contract_differences(before, final_inventory, v5.PINS),
                     "Final mounted boot contract differs")
        v5.check(v5.sha(stock) == v5.NEW_VENDOR["sha256"] and v5.sha(source) == FAILED_SHA,
                 "Input image changed during build")
        result.update(metadata_verified=True, image_sha256=v5.sha(image),
                      image_size=image.stat().st_size, symlink_mode_normalizations=normalizations)
        receipt.write_text(json.dumps(result, indent=2, sort_keys=True)+"\n")
        v5.export_new(image, out, uid, gid)
        published.append(out)
        v5.export_new(receipt, report, uid, gid)
        published.append(report)
        print("Bridge image:", out, "\nSHA256:", result["image_sha256"], "\nReport:", report)
        print("No OTA signing or flashing. VINTF and boot validation still required.")
        return 0
    except BaseException:
        for p in published:
            p.unlink(missing_ok=True)
        raise
    finally:
        if any(os.path.ismount(work/name) for name in ("stock", "candidate", "final")):
            print("Mount remains active; inspect before cleanup:", work, file=sys.stderr)
        else:
            shutil.rmtree(work)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("stock", "candidate", "bin", "output", "report"):
        p.add_argument("--"+name, required=True, type=Path)
    p.add_argument("--v5-root", type=Path)
    p.add_argument("--archive", type=Path)
    p.add_argument("--plan-only", action="store_true", help="Read-only image and ELF preflight; write the small report only")
    group = p.add_mutually_exclusive_group()
    group.add_argument("--max-replay", type=int, default=12)
    group.add_argument("--all-eligible", action="store_true", help="Replay all ABI-screened eligible media libraries together")
    try:
        return build(p.parse_args())
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError) as exc:
        sys.exit("STOP: "+str(exc))


if __name__ == "__main__":
    sys.exit(main())
