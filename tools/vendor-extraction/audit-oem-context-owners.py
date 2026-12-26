#!/usr/bin/env python3
"""Classify held OEM contexts using existing snapshots only; no policy changes."""
import argparse
import json
import re
from pathlib import Path


def section(text, title):
    start = f"===== {title} =====\n"
    if start not in text:
        raise ValueError(f"missing snapshot section: {title}")
    return text.split(start, 1)[1].split("\n===== ", 1)[0]


def parse_registrations(text):
    aidl_section = section(text, "AIDL SERVICES")
    aidl = set(re.findall(r"(?m)^\d+\s+(\S+): \[", aidl_section))
    counts = re.search(r"(?m)^Found (\d+) services:", aidl_section)
    if not counts or len(aidl) != int(counts[1]):
        raise ValueError("AIDL capture incomplete or duplicated")
    binderized = section(text, "HIDL SERVICES").split("| All HIDL interfaces getService()", 1)[0]
    hidl = set(re.findall(r"([\w.]+)@[\d.]+(::\w+)/\S+", binderized))
    return aidl, {a+b for a, b in hidl}


def genfs_rows(text):
    # Context records in the captured CIL are single-line. Explicit class
    # selectors are kept separately (never conflate them with generic entries).
    expr = r'^\(genfscon (\S+) ("(?:[^"\\]|\\.)*")\s+(?:(\w+)\s+)?\(\S+\s+\S+\s+(\S+)\s+'
    return [(fs,json.loads(path),cls,typ) for fs,path,cls,typ in re.findall(expr,text,re.M)]


def ancestor_matches(rows, fs, path, cls):
    # Kernel genfs uses longest prefix; include class-specific entries
    # conservatively when class is not known from the snapshot.
    return sorted((r for r in rows if r[0]==fs and path.startswith(r[1]) and
                   (not r[2] or not cls or cls==r[2])),key=lambda r:len(r[1]),reverse=True)


def init_hits(root, selector, exact):
    hits=[]
    # Property references in init syntax only, not arbitrary substrings.
    for f in sorted(root.rglob("*.rc")):
        for no,line in enumerate(f.read_text(errors="replace").splitlines(),1):
            if line.lstrip().startswith("#"):
                continue
            names=re.findall(r'\bproperty:([\w.-]+)=|\bsetprop\s+([\w.-]+)|\$\{([\w.-]+)(?::-[^}]*)?\}',line)
            for tup in names:
                name=next(x for x in tup if x)
                if name==selector or (not exact and name.startswith(selector)):
                    hits.append({"rc":str(f.relative_to(root)),"line":no,"property":name})
    return hits


def main():
    p=argparse.ArgumentParser()
    for flag in ("inventory","effective","snapshot","init","native-vendor","native-odm","platform","output"):
        p.add_argument("--"+flag,required=True,type=Path)
    a=p.parse_args()
    r=json.loads(a.effective.read_text())["reviews"]
    inv=json.loads(a.inventory.read_text())["profiles"]["staged"]["genfs_inventory"]
    aidl,hidl=parse_registrations(a.snapshot.read_text())
    native_paths=[a.native_vendor/"vendor_sepolicy.cil",a.native_odm/"odm_sepolicy.cil"]
    native_paths+=sorted(a.platform.glob("*/etc/selinux/*_sepolicy.cil"))
    # Include genfs compatibility inputs selected for the 202604 policy.
    native_paths+=sorted(a.platform.glob("*/etc/selinux/*/202604.cil"))
    native_paths+=sorted(a.platform.glob("*/etc/selinux/*_genfs_202604.cil"))
    native=[]
    for f in native_paths:
        if f.is_file():native.extend(genfs_rows(f.read_text()))
    result={"status":"diagnostic-only","services":[],"properties":[],"genfs":[]}
    for kind,registered in (("service_contexts",aidl),("hwservice_contexts",hidl)):
        for x in r[kind]:
            name=x["selector"]
            result["services"].append({"kind":kind,"selector":name,"donor_type":x["donor_type"],
                "registered_at_capture":name in registered,"native_overlaps":x["overlaps"],
                "decision":"preserve-working-registration" if name in registered else "hold-no-registration-evidence"})
    for x in r["property_contexts"]:
        parts=x["donor_entry"].split()
        exact=len(parts)>2 and parts[2]=="exact"
        hits=init_hits(a.init,x["selector"],exact)
        result["properties"].append({"selector":x["selector"],"match":"exact" if exact else "prefix",
             "donor_type":x["donor_type"],"init_references":hits,"native_overlaps":x["overlaps"],
             "decision":"hold-init-owner-and-property-compiler-validation" if hits else "hold-no-observed-property-reference"})
    for x in inv:
        path=json.loads(x["path"])
        matches=ancestor_matches(native,x["filesystem"],path,x["class"])
        result["genfs"].append(dict(x,native_longest_prefixes=[m for m in matches if len(m[1])==len(matches[0][1])],
             decision="hold-no-live-node-and-domain-label-proof"))
    a.output.write_text(json.dumps(result,indent=2,sort_keys=True)+"\n")
    print("Services registered",sum(x["registered_at_capture"] for x in result["services"]),"/",len(result["services"]))
    print("Properties referenced by init",sum(bool(x["init_references"]) for x in result["properties"]),"/",len(result["properties"]))
    print("Genfs with native ancestor",sum(bool(x["native_longest_prefixes"]) for x in result["genfs"]),"/",len(result["genfs"]))
if __name__=="__main__":main()
