#!/usr/bin/env python3
"""NX809J native SM8850 V5 display overlay for the RR hybrid UPDATE builder.

No flashing is performed. Root is needed only for the read-only EROFS mounts
and copying Android filesystem metadata. Signing is ALWAYS unprivileged.
"""
import argparse
import contextlib
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import zipfile
import io
import re
import xml.etree.ElementTree as ET

DONOR_SHA = "259f7bc6162c3b556e71c3cea87a6d935f7e270ded7124af3123a43d826706eb"
DONOR_SIZE = 1285353472
DONOR_UUID = "be7b7c92-56bf-49a1-af99-1b9495f942f4"
# The original V5 donor constants and the eight V5 binary pins remain unchanged.
EXPERIMENT = json.loads("{\"format\":1,\"device\":\"NX809J\",\"platform\":\"canoe\",\"android_vendor_sdk\":36,\"baseline\":\"11.0.18-GB\",\"target\":\"11.5.6MR1-GB\",\"method\":\"xdelta3-vcdiff\",\"source\":{\"size\":1285353472,\"sha256\":\"259f7bc6162c3b556e71c3cea87a6d935f7e270ded7124af3123a43d826706eb\"},\"target_vendor\":{\"size\":1369305088,\"sha256\":\"cfa2b38c8a330f2b2fd06ad550d6eb61191c13c55503e825c89287bc09eab5fa\",\"uuid\":\"d3826e9b-442c-dc5b-b0eb-e8a695380bc4\"},\"display_contract\":\"native-display-v5.json\",\"scope\":\"vendor-only; stock 11.5.6 vendor then eight pinned V5 display files; old ODM/DLKM/boot unchanged\"}")
NEW_VENDOR = EXPERIMENT["target_vendor"]
DELTA_DIR = Path(".cache/nx809j/vendor-11.5.6")

CORE = "cd41ca0ccf7e562901193bcd2adaadfa43fb8e50"
HAL = "5d4394810ea68c75cbe29b29f8f79b80f036e87a"
SHARED = "android_vendor_arm64_armv9-a_shared"
# Original archive member and SHA256 of the actual audited V5 output.
FILES = {
    "lib64/libsdmcore.so": ("core/sdm/libs/core/libsdmcore/"+SHARED+"/libsdmcore.so", "2154aee1a7162722267a6bc4d482daf2949d06fb64e5fd5c819654a1aefbf8c5"),
    "lib64/libsdmclient.so": ("core/sdmclient/libsdmclient/"+SHARED+"/libsdmclient.so", "230435da4d0bb28d9616483ac4e126b48e0a52c1ca3aa9668a472632b55b9063"),
    "lib64/libsdmdal.so": ("core/sdm/libs/dal/libsdmdal/"+SHARED+"/libsdmdal.so", "5d3af75e733f938638d454bf5fe0b7e41fe22dd386bec9a0a322dd318ee96d07"),
    "lib64/libsdmutils.so": ("core/sdm/libs/utils/libsdmutils/"+SHARED+"/libsdmutils.so", "f534a2afba54d5f9941003395c5193093020a770ca6c88907d1d24ab69e6c222"),
    "lib64/libdrmutils.so": ("core/libdrmutils/libdrmutils/"+SHARED+"/libdrmutils.so", "5af733907e73f83906c6e34678f6ac8780112d881eb382633f820da961210784"),
    "lib64/libsdedrm.so": ("core/sde-drm/libsdedrm/"+SHARED+"/libsdedrm.so", "9097f509ccd07415ac37ac8be22f8a01769226ef55528c8a4e589ba6884a918a"),
    "lib64/libgpu_tonemapper.so": ("hal/gpu_tonemapper/libgpu_tonemapper/"+SHARED+"/libgpu_tonemapper.so", "9949e442f2dac671d4b96d56b288c605175ae4ae94c9d0b0bc5c80c7000288f0"),
    "bin/hw/vendor.qti.hardware.display.composer-service": ("hal/composer/vendor.qti.hardware.display.composer-service/android_vendor_arm64_armv9-a/vendor.qti.hardware.display.composer-service", "a2172ccf9269694b9516ee694e427efb5c8fac5084887db30840a50c5221c6b4"),
}
PINS = {rel: pair[1] for rel, pair in FILES.items()}
RESOLUTION_XML = "etc/display/sdm_display_resolution_extn.xml"


