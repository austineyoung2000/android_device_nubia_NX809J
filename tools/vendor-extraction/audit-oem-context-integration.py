#!/usr/bin/env python3
"""Read-only context review: effective file matching and cross-partition overlaps.

Do not install the review output. Host libselinux is a diagnostic, not Android's
compiled file_contexts or property-info validation.
"""
import argparse
import ctypes as C
import json
import re
import stat
import tempfile
from pathlib import Path


class Opt(C.Structure):
    _fields_=[("type",C.c_int),("value",C.c_char_p)]


def lookup(text, paths):
    lib=C.CDLL("libselinux.so.1",use_errno=True)
    lib.selabel_open.argtypes=[C.c_uint,C.POINTER(Opt),C.c_uint]
    lib.selabel_open.restype=C.c_void_p
    lib.selabel_lookup_raw.argtypes=[C.c_void_p,C.POINTER(C.c_char_p),C.c_char_p,C.c_int]
    lib.selabel_close.argtypes=[C.c_void_p]
    lib.freecon.argtypes=[C.c_char_p]
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp)/"file_contexts"
        p.write_text(text)
        opt=Opt(3,str(p).encode()) # SELABEL_OPT_PATH
        h=lib.selabel_open(0,C.byref(opt),1)
        if not h:
            raise OSError(C.get_errno(),"selabel_open")
        result={}
        try:
            for path in paths:
                val=C.c_char_p()
                if lib.selabel_lookup_raw(h,C.byref(val),path.encode(),stat.S_IFREG)==0:
                    result[path]=val.value.decode()
                    lib.freecon(val)
                else:
                    result[path]=None
        finally:
            lib.selabel_close(h)
        return result


def rows(text):
    for line in text.splitlines():
        if line.strip() and not line.lstrip().startswith("#"):
            yield line.split()


def property_overlap(a,b):
    # AOSP two-column entries default to prefix. Exact means exact.
    x,y=a[0],b[0]
    ex=len(a)>2 and a[2]=="exact"
    ey=len(b)>2 and b[2]=="exact"
    return x==y or (not ex and y.startswith(x)) or (not ey and x.startswith(y))


def read_contexts(platform,vendor,kind,odm=None):
    paths=sorted(platform.glob(f"*/etc/selinux/*_{kind}"))
    if odm and (odm/f"odm_{kind}").is_file():
        paths=[p for p in paths if p.name!=f"odm_{kind}"]+[odm/f"odm_{kind}"]
    paths.append(vendor/f"vendor_{kind}")
    return "\n".join(p.read_text() for p in paths if p.is_file())+"\n"


def main():
    p=argparse.ArgumentParser()
    for i in ("platform","vendor","odm","donor","inventory","metadata","review","projection","output","candidates"):
        p.add_argument("--"+i,type=Path,required=True)
    a=p.parse_args()
    review=json.loads(a.review.read_text())["context_inventory"]
    metadata=json.loads(a.metadata.read_text())["metadata_differences"]
    inventory=set()
    for line in a.inventory.read_text().splitlines():
        if line.startswith("vendor/"):
            inventory.add("/"+line.split(";",1)[0].split(":",1)[-1].split("|",1)[0])
    inventory |= {"/system"+x for x in inventory}
    baseline=read_contexts(a.platform,a.vendor,"file_contexts",a.odm)
    donor=(a.donor/"vendor_file_contexts").read_text()
    result={}
    candidates=[]
    expected={}
    projected_types=set(re.findall(r"^\(type ([^ )]+)\)$",a.projection.read_text(),re.M))
    paths=sorted(inventory)
    native_lookup=lookup(baseline,paths)
    stock_lookup=lookup(donor,paths)
    for x in review["vendor_file_contexts"]["entries"]:
        selector=x["selector"]
        matches=[path for path in paths if re.fullmatch(selector,path)]
        item=dict(x)
        item["inventory_matches"]=[{"path":path,"native":native_lookup[path],"donor":stock_lookup[path]} for path in matches]
        t=x["donor_type"]
        # Review exact ordinary bin executables only. Hold display/camera/touch,
        # IFAA/security, and acoustic; never label arbitrary kernel/device nodes.
        protected=t in {"ltm_exec","odm_tsc_exec","camerahalvs_exec","alipayServiced_exec","check_qc_keybox_exec","vendor_acoustic_default_exec"}
        if x["status"]=="conflict":
            item["decision"]="retain-native-conflict"
        elif protected:
            item["decision"]="hold-protected-or-acoustic"
        elif t in projected_types and t.endswith("_exec") and matches and all(
            path.startswith(("/vendor/bin/","/system/vendor/bin/")) and
            native_lookup[path]=="u:object_r:vendor_file:s0" and
            stock_lookup[path]==f"u:object_r:{t}:s0" and
            metadata.get(path.removeprefix("/system"),{}).get("stock",{}).get("label")==stock_lookup[path]
            for path in matches):
            item["decision"]="exact-executable-review-candidate"
            for path in matches:
                if path.startswith("/vendor/"):
                    # Escape literal dots and all metacharacters, no wildcard.
                    s=re.escape(path).replace(r"\-","-")
                    candidates.append(s+" "+stock_lookup[path])
                    expected[path]=stock_lookup[path]
        else:
            item["decision"]="hold-missing-path-or-runtime-owner-evidence"
        result.setdefault("file",[]).append(item)
    # Prove the candidate labels change only those exact extracted inventory paths.
    proposed=lookup(baseline+"\n".join(candidates)+"\n",paths)
    changed={path:proposed[path] for path in paths if proposed[path]!=native_lookup[path]}
    if changed!=expected:
        raise ValueError(f"unexpected effective file changes: {changed} expected {expected}")
    for kind in ("property_contexts","service_contexts","hwservice_contexts"):
        native=list(rows(read_contexts(a.platform,a.vendor,kind,a.odm)))
        for x in review["vendor_"+kind]["entries"]:
            d=x["donor_entry"].split()
            overlap=[r for r in native if (property_overlap(d,r) if kind=="property_contexts" else r[0] in (d[0],"*"))]
            result.setdefault(kind,[]).append(dict(x,overlaps=overlap,decision="hold-framework-owner-and-lookup-validation"))
    a.output.write_text(json.dumps({"status":"review-only","inventory_count":len(paths),"effective_changes":changed,"reviews":result},indent=2,sort_keys=True)+"\n")
    a.candidates.write_text("# NX809J only, inactive exact executable labels; requires native policy verification.\n"+"\n".join(candidates)+"\n")
    print("Inventory",len(paths),"exact candidate changes",len(changed))
    print(json.dumps(changed,indent=2))

if __name__=="__main__":
    main()
