#!/usr/bin/env python3
"""Read-only NX809J split-policy link test against existing RR platform staging.

Models the *fallback* compiler input selection in RR init/selinux.cpp. It
does not replace the policy, change enforcement, or build Android.
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile

STOCK = "cfa2b38c8a330f2b2fd06ad550d6eb61191c13c55503e825c89287bc09eab5fa"
FAILED = "d8cc3066e332ab8edcff9ae556ce69f2406ec926824934f6df593279a378c0c5"
PARTITIONS = {"system": "plat", "system_ext": "system_ext", "product": "product"}


def need(value, message):
    if not value:
        raise ValueError(message)


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def version(path):
    value = path.read_text().strip()
    need(value in {"202504", "202604"}, "Unexpected policy version: " + str(path))
    return value


def policy_binary_version(path):
    # Kernel SELinux policy header: magic, string length, "SE Linux", version.
    with path.open("rb") as f:
        header = f.read(64)
    magic, size = struct.unpack_from("<II", header)
    need(magic == 0xf97cff8c and size == 8 and header[8:16] == b"SE Linux",
         "Unexpected precompiled SELinux policy header: " + str(path))
    value, = struct.unpack_from("<I", header, 8+size)
    need(15 <= value <= 40, "Unexpected policydb version")
    return value


def inputs(product, vendor):
    vs = vendor/"etc/selinux"
    mapping = version(vs/"plat_sepolicy_vers.txt")
    genfs = version(vs/"genfs_labels_version.txt")
    system = product/"system/etc/selinux"
    files = []
    def add(p, required=False):
        if p.is_file():
            files.append(p)
        elif required:
            raise FileNotFoundError(p)
    add(system/"plat_sepolicy.cil", True)
    add(system/"mapping"/(mapping+".cil"), True)
    add(system/"mapping"/(mapping+".compat.cil"))
    for partition in ("system_ext","product"):
        root = product/partition/"etc/selinux"
        add(root/(partition+"_sepolicy.cil"), True)  # known staged RR inputs
        add(root/"mapping"/(mapping+".cil"), True)
        if partition == "system_ext":
            add(root/"mapping"/(mapping+".compat.cil"))
    add(vs/"plat_pub_versioned.cil", True)
    add(vs/"vendor_sepolicy.cil", True)
    add(product/"odm/etc/selinux/odm_sepolicy.cil", True)
    add(system/("plat_sepolicy_genfs_"+genfs+".cil"), True)
    return mapping, genfs, files


def cache_status(product, vendor):
    candidates = [product/"odm/etc/selinux/precompiled_sepolicy",
                  vendor/"etc/selinux/precompiled_sepolicy"]
    chosen = next((p for p in candidates if p.is_file()), None)
    if chosen is None:
        return {"path": None, "hashes_match": False, "checks": {}}
    checks = {}
    for part, prefix in PARTITIONS.items():
        suffix = prefix+"_sepolicy_and_mapping.sha256"
        actual = product/part/"etc/selinux"/suffix
        cached = Path(str(chosen)+"."+suffix)
        a = actual.read_text().splitlines()[0] if actual.is_file() and actual.stat().st_size else None
        b = cached.read_text().splitlines()[0] if cached.is_file() and cached.stat().st_size else None
        checks[part] = {"platform_id":a, "cached_id":b,
                        "match":(not actual.exists() and not cached.exists()) or bool(a and a == b)}
    return {"path":str(chosen), "sha256":sha(chosen),
            "policydb_version":policy_binary_version(chosen),
            "hashes_match":all(x["match"] for x in checks.values()), "checks":checks}


def run_link(secilc, files, ver, output, runtime):
    args = [str(secilc), str(files[0]), "-m", "-M", "true", "-G"]
    # The installed RR init already uses -N in its fallback compiler.
    # This read-only diagnostic mirrors it *only* in the second link test.
    # The strict test below omits -N; no on-device enforcement is changed.
    if runtime:
        args.append("-N")
    args += ["-c", str(ver), "-o", str(output), "-f", os.devnull]
    args += [str(p) for p in files[1:]]
    p = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       text=True, errors="replace", timeout=180)
    return {"exit":p.returncode, "log":p.stdout,
            "output_sha256":sha(output) if p.returncode == 0 and output.is_file() else None}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--stock", type=Path, required=True)
    p.add_argument("--candidate", type=Path, required=True)
    p.add_argument("--product", type=Path, required=True)
    p.add_argument("--secilc", type=Path, required=True)
    p.add_argument("--policy-version", type=int,
                   help="Specify init's SEPOLICY_VERSION if no cached policy is available")
    a = p.parse_args()
    need(sha(a.stock)==STOCK and sha(a.candidate)==FAILED, "Input image digest mismatch")
    need(a.product.name=="NX809J" and a.secilc.is_file() and os.access(a.secilc,os.X_OK),
         "Missing existing NX809J staging or host secilc")
    spec = importlib.util.spec_from_file_location("v5",
           Path(__file__).resolve().parents[2]/"patches/rr-sm8850-experimental/native-display-v5.py")
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    temp = Path(tempfile.mkdtemp(prefix="nx809j-policy-link-", dir="/var/tmp"))
    result = {"status":"offline-stage-policy-link-only", "product":str(a.product),
              "limitations":["Platform and ODM are existing RR staging, not verified live partitions.",
                             "No service transition, runtime AVC, VINTF or boot proof.",
                             "Cache matching is modeled from staging; a binary digest mismatch alone is not a semantic policy difference."]}
    try:
        with mod.mounted(a.stock,temp/"stock") as stock, mod.mounted(a.candidate,temp/"candidate") as candidate:
            for name, root in (("stock",stock),("candidate",candidate)):
                mapping, genfs, files = inputs(a.product,root)
                cache = cache_status(a.product,root)
                ver = a.policy_version or cache.get("policydb_version")
                need(ver, "No precompiled policy version available; specify --policy-version after checking init")
                entry = {"mapping_version":mapping,"genfs_version":genfs,
                         "policydb_version":ver, "cache":cache,
                         "inputs":{str(p):sha(p) for p in files}}
                result[name]=entry
                print(name+": linking existing CIL inputs (strict and RR init fallback)",flush=True)
                entry["strict"] = run_link(a.secilc,files,ver,temp/(name+"-strict"),False)
                entry["runtime_fallback"] = run_link(a.secilc,files,ver,temp/(name+"-runtime"),True)
        print(json.dumps(result,indent=2,sort_keys=True))
    finally:
        if not any(os.path.ismount(temp/x) for x in ("stock","candidate")):
            shutil.rmtree(temp)
        else:
            print("Mount left active, inspect before cleanup: "+str(temp))


if __name__ == "__main__":
    main()