def guarded_resolution_config(original):
    """Append only the phone-tested scaling entry; preserve every other input byte."""
    root = ET.fromstring(original)
    check(root.tag == "Targets", "Unexpected resolution XML root")
    targets = root.findall("./Target[@name='canoe']")
    check(len(targets) == 1, "Expected exactly one canoe target")
    check(not targets[0].findall("./PanelResolution[@width='1216']"),
          "Existing NX809J entry; stop and audit instead of overriding")
    pattern = rb'(<Target\s+name="canoe"\s*>)(.*?)([ \t]*</Target>)'
    matches = list(re.finditer(pattern, original, re.S))
    check(len(matches) == 1, "Cannot locate unique canoe insertion point")
    match = matches[0]
    newline = b"\r\n" if b"\r\n" in original else b"\n"
    addition = newline.join([
        b'    <PanelResolution width="1216" height="2688">',
        b'      <ScalingResolution w="1064" h="2352"/>',
        b'    </PanelResolution>', b''])
    patched = original[:match.start(3)] + addition + original[match.start(3):]
    result = ET.fromstring(patched)
    new_target = result.find("./Target[@name='canoe']")
    added = new_target.findall("./PanelResolution[@width='1216'][@height='2688']")
    check(len(added) == 1 and len(added[0]) == 1
          and added[0][0].tag == "ScalingResolution"
          and added[0][0].attrib == {"w": "1064", "h": "2352"},
          "Invalid scaling entry")
    new_target.remove(added[0])
    # Compare semantic tree without formatting whitespace, preserving all other entries.
    def shape(node):
        return (node.tag, node.attrib, (node.text or "").strip(),
                [shape(child) for child in node])
    check(shape(root) == shape(result), "Unexpected XML change")
    return patched


def resolution_replacement(root):
    path = root / RESOLUTION_XML
    regular(path)
    original = path.read_bytes()
    patched = guarded_resolution_config(original)
    return patched, {RESOLUTION_XML: {
        "donor_sha256": hashlib.sha256(original).hexdigest(),
        "sha256": hashlib.sha256(patched).hexdigest(),
    }}


def check(ok, message):
    if not ok:
        raise ValueError(message)


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(4*1024*1024), b""):
            h.update(chunk)
    return h.hexdigest()


def run(*args):
    return subprocess.run([str(a) for a in args], check=True)


def regular(p):
    check(p.is_file() and not p.is_symlink(), "Not a regular file: "+str(p))


def input_archive(path):
    regular(path)
    ret = {}
    with tarfile.open(path, "r:gz") as t:
        members = t.getmembers()
        wanted = {name for name, _ in FILES.values()}
        check(len(members) == len(wanted) and {m.name for m in members} == wanted,
              "Archive must contain exactly the eight audited v5 files")
        for rel, (name, digest) in FILES.items():
            m = t.getmember(name)
            check(m.isfile() and 0 < m.size < 16*1024*1024, "Unexpected tar member "+name)
            with t.extractfile(m) as stream:
                data = stream.read()
            check(hashlib.sha256(data).hexdigest() == digest, "Binary SHA mismatch: "+rel)
            ret[rel] = data
    return ret


def entries(root):
    yield ".", root
    def walk_error(error):
        raise error
    for folder, dirs, files in os.walk(root, topdown=True, followlinks=False, onerror=walk_error):
        for name in sorted(dirs+files):
            p = Path(folder)/name
            yield p.relative_to(root).as_posix(), p


def attributes(p):
    return tuple((name, os.getxattr(p, name, follow_symlinks=False).hex())
                 for name in sorted(os.listxattr(p, follow_symlinks=False)))


