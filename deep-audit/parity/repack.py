#!/usr/bin/env python3
"""Offline NX809J final parity stage; preserve QAPE/V5/pump vendor + ODM V3 inputs.
No flashing, no signing, no in-place writes. Requires actual RR host binaries and split policy.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
DEVICE = HERE.parents[1]
sys.path.insert(0, str(HERE.parent))
import repack_qape_vendor as q
import pump_policy_verify as verify

RC = "etc/init/redmagic_hw_arm.rc"
V3 = "753068a1f101489d27cd8a59a0f3dfacdb5fb17eaf334e07fbedcb9476dab4b9"
ODM_SIZE = 299020288
CIL = "etc/selinux/vendor_sepolicy.cil"
FC = "etc/selinux/vendor_file_contexts"
EXE = "bin/gameperfd"
INIT = "etc/init/gameperfd.rc"
LABEL = "u:object_r:gameperfd_exec:s0"
require = q.require

def patch_cil(data):
    require(b"(type gameperfd)" not in data and b"(type gameperfd_exec)" not in data,
            "Existing gameperfd domain: stop and audit")
    for token in (b"vendor_hal_perf_client", b"vendor_hal_perf_server",
                  b"init_202504", b"servicemanager_202504", b"hwservicemanager_202504"):
        require(token in data, "Unexpected vendor policy: " + token.decode())
    return data.rstrip(b"\n") + b"\n\n" + (HERE / "gameperfd.cil").read_bytes()

def patch_contexts(data):
    require(b"gameperfd" not in data, "Existing gameperfd file context")
    return data.rstrip(b"\n") + b"\n/vendor/bin/gameperfd    " + LABEL.encode() + b"\n"

def new_file(path, data, mode, label, mtime):
    require(not os.path.lexists(path), "Unexpected existing file: " + str(path))
    path.write_bytes(data)
    os.chown(path, 0, 0)
    os.chmod(path, mode)
    os.setxattr(path, "security.selinux", label)
    os.utime(path, ns=(mtime, mtime))

def restore_dir_times(tree, before):
    for rel in ("bin", "etc/init"):
        now = tree / rel
        os.utime(now, ns=(before[rel]["mtime_ns"], before[rel]["mtime_ns"]))

def verify_policy(host, files, original, candidate, work):
    # Android init's split-policy invocation. Also run strict baseline/candidate checks.
    opts = [str(host / "secilc"), "-m", "-M", "true", "-G", "-c",
            verify.POLICY_VERSION, "-f", "/dev/null"]
    for name, replacement in (("base", original), ("candidate", candidate)):
        subprocess.run(opts + ["-N", "-o", str(work / (name + ".policy"))] +
                       [str(replacement if f == original else f) for f in files], check=True)
    strict = subprocess.run(opts + ["-o", str(work / "strict-base.policy")] +
                            [str(f) for f in files], capture_output=True)
    if strict.returncode == 0:
        subprocess.run(opts + ["-o", str(work / "strict-candidate.policy")] +
                       [str(candidate if f == original else f) for f in files], check=True)
        return "strict passed"
    # The pre-existing stock split can have historical violations; record diagnostics
    # and refuse unless caller separately requests existing baseline compatibility.
    (work / "strict-baseline-diagnostics.txt").write_bytes(strict.stderr)
    return "baseline strict failed; runtime split compile only; " + strict.stderr.decode(
        "utf-8", errors="replace")[-3000:]

def pack(m, host, source, tree, final, image, expected, changes, size):
    m.matched(expected, m.inventory(tree), changes)
    uuid = q.erofs_uuid(source)
    m.run(host / "mkfs.erofs", "-zlz4hc,level=9", "-b4096", "--preserve-mtime",
          "-U" + uuid, image, tree)
    require(0 < image.stat().st_size <= size, "Image exceeds pinned extent")
    with image.open("r+b") as f:
        f.truncate(size)
    m.run(host / "fsck.erofs", image)
    with m.mounted(image, final):
        m.matched(expected, m.inventory(final), changes)
    require(q.erofs_uuid(image) == uuid, "EROFS UUID changed")

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for key in ("vendor", "odm", "gameperfd", "vendor-output", "odm-output", "receipt",
                "bin", "system-policy", "system-ext-policy", "product-policy"):
        ap.add_argument("--" + key, type=Path, required=True)
    for key in ("vendor-sha", "odm-sha", "gameperfd-sha"):
        ap.add_argument("--" + key, required=True)
    ap.add_argument("--accept-existing-strict-baseline-failure", action="store_true")
    args = ap.parse_args()
    require(os.geteuid() == 0 and int(os.environ.get("SUDO_UID", "0")) > 0,
            "Run through sudo from the ordinary build user")
    m = q.load_primitives()
    vendor, odm, exe, vo, oo, receipt, host, sp, ep, pp = (
        getattr(args,k).absolute() for k in ("vendor","odm","gameperfd","vendor_output",
        "odm_output","receipt","bin","system_policy","system_ext_policy","product_policy"))
    require(len({p.resolve() for p in (vendor,odm,exe,vo,oo,receipt)}) == 6, "Distinct paths required")
    for output in (vo, oo, receipt):
        require(output.parent.is_dir() and not os.path.lexists(output), "Output already exists")
    for cmd in ("secilc","mkfs.erofs","fsck.erofs"):
        require((host/cmd).is_file() and os.access(host/cmd, os.X_OK), "Missing host tool " + cmd)
    q.assert_image(m,vendor,args.vendor_sha)
    for path, digest in ((odm,args.odm_sha),(exe,args.gameperfd_sha)):
        m.regular(path)
        require(m.sha(path)==digest,"Wrong pinned input: "+str(path))
    require(odm.stat().st_size == ODM_SIZE, "Wrong ODM V3 extent")
    binary = exe.read_bytes()
    require(binary[:6] == b"\x7fELF\x02\x01" and binary[18:20] == b"\xb7\x00"
            and b"sys.rm.game_perf" in binary, "Not the parity arm64 daemon")
    rc = (DEVICE/"hwlevels/redmagic_hw_arm_parity.rc").read_bytes()
    init = (DEVICE/"gameperf/gameperfd.rc").read_bytes()
    require(b"battery_charging_enabled" not in rc and b"sys.rm.hw.fan" in rc, "Wrong parity RC")
    work = Path(tempfile.mkdtemp(prefix="nx809j-rmc-parity-",dir="/var/tmp"))
    published = []
    mounts = [work/n for n in ("original-vendor","original-odm","final-vendor","final-odm")]
    try:
        vt, ot, vi, oi = [work/n for n in ("vendor-tree","odm-tree","vendor.img","odm.img")]
        with m.mounted(vendor,mounts[0]) as v, m.mounted(odm,mounts[1]) as o:
            vb, ob = m.inventory(v), m.inventory(o)
            require(EXE not in vb and INIT not in vb, "Vendor already contains daemon; re-audit")
            require(ob[RC]["sha256"] == V3, "Expected exact unmodified ODM V3 RC")
            source_cil = q.member(v,CIL).read_bytes()
            require(b"micropump" in source_cil and b"nx809j" in source_cil,
                    "Expected prior pump-policy overlay")
            v5={rel:m.sha(q.member(v,rel)) for rel in m.PINS}
            require(m.sha(q.member(v,q.RESOLUTION)) == q.RESOLUTION_SHA,"Resolution XML changed")
            require(b"lseek: 1" in q.member(v,q.POLICY).read_bytes(),"QAPE overlay missing")
            candidate = work/"vendor-candidate.cil"
            candidate.write_bytes(patch_cil(source_cil))
            contexts = patch_contexts(q.member(v,FC).read_bytes())
            files, original = verify.inputs(sp,ep,pp,v/"etc/selinux",o/"etc/selinux")
            status = verify_policy(host,files,original,candidate,work)
            require(status == "strict passed" or args.accept_existing_strict_baseline_failure,
                    "Existing baseline fails strict check. Review separately before accepting: "+status)
            m.run("cp","-a","--preserve=all",v,vt)
            m.run("cp","-a","--preserve=all",o,ot)
            m.matched(vb,m.inventory(vt),{})
            m.matched(ob,m.inventory(ot),{})
        m.replace_file(vt,CIL,candidate.read_bytes())
        m.replace_file(vt,FC,contexts)
        # Use stock init-file label, without copying capabilities or other executable xattrs.
        template = vt/q.INIT
        init_label = os.getxattr(template,"security.selinux")
        require(init_label.startswith(b"u:object_r:vendor_"),"Unexpected vendor init label")
        new_file(vt/EXE,binary,0o755,LABEL.encode()+b"\0",vb["bin"]["mtime_ns"])
        new_file(vt/INIT,init,0o644,init_label,vb["etc/init"]["mtime_ns"])
        restore_dir_times(vt,vb)
        after = m.inventory(vt)
        vb.update({EXE:after[EXE],INIT:after[INIT]})
        m.replace_file(ot,RC,rc)
        changes = {CIL:m.sha(vt/CIL), FC:m.sha(vt/FC)}
        pack(m,host,vendor,vt,mounts[2],vi,vb,changes,q.SIZE)
        pack(m,host,odm,ot,mounts[3],oi,ob,{RC:m.sha(ot/RC)},ODM_SIZE)
        for p,h in ((vendor,args.vendor_sha),(odm,args.odm_sha),(exe,args.gameperfd_sha)):
            require(m.sha(p)==h,"Original input changed")
        result={"device":"NX809J","runtime_verified":False,"policy":status,
                "vendor_input_sha256":args.vendor_sha,"odm_input_sha256":args.odm_sha,
                "gameperfd_sha256":args.gameperfd_sha,"vendor_output_sha256":m.sha(vi),
                "odm_output_sha256":m.sha(oi),"unchanged_v5_files":v5,
                "vendor_replacements":changes,"odm_replacement_sha256":m.sha(ot/RC)}
        report=work/"receipt.json"
        report.write_text(json.dumps(result,indent=2,sort_keys=True)+"\n")
        for src,dst in ((vi,vo),(oi,oo),(report,receipt)):
            m.export_new(src,dst,int(os.environ["SUDO_UID"]),int(os.environ["SUDO_GID"]))
            published.append(dst)
        print("PASS: experimental packed parity candidate, not runtime-verified.")
    except BaseException:
        for p in published:
            p.unlink(missing_ok=True)
        raise
    finally:
        if not any(os.path.ismount(p) for p in mounts):
            shutil.rmtree(work)
        else:
            print("Active mount remains:",work)

if __name__ == "__main__":
    main()
