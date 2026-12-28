#!/usr/bin/env python3
"""Build a separate, verified NX809J 11.5.9 QAPE-only vendor candidate.

Requires the pinned stock and V3/V5 hybrid as inputs. Never flashes, signs,
changes the donor, or writes stock/working images. Run via sudo only for
read-only EROFS mounts and metadata-preserving reconstruction.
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
import tempfile
import uuid

DEVICE = Path(__file__).resolve().parents[1]
SIZE = 1387360256
STOCK_SHA = "f3429fea93381b5cf09d97b0e3682aed3f4b999203e5315baf7cac5900509013"
HYBRID_SHA = "bc9afa4c5f3fdb22b9ed84c5db2030a2f59f1fb1da83eeb037de9cbbc554c164"
POLICY = "etc/seccomp_policy/qsap_qapeservice.policy"
EXECUTABLE = "bin/qsap_qapeservice"
INIT = "etc/init/vendor.qsap.qapeservice.rc"
RESOLUTION = "etc/display/sdm_display_resolution_extn.xml"
RESOLUTION_SHA = "1edf8a8e5a41d4b6dbe072fe343a232bcab06537e4d6f0fa991b0a2f6b2bce4f"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def policy_rules(data):
    """Fail closed on unsupported syntax/includes, duplicate rules, or malformed text."""
    require(0 < len(data) <= 16384 and b"\x00" not in data, "Unexpected policy size or NUL")
    rules = {}
    for raw in data.decode("ascii").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        match = re.fullmatch(r"([A-Za-z_][A-Za-z_0-9]*)\s*:\s*(\S.*)", line)
        require(match is not None, "Unexpected policy syntax: " + line)
        name, value = match.groups()
        require(name not in rules, "Duplicate policy rule: " + name)
        rules[name] = value
    require({"read", "openat", "close", "fstat", "mmap", "mprotect"} <= rules.keys(),
            "Unexpected QAPE policy")
    return rules


def patch_policy(stock, hybrid):
    """Exactly one additional service-private rule; preserve all existing bytes."""
    require(stock == hybrid, "Stock and hybrid QAPE policies differ; audit before continuing")
    rules = policy_rules(hybrid)
    require("lseek" not in rules, "lseek is already present or restricted; do not replace it")
    patched = hybrid + (b"" if hybrid.endswith(b"\n") else b"\n") + b"lseek: 1\n"
    require(policy_rules(patched) == {**rules, "lseek": "1"}, "Unexpected policy delta")
    return patched


def load_primitives():
    spec = importlib.util.spec_from_file_location(
        "nx809j_metadata_primitives", DEVICE / "patches/rr-sm8850-experimental/native-display-v5.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def member(root, relative):
    p = root / relative
    require(p.resolve() == p.absolute() and stat.S_ISREG(p.lstat().st_mode),
            "Not a direct regular file: " + relative)
    return p


def assert_image(m, path, expected):
    m.regular(path)
    require(path.stat().st_size == SIZE and m.sha(path) == expected,
            "Wrong pinned 11.5.9 image: " + str(path))


def check_v5(m, root):
    expected = {**m.PINS, RESOLUTION: RESOLUTION_SHA}
    require(len(m.PINS) == 8, "Unexpected V5 binary contract")
    for rel, sha in expected.items():
        require(m.sha(member(root, rel)) == sha, "V5 content mismatch: " + rel)
    return expected


def erofs_uuid(path):
    with path.open("rb") as f:
        f.seek(1024)
        sb = f.read(128)
        require(len(sb) == 128 and sb[:4] == bytes.fromhex("e2e1f5e0"), "Expected EROFS")
        f.seek(-64, os.SEEK_END)
        require(f.read(4) != b"AVBf", "Unexpected AVB footer in hybrid; stop")
    return str(uuid.UUID(bytes=sb[48:64]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("stock", "hybrid", "output", "report", "bin"):
        parser.add_argument("--" + field, required=True, type=Path)
    args = parser.parse_args()
    require(os.geteuid() == 0 and int(os.environ.get("SUDO_UID", "0")) > 0,
            "Run via sudo from the normal build account")
    uid, gid = int(os.environ["SUDO_UID"]), int(os.environ["SUDO_GID"])
    m = load_primitives()
    stock, hybrid, output, report, host = (
        p.absolute() for p in (args.stock, args.hybrid, args.output, args.report, args.bin))
    require(len({stock.resolve(), hybrid.resolve(), output.resolve(), report.resolve()}) == 4,
            "Inputs and outputs must be distinct")
    for p in (output, report):
        require(p.parent.is_dir() and not os.path.lexists(p), "Output exists or parent missing: " + str(p))
    for tool in ("mkfs.erofs", "fsck.erofs"):
        require((host / tool).is_file() and os.access(host / tool, os.X_OK), "Missing tool: " + tool)
    assert_image(m, stock, STOCK_SHA)
    assert_image(m, hybrid, HYBRID_SHA)
    fsuuid = erofs_uuid(hybrid)

    work = Path(tempfile.mkdtemp(prefix="nx809j-qape-vendor-", dir="/var/tmp"))
    published = []
    try:
        stock_mount, source, tree, final, image = (
            work / n for n in ("stock", "source", "tree", "final", "vendor.img"))
        with m.mounted(stock, stock_mount):
            stock_policy = member(stock_mount, POLICY).read_bytes()
            stock_files = {rel: m.sha(member(stock_mount, rel)) for rel in (EXECUTABLE, INIT)}
        with m.mounted(hybrid, source):
            for rel, expected in stock_files.items():
                require(m.sha(member(source, rel)) == expected,
                        "Stock and hybrid QAPE executable/init differ: " + rel)
            original = member(source, POLICY).read_bytes()
            patched = patch_policy(stock_policy, original)
            before = m.inventory(source)
            v5 = check_v5(m, source)
            require(before[POLICY]["sha256"] == digest(original), "Policy inventory mismatch")
            require(any("security.selinux" in dict(v.get("xattrs", ())) for v in before.values()),
                    "Missing SELinux file labels")
            m.run("cp", "-a", "--preserve=all", source, tree)
            m.matched(before, m.inventory(tree), {})
        m.replace_file(tree, POLICY, patched)
        allowed = {POLICY: digest(patched)}
        m.matched(before, m.inventory(tree), allowed)
        m.run(host / "mkfs.erofs", "-zlz4hc,level=9", "-b4096", "--preserve-mtime",
              "-U" + fsuuid, image, tree)
        require(0 < image.stat().st_size <= SIZE, "Rebuilt vendor exceeds pinned extent")
        with image.open("r+b") as f:
            f.truncate(SIZE)
        m.run(host / "fsck.erofs", image)
        with m.mounted(image, final):
            normalized = m.matched(before, m.inventory(final), allowed)
            require(member(final, POLICY).read_bytes() == patched, "Rebuilt policy differs")
            require(check_v5(m, final) == v5, "V5 changed")
            for rel, expected in stock_files.items():
                require(m.sha(member(final, rel)) == expected, "Unexpected QAPE file delta")
        assert_image(m, stock, STOCK_SHA)
        assert_image(m, hybrid, HYBRID_SHA)
        require(erofs_uuid(image) == fsuuid, "Rebuilt UUID differs")
        receipt = work / "receipt.json"
        receipt.write_text(json.dumps({
            "format": 1,
            "device": "NX809J",
            "scope": "qape-lseek-only",
            "stock_sha256": STOCK_SHA,
            "hybrid_sha256": HYBRID_SHA,
            "candidate_sha256": m.sha(image),
            "candidate_size": SIZE,
            "stock_and_hybrid_policy_sha256": digest(original),
            "replacements": allowed,
            "additional_rule": "lseek: 1",
            "stock_qape_files": stock_files,
            "v5_and_resolution": v5,
            "metadata_verified": True,
            "entries": len(before),
            "symlink_mode_normalizations": normalized,
            "avb_footer": False,
            "runtime_verified": False,
        }, indent=2, sort_keys=True) + "\n")
        for src, dest in ((image, output), (receipt, report)):
            m.export_new(src, dest, uid, gid)
            published.append(dest)
        print("PASS: only QAPE policy bytes changed; all V5 files retained; offline candidate only")
    except BaseException:
        for dest in published:
            dest.unlink(missing_ok=True)
        raise
    finally:
        if not any(os.path.ismount(work / n) for n in ("stock", "source", "final")):
            shutil.rmtree(work)
        else:
            print("Mount remains active:", work)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, UnicodeError) as e:
        raise SystemExit("STOP: " + str(e))