def inventory(root, metadata=True):
    out, links = {}, {}
    for rel, p in entries(root):
        st = p.lstat()
        kind = stat.S_IFMT(st.st_mode)
        rec = {"type": kind}
        if metadata:
            rec.update(mode=stat.S_IMODE(st.st_mode), uid=st.st_uid, gid=st.st_gid,
                       mtime_ns=st.st_mtime_ns, xattrs=attributes(p))
        if stat.S_ISREG(st.st_mode):
            rec.update(sha256=sha(p))
            if metadata and st.st_nlink > 1:
                links.setdefault((st.st_dev, st.st_ino), []).append(rel)
        elif stat.S_ISLNK(st.st_mode):
            rec["target"] = os.readlink(p)
            if metadata and st.st_nlink > 1:
                links.setdefault((st.st_dev, st.st_ino), []).append(rel)
        elif stat.S_ISDIR(st.st_mode):
            pass
        else:
            raise ValueError("Unexpected special entry in EROFS: "+rel)
        out[rel] = rec
    for group in links.values():
        for rel in group:
            out[rel]["hardlinks"] = tuple(sorted(group))
    return out


def matched(before, after, replace):
    check(before.keys() == after.keys(),
          "Filesystem paths differ: "+str(sorted(before.keys() ^ after.keys())[:20]))
    errors, normalized = [], []
    for rel in before:
        want = dict(before[rel])
        if rel in replace:
            check("sha256" in want, "Replacement was not a regular file: "+rel)
            want["sha256"] = replace[rel]
        # Linux does not enforce ordinary symlink permission bits. The host
        # filesystem cannot preserve non-0777 symlink modes. Permit ONLY
        # normalization to 0777 on entries that are symlinks on both sides.
        if (want.get("type") == stat.S_IFLNK and
                after[rel].get("type") == stat.S_IFLNK and
                isinstance(want.get("mode"), int) and
                after[rel].get("mode") == 0o777 and want["mode"] != 0o777):
            normalized.append({"path": rel, "donor_mode": oct(want["mode"]),
                               "rebuilt_mode": "0o777"})
            want["mode"] = 0o777
        if after[rel] != want:
            diff = [k for k in set(want)|set(after[rel]) if want.get(k) != after[rel].get(k)]
            errors.append(rel+": "+", ".join(f"{k}={want.get(k)!r} -> {after[rel].get(k)!r}" for k in sorted(diff)))
    check(not errors, "Unexpected filesystem differences: "+"; ".join(errors[:20]))
    if normalized:
        print("Verified symlink-only mode normalization to 0777:", len(normalized), flush=True)
    return normalized


@contextlib.contextmanager
def mounted(image, point):
    point.mkdir()
    run("mount", "-t", "erofs", "-o", "loop,ro,nosuid,nodev,noexec", image, point)
    try:
        yield point
    finally:
        run("umount", point)


def replace_file(root, rel, data):
    p = root/rel
    check(p.resolve() == p.absolute(), "Replacement uses a symlink: "+rel)
    st = p.lstat()
    check(stat.S_ISREG(st.st_mode) and st.st_nlink == 1, "Unsafe replacement: "+rel)
    xa = attributes(p)
    with p.open("wb") as f:
        f.write(data)
    os.chown(p, st.st_uid, st.st_gid)
    os.chmod(p, stat.S_IMODE(st.st_mode))
    # Writes and chown can clear capabilities. Restore all original xattrs.
    for name, value in xa:
        if name not in os.listxattr(p) or os.getxattr(p, name).hex() != value:
            os.setxattr(p, name, bytes.fromhex(value))
    os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns))


def export_new(src, dest, uid, gid):
    # Never follow an output symlink and never overwrite an existing file.
    fd = os.open(dest, os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW, 0o600)
    try:
        with os.fdopen(fd, "wb") as target, src.open("rb") as original:
            shutil.copyfileobj(original, target, 4*1024*1024)
            target.flush()
            os.fsync(target.fileno())
            os.fchown(target.fileno(), uid, gid)
    except BaseException:
        dest.unlink(missing_ok=True)
        raise


