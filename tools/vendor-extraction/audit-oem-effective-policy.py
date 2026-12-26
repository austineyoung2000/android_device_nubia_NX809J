#!/usr/bin/env python3
"""Compare concrete access-vector tuples involving the projection's new types.

The compiled binary comparator intentionally does not assert full policy
equivalence (named transitions, roles, constraints, old-only rules, etc.).
"""
import argparse
import collections
import hashlib
import json
import re
import subprocess
import tempfile
from pathlib import Path


def canonical(lines):
    rules=set()
    xperms={}
    for line in lines:
        line=line.rstrip("\n")
        if "\tioctl:" in line:
            key,mask=line.rsplit(":",1)
            xperms[key]=xperms.get(key,0)|int(mask,16)
        else:
            rules.add(line)
    rules.update(k+":"+format(v,"064x") for k,v in xperms.items())
    return rules


def read(dumper, policy, types):
    p=subprocess.Popen([str(dumper),str(policy),str(types)],stdout=subprocess.PIPE,text=True)
    entries=canonical(p.stdout)
    if p.wait():
        raise RuntimeError(f"binary dump failed: {policy}")
    return entries


def digest(rules):
    h=hashlib.sha256()
    for x in sorted(rules):
        h.update((x+"\n").encode())
    return h.hexdigest()


def main():
    p=argparse.ArgumentParser()
    for flag in ("dumper","strict","source","projection","output"):
        p.add_argument("--"+flag,type=Path,required=True)
    a=p.parse_args()
    types=sorted(set(re.findall(r"^\(type ([^ )]+)\)$",a.projection.read_text(),re.M)))
    if not types:raise ValueError("empty type scope")
    with tempfile.TemporaryDirectory() as tmp:
        names=Path(tmp)/"types"
        names.write_text("\n".join(types)+"\n")
        x,y=read(a.dumper,a.strict,names),read(a.dumper,a.source,names)
    missing=x-y
    extra=y-x
    result={"scope_types":len(types),"strict_count":len(x),"source_count":len(y),
            "strict_sha256":digest(x),"source_sha256":digest(y),"missing":len(missing),"extra":len(extra),
            "missing_kind":dict(collections.Counter(r.split("\t")[0] for r in missing)),
            "extra_kind":dict(collections.Counter(r.split("\t")[0] for r in extra)),
            "missing_examples":sorted(missing)[:12],"extra_examples":sorted(extra)[:12],
            "status":"not-equivalent" if missing or extra else "scoped-tuples-match-not-full-equivalence"}
    a.output.write_text(json.dumps(result,indent=2,sort_keys=True)+"\n")
    print(json.dumps(result,indent=2,sort_keys=True))
if __name__=="__main__":main()
