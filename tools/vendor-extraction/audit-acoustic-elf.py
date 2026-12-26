#!/usr/bin/env python3
"""Read-only stock acoustic ELF audit; never execute a vendor binary."""
import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path

FILES=("bin/hw/vendor.zte.acoustic-service","lib64/libonnxruntime_acoustic.so",
       "lib64/vendor.zte.acousticservice-V1-ndk.so")
MODELS=("etc/models/acousticmodel/AIAEC_sp274v61_e120.onnx",
        "etc/models/acousticmodel/AIBSS_simplify_26_6_5_1.onnx")
RELEVANT=re.compile(r"fastrpc|adsprpc|cdsprpc|sdsp|remote_handle|dsp|ioctl|\bopen(?:at)?\b|onnx|binder",re.I)

def sha(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda:f.read(1024*1024),b""):h.update(b)
    return h.hexdigest()

def command(*args):
    return subprocess.run(args,check=True,capture_output=True,text=True,errors="replace").stdout

def main():
    p=argparse.ArgumentParser()
    p.add_argument("vendor",type=Path,help="Already extracted/read-only mounted vendor root (contains bin, lib64, etc)")
    p.add_argument("report",type=Path)
    a=p.parse_args()
    root=a.vendor.resolve()
    objects={}
    # Do not follow symlinks outside the provided stock vendor root.
    def under(rel):
        f=(root/rel).resolve(strict=True)
        if not f.is_relative_to(root) or not f.is_file():raise ValueError(rel)
        return f
    for rel in (*FILES,*MODELS):
        f=under(rel)
        if rel in MODELS:
            objects[rel]={"sha256":sha(f),"size":f.stat().st_size}
            continue
        dyn=command("readelf","-dW",str(f))
        syms=command("readelf","--dyn-syms","-W",str(f))
        strs=command("strings","-a",str(f))
        objects[rel]={"sha256":sha(f),"size":f.stat().st_size,
                      "needed":re.findall(r"\(NEEDED\).*?\[([^]]+)\]",dyn),
                      "relevant_undefined_symbols":[s for s in syms.splitlines() if " UND " in s and RELEVANT.search(s)],
                      "device_path_strings":sorted(set(s for s in strs.splitlines() if "/dev/" in s and RELEVANT.search(s)))}
    a.report.write_text(json.dumps({"status":"static-only-no-runtime-proof","objects":objects},indent=2,sort_keys=True)+"\n")
    print(a.report)
if __name__=="__main__":main()