def make_vendor(args):
    check(os.geteuid() == 0 and "SUDO_UID" in os.environ and "SUDO_GID" in os.environ,
          "Run make-vendor via sudo from your normal build account")
    uid, gid = int(os.environ["SUDO_UID"]), int(os.environ["SUDO_GID"])
    check(uid > 0, "Refusing root build account")
    experimental = args.vendor_1156
    donor_sha = NEW_VENDOR["sha256"] if experimental else DONOR_SHA
    donor_size = NEW_VENDOR["size"] if experimental else DONOR_SIZE
    donor_uuid = NEW_VENDOR["uuid"] if experimental else DONOR_UUID
    donor, out, report = args.donor.absolute(), args.output.absolute(), args.report.absolute()
    check(out != report and out != donor and report != donor, "Outputs must be distinct")
    for p in (out, report):
        check(p.parent.is_dir() and not os.path.lexists(p), "Output already exists or parent missing: "+str(p))
    regular(donor)
    check(donor.stat().st_size == donor_size and sha(donor) == donor_sha,
          "Wrong donor vendor image; no writes performed")
    data = input_archive(args.archive)
    with donor.open("rb") as f:
        f.seek(-64, os.SEEK_END)
        check((f.read(4) == b"AVBf") == experimental, "Unexpected donor AVB footer state")
    tools = args.bin.resolve()
    for n in ("mkfs.erofs", "fsck.erofs"):
        check(os.access(tools/n, os.X_OK), "Missing host tool: "+n)
    work = Path(tempfile.mkdtemp(prefix="nx809j-display-", dir="/var/tmp"))
    published = []
    try:
        source, final, tree, candidate = work/"source", work/"final", work/"tree", work/"vendor.img"
        print("Reading pinned donor (read only)", flush=True)
        with mounted(donor, source):
            before = inventory(source)
            check(set(FILES) <= before.keys(), "Donor missing display files")
            check(before["lib64/libgpu_tonemapper.so"].get("sha256") == "19428167dc8e5ce2c684ae89c9122a905feed0b8bd5a9ed18b1fd7ae4ea045a1",
                  "Original donor tone mapper hash differs from the audited copy")
            check(any("security.selinux" in dict(v.get("xattrs", ())) for v in before.values()),
                  "No readable SELinux file labels; cannot verify Android metadata")
            run("cp", "-a", "--preserve=all", source, tree)
            matched(before, inventory(tree), {})
        for rel, value in data.items():
            check(before[rel]["sha256"] != PINS[rel], "Donor already contains "+rel)
            replace_file(tree, rel, value)
        config_replacements = {}
        if experimental:
            patched, config_replacements = resolution_replacement(tree)
            replace_file(tree, RESOLUTION_XML, patched)
        allowed = {**PINS, **{rel: rec['sha256'] for rel, rec in config_replacements.items()}}
        matched(before, inventory(tree), allowed)
        print("Building EROFS; preserving IDs, modes, labels, hardlinks and mtimes", flush=True)
        # Do not pass --mount-point or --fs-config-file to Android mkfs.erofs.
        # Either enables fs_config and can overwrite donor UID/GID/mode (e.g.
        # the stock 11.5.6 IMS daemons). The staged tree already contains the
        # audited donor metadata and xattrs. Keep the strict remount comparison.
        run(tools/"mkfs.erofs", "-zlz4hc,level=9", "-b4096", "--preserve-mtime",
            "-U"+donor_uuid, candidate, tree)
        check(0 < candidate.stat().st_size <= donor_size, "Rebuilt vendor exceeds original partition extent")
        with candidate.open("r+b") as f:
            f.truncate(donor_size)
        run(tools/"fsck.erofs", candidate)
        with mounted(candidate, final):
            after = inventory(final)
            normalized = matched(before, after, allowed)
        fingerprint = sha(candidate)
        check(sha(donor) == donor_sha, "Donor changed unexpectedly")
        record = {"format": 1, "donor_sha256": donor_sha, "candidate_sha256": fingerprint,
                  "candidate_size": donor_size, "files": PINS, "entries": len(before),
                  "config_replacements": config_replacements,
                  "metadata_verified": True, "symlink_mode_normalizations": normalized,
                  "core": CORE, "hal": HAL,
                  "avb_footer": False, "vbmeta_policy": "retain existing donor bytes",
                  "vendor_11_5_6_experimental": experimental}
        receipt = work/"receipt.json"
        receipt.write_text(json.dumps(record, indent=2, sort_keys=True)+"\n")
        export_new(candidate, out, uid, gid)
        published.append(out)
        export_new(receipt, report, uid, gid)
        published.append(report)
        print("Verified eight V5 binary hashes and", len(config_replacements),
              "guarded resolution config replacement(s). Other contents and metadata match, except recorded symlink-mode normalization.")
        print("Vendor:", out, "\nSHA256:", fingerprint, "\nReport:", report)
    except BaseException:
        for p in published:
            p.unlink(missing_ok=True)
        raise
    finally:
        if any(os.path.ismount(work/name) for name in ("source", "final")):
            print("Mount remains active; inspect before cleaning:", work, file=sys.stderr)
        else:
            shutil.rmtree(work)



