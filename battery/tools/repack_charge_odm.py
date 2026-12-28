#!/usr/bin/env python3
"""Repack the pinned NX809J donor ODM with only the existing battery RC fix.

No flashing, charger writes, or hardware access. EROFS mounts are read-only.
Run as the regular build user through sudo, with root used only for metadata.
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import tempfile
import uuid

DEVICE = Path(__file__).resolve().parents[2]
REL = "etc/init/redmagic_hw_arm.rc"
DONOR_SHA = "dd28f8390fbfe480fc1bfde341230950924ee200cbc2b332c1a389a6b966ff89"
DONOR_SIZE = 299020288
OLD_RC = "e410f0c32611c589279bdd03c374f93e93caf9c262e8e0bbd4c75006599e6002"
NEW_RC = "753068a1f101489d27cd8a59a0f3dfacdb5fb17eaf334e07fbedcb9476dab4b9"
BEGIN = b"# Charge separation (XDA #189)."
REPLACEMENT = (b"# Charge separation writes are owned by the NX809J system_ext health service.\n"
               b"# RedMagicControl publishes only the volatile session state and replug events.\n"
               b"# No odm/vendor_init writer may override a Lineage charge-limit hold.\n")

def require(ok, message):
    if not ok:
        raise ValueError(message)

def digest(data):
    return hashlib.sha256(data).hexdigest()

def verify_rc(old, new):
    require(digest(old) == OLD_RC and digest(new) == NEW_RC, "Unexpected donor/source RC hash")
    require(old.count(BEGIN) == 1, "Expected one legacy charge separation block")
    # The historical donor block is the tail of this exact pinned script.
    prefix, tail = old.split(BEGIN, 1)
    require(tail.count(b"write /sys/class/qcom-battery/battery_charging_enabled ") == 4,
            "Unexpected legacy writer count")
    require(new == prefix + REPLACEMENT, "Replacement changes unrelated ODM rules")
    require(b"battery_charging_enabled" not in new, "Legacy direct writer remains")

def main():
    p = argparse.ArgumentParser()
    for x in ("donor", "output", "report", "bin", "rc"):
        p.add_argument("--" + x, type=Path, required=True)
    a = p.parse_args()
    require(os.geteuid() == 0 and int(os.environ.get("SUDO_UID", "0")) > 0,
            "Run via sudo from non-root build user")
    uid, gid = int(os.environ["SUDO_UID"]), int(os.environ["SUDO_GID"])
    spec = importlib.util.spec_from_file_location(
        "metadata_primitives", DEVICE / "patches/rr-sm8850-experimental/native-display-v5.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    donor, out, report, rc, host = (
        x.absolute() for x in (a.donor, a.output, a.report, a.rc, a.bin))
    m.regular(donor)
    m.regular(rc)
    require(len({donor, out, report, rc}) == 4, "Distinct files required")
    for x in (out, report):
        require(x.parent.is_dir() and not os.path.lexists(x), "Output exists or parent missing")
    require(donor.stat().st_size == DONOR_SIZE and m.sha(donor) == DONOR_SHA,
            "Wrong pinned RR donor ODM")
    data = rc.read_bytes()
    require(data == (DEVICE / "hwlevels/redmagic_hw_arm.rc").read_bytes()
            and digest(data) == NEW_RC, "Packed RC differs from the reviewed source")
    with donor.open("rb") as f:
        f.seek(1024)
        sb = f.read(128)
        require(sb[:4] == bytes.fromhex("e2e1f5e0"), "Expected EROFS ODM")
        fsuuid = str(uuid.UUID(bytes=sb[48:64]))
        f.seek(-64, os.SEEK_END)
        require(f.read(4) != b"AVBf", "Unexpected AVB footer; stop")
    work = Path(tempfile.mkdtemp(prefix="nx809j-charge-odm-", dir="/var/tmp"))
    published = []
    try:
        src, tree, final, image = (work / x for x in ("source", "tree", "final", "odm.img"))
        with m.mounted(donor, src):
            before = m.inventory(src)
            require(before[REL]["sha256"] == OLD_RC, "Wrong donor control script")
            verify_rc((src / REL).read_bytes(), data)
            require(any("security.selinux" in dict(v.get("xattrs", ())) for v in before.values()),
                    "Missing SELinux metadata")
            m.run("cp", "-a", "--preserve=all", src, tree)
            m.matched(before, m.inventory(tree), {})
        m.replace_file(tree, REL, data)
        allowed = {REL: NEW_RC}
        m.matched(before, m.inventory(tree), allowed)
        m.run(host / "mkfs.erofs", "-zlz4hc,level=9", "-b4096", "--preserve-mtime",
              "-U" + fsuuid, image, tree)
        require(0 < image.stat().st_size <= DONOR_SIZE, "ODM exceeds donor extent")
        with image.open("r+b") as f:
            f.truncate(DONOR_SIZE)
        m.run(host / "fsck.erofs", image)
        with m.mounted(image, final):
            normalized = m.matched(before, m.inventory(final), allowed)
            require((final / REL).read_bytes() == data, "Repacked RC bytes differ")
        require(m.sha(donor) == DONOR_SHA, "Donor changed")
        receipt = work / "receipt.json"
        receipt.write_text(json.dumps({
            "format": 1, "device": "NX809J", "scope": "battery-ownership-only",
            "donor_sha256": DONOR_SHA, "candidate_sha256": m.sha(image),
            "candidate_size": DONOR_SIZE, "replacements": allowed,
            "donor_rc_sha256": OLD_RC, "metadata_verified": True,
            "symlink_mode_normalizations": normalized, "entries": len(before),
            "avb_footer": False, "vbmeta_policy": "existing donor flags 3",
            "physical_charging_fix_verified": False}, indent=2) + "\n")
        for source, dest in ((image, out), (receipt, report)):
            m.export_new(source, dest, uid, gid)
            published.append(dest)
        print("PASS: only pinned legacy charging rules removed; ODM metadata verified")
    except BaseException:
        for x in published:
            x.unlink(missing_ok=True)
        raise
    finally:
        if not any(os.path.ismount(work / x) for x in ("source", "final")):
            shutil.rmtree(work)
        else:
            print("Mount remains active:", work)

if __name__ == "__main__":
    main()
