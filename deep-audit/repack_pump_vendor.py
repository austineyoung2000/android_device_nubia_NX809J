#!/usr/bin/env python3
"""Offline 11.5.9 pump-only vendor derivative; never flashes or overwrites inputs."""
import argparse
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

# Python -I deliberately excludes the script directory, so add only this
# pinned source directory for our sibling modules.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import pump_policy as p
import pump_policy_verify as verify
import repack_qape_vendor as q

CIL = "etc/selinux/vendor_sepolicy.cil"
ODM_RC = "etc/init/redmagic_hw_arm.rc"
ODM_RC_SHA = "753068a1f101489d27cd8a59a0f3dfacdb5fb17eaf334e07fbedcb9476dab4b9"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for opt in ("stock", "source", "output", "report", "bin", "system-policy",
                "system-ext-policy", "product-policy", "odm-policy"):
        ap.add_argument("--"+opt, type=Path, required=True)
    ap.add_argument("--source-sha", required=True)
    args = ap.parse_args()
    p.require(os.geteuid() == 0 and int(os.environ.get("SUDO_UID","0")) > 0,
              "Run via sudo from ordinary build user")
    uid, gid = int(os.environ["SUDO_UID"]), int(os.environ["SUDO_GID"])
    m = q.load_primitives()
    stock,source,out,report,host = (x.absolute() for x in
        (args.stock,args.source,args.output,args.report,args.bin))
    sp,ep,pp,op = (x.absolute() for x in (args.system_policy,args.system_ext_policy,
                                         args.product_policy,args.odm_policy))
    p.require(len({x.resolve() for x in (stock,source,out,report)}) == 4,
              "Inputs/outputs must be distinct")
    for f in (out,report):
        p.require(f.parent.is_dir() and not os.path.lexists(f), "Output exists: "+str(f))
    for tool in ("mkfs.erofs","fsck.erofs","secilc"):
        p.require((host/tool).is_file() and os.access(host/tool,os.X_OK), "Missing tool "+tool)
    q.assert_image(m,stock,q.STOCK_SHA)
    q.assert_image(m,source,args.source_sha)
    uuid = q.erofs_uuid(source)
    p.require(m.sha(op.parent.parent/ODM_RC) == ODM_RC_SHA, "Wrong ODM V3 RC")
    work = Path(tempfile.mkdtemp(prefix="nx809j-pump-",dir="/var/tmp"))
    published = []
    try:
        stock_mount, source_mount, tree, final, image = (
            work/x for x in ("stock","source","tree","final","vendor.img"))
        with m.mounted(stock, stock_mount):
            stock_cil = q.member(stock_mount,CIL).read_bytes()
        with m.mounted(source,source_mount):
            original = q.member(source_mount,CIL)
            patched = p.patch(stock_cil,original.read_bytes())
            staged = work/"vendor-candidate.cil"
            staged.write_bytes(patched)
            files, vendor_cil = verify.inputs(sp,ep,pp,source_mount/"etc/selinux",op)
            p.require(vendor_cil == original, "Wrong vendor CIL path")
            checks = verify.compile_and_verify(host/"secilc",files,original,staged,work)
            before = m.inventory(source_mount)
            v5 = {rel:m.sha(q.member(source_mount,rel)) for rel in m.PINS}
            m.run("cp","-a","--preserve=all",source_mount,tree)
            m.matched(before,m.inventory(tree),{})
        m.replace_file(tree,CIL,patched)
        allowed={CIL:p.sha(patched)}
        m.matched(before,m.inventory(tree),allowed)
        m.run(host/"mkfs.erofs","-zlz4hc,level=9","-b4096","--preserve-mtime",
              "-U"+uuid,image,tree)
        p.require(0<image.stat().st_size<=q.SIZE,"Vendor exceeds pinned extent")
        with image.open("r+b") as f:
            f.truncate(q.SIZE)
        m.run(host/"fsck.erofs",image)
        with m.mounted(image,final):
            normalized=m.matched(before,m.inventory(final),allowed)
            p.require(q.member(final,CIL).read_bytes()==patched,"Packed CIL differs")
            p.require({rel:m.sha(q.member(final,rel)) for rel in m.PINS}==v5,
                      "V5 binaries changed")
        q.assert_image(m,stock,q.STOCK_SHA)
        q.assert_image(m,source,args.source_sha)
        p.require(q.erofs_uuid(image)==uuid and m.sha(op.parent.parent/ODM_RC)==ODM_RC_SHA,
                  "Vendor UUID/ODM V3 RC changed")
        receipt=work/"receipt.json"
        receipt.write_text(json.dumps(dict(format=1,device="NX809J",scope="pump-only",
            stock_sha256=q.STOCK_SHA,source_sha256=args.source_sha,
            original_cil_sha256=p.STOCK_CIL_SHA,replacements=allowed,
            paths=sorted(p.PUMP),new_type=p.NEW,vendor_init_rule=p.EXPLICIT,
            candidate_size=q.SIZE,candidate_sha256=m.sha(image),v5_files=v5,
            odm_rc_sha256=ODM_RC_SHA,metadata_verified=True,
            avb_footer=False,symlink_mode_normalizations=normalized,
            policy_checks=checks,runtime_verified=False),indent=2,sort_keys=True)+"\n")
        for f,dest in ((image,out),(receipt,report)):
            m.export_new(f,dest,uid,gid)
            published.append(dest)
        print("PASS: exact pump CIL delta; V5, stock metadata and ODM V3 retained.")
    except BaseException:
        for f in published:
            f.unlink(missing_ok=True)
        raise
    finally:
        if not any(os.path.ismount(work/n) for n in ("stock","source","final")):
            shutil.rmtree(work)
        else:
            print("Mount remains active:",work)


if __name__=="__main__":
    try:
        main()
    except (OSError,ValueError,UnicodeError) as exc:
        raise SystemExit("STOP: "+str(exc))