INTF = "70a4f1221f36758cb22595470571fcee5b976561"


def validate_config(root):
    config = root/"vendor/nubia/NX809J/native-display-v5.json"
    regular(config)
    expected = {
        "format": 1, "device": "NX809J", "baseline": "native-sm8850-v5",
        "donor_sha256": DONOR_SHA, "donor_size": DONOR_SIZE,
        "core": CORE, "hal": HAL, "intf": INTF,
        "files": {rel: {"intermediate": name, "sha256": digest}
                  for rel, (name, digest) in FILES.items()},
    }
    check(json.loads(config.read_text()) == expected, "Mismatched vendor V5 contract")
    recipe = config.parent/"firmware/11.5.6/vendor-delta.json"
    regular(recipe)
    check(json.loads(recipe.read_text()) == EXPERIMENT, "Wrong 11.5.6 delta contract")
    check(os.environ.get("NX809J_VENDOR_1156") == "1",
          "Use the current nx809j-ota helper for the pinned 11.5.6+V5 runtime vendor")


def collect_source(root, target_files, output):
    """Require the built native intermediates AND the installed target-files entries."""
    validate_config(root)
    intermediate = root/"out/soong/.intermediates/hardware/qcom-caf/sm8850/display"
    with zipfile.ZipFile(target_files) as z, tarfile.open(output, "x:gz") as t:
        for rel, (name, digest) in FILES.items():
            p = intermediate/name
            regular(p)
            check(p.resolve().is_relative_to(intermediate.resolve()), "Unexpected intermediate path")
            data = p.read_bytes()
            check(hashlib.sha256(data).hexdigest() == digest,
                  "V5 source output differs from phone-tested binary: "+rel+
                  ". Stop and audit/retest; do not bypass the pin.")
            member = "VENDOR/"+rel
            check(z.namelist().count(member) == 1, "Missing/duplicate installed module: "+member)
            check(hashlib.sha256(z.read(member)).hexdigest() == digest,
                  "Wrong installed V5 binary (prebuilt/source selection?): "+member)
            ti = tarfile.TarInfo(name)
            ti.size = len(data)
            t.addfile(ti, io.BytesIO(data))
    input_archive(output)
    print("Verified eight V5 source-built and target-files hashes.", flush=True)


def apply_overlay(root, host_bin, w, images, expected, archive):
    """Decode exact audited stock vendor, then rebuild with the eight pinned V5 files."""
    validate_config(root)
    check(os.geteuid() != 0, "Run OTA generation as the normal build user")
    vendor = images/"vendor.img"
    check(vendor.stat().st_size == DONOR_SIZE and sha(vendor) == DONOR_SHA,
          "Wrong pinned 11.0.18 donor vendor")
    stock_dir = w/"stock-1156"
    stock_dir.mkdir()
    stock = stock_dir/"vendor.img"
    direct = os.environ.get("NX809J_VENDOR_1156_IMAGE")
    delta_hash = None
    if direct:
        source = Path(direct).expanduser()
        check(source.is_absolute(), "Use an absolute NX809J_VENDOR_1156_IMAGE path")
        regular(source)
        check(source.stat().st_size == NEW_VENDOR["size"] and sha(source) == NEW_VENDOR["sha256"],
              "Supplied stock vendor image differs from audited 11.5.6")
        shutil.copyfile(source, stock)
        method = "direct-stock-image"
    else:
        delta = Path.home()/DELTA_DIR/"vendor.xdelta"
        regular(delta)
        check(0 < delta.stat().st_size <= NEW_VENDOR["size"] + 64*1024*1024,
              "Unexpected vendor delta size")
        check(shutil.which("xdelta3") is not None, "Install xdelta3")
        os.environ.pop("XDELTA", None)
        delta_hash = sha(delta)
        run("xdelta3", "-d", "-B", "536870912", "-s", vendor, delta, stock)
        check(sha(delta) == delta_hash, "Delta changed during reconstruction")
        method = "xdelta3-vcdiff"
    check(stock.stat().st_size == NEW_VENDOR["size"] and sha(stock) == NEW_VENDOR["sha256"],
          "Staged vendor does not match the verified 11.5.6 stock image")
    run(host_bin/"avbtool", "verify_image", "--image", stock)
    print("Verified exact 11.5.6 vendor and its hashtree.", flush=True)
    stock_tree = w/"STOCK_1156_VENDOR"
    run(host_bin/"fsck.erofs", "--extract="+str(stock_tree), stock)
    before = inventory(stock_tree, metadata=False)
    candidate, receipt = w/"native-vendor.img", w/"native-display-v5.json"
    run("sudo", "/usr/bin/python3", "-I", Path(__file__).resolve(), "make-vendor",
        "--vendor-1156", "--donor", stock, "--archive", archive, "--bin", host_bin,
        "--output", candidate, "--report", receipt)
    record = json.loads(receipt.read_text())
    _, config_replacements = resolution_replacement(stock_tree)
    check(record.get("config_replacements") == config_replacements,
          "Invalid guarded resolution config receipt")
    allowed = {**PINS, **{rel: rec["sha256"] for rel, rec in config_replacements.items()}}
    check(record.get("format") == 1 and record.get("donor_sha256") == NEW_VENDOR["sha256"]
          and record.get("files") == PINS and record.get("metadata_verified") is True
          and record.get("candidate_size") == NEW_VENDOR["size"] and record.get("avb_footer") is False
          and record.get("core") == CORE and record.get("hal") == HAL
          and record.get("vendor_11_5_6_experimental") is True,
          "Invalid experimental vendor reconstruction receipt")
    check(candidate.stat().st_size == NEW_VENDOR["size"] and sha(candidate) == record.get("candidate_sha256"),
          "Candidate vendor does not match receipt")
    shutil.copyfile(candidate, vendor)
    check(sha(vendor) == record["candidate_sha256"], "Candidate copy mismatch")
    shutil.rmtree(w/"VENDOR")
    run(host_bin/"fsck.erofs", "--extract="+str(w/"VENDOR"), vendor)
    matched(before, inventory(w/"VENDOR", metadata=False), allowed)
    expected["vendor"] = (NEW_VENDOR["size"], record["candidate_sha256"])
    record.update(source_vendor_sha256=DONOR_SHA, delta_sha256=delta_hash, vendor_input_method=method,
                  baseline="11.5.6MR1-GB-vendor-only",
                  unchanged_partitions=sorted(n for n in expected if n != "vendor"))
    receipt.write_text(json.dumps(record, indent=2, sort_keys=True)+"\n")
    shutil.rmtree(stock_tree)
    print("Verified exact stock 11.5.6 + eight V5 files + one guarded resolution XML. Other partition hashes unchanged.", flush=True)
    return receipt


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    subs = ap.add_subparsers(dest="command", required=True)
    mv = subs.add_parser("make-vendor", help="Reconstruct and compare EROFS vendor")
    mv.add_argument("--vendor-1156", action="store_true", help="Use the audited 11.5.6 target vendor")
    for name in ("donor", "archive", "bin", "output", "report"):
        mv.add_argument("--"+name, required=True, type=Path)
    args = ap.parse_args()
    make_vendor(args)


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(line_buffering=True)
        main()
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.CalledProcessError, tarfile.TarError) as exc:
        sys.exit("STOP: "+str(exc))
