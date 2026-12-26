#!/usr/bin/env python3
"""Render the reviewed direct-rule CIL projection as inactive TE and a link harness.

The harness uses the exported native baseline, not a replacement for Soong.
Reject unexpected forms and unverified compatibility symbols.
"""
import argparse
import re
from pathlib import Path

TOKEN = r"[a-zA-Z0-9_\-]+"
VERSION = "_202604"
ALIASES = "nx809j_projection_"


def render(projection, public, mapping, versioned=False):
    public_names = set(re.findall(r"^\(typeattribute (" + TOKEN + VERSION + r")\)$", public, re.M))
    singleton = dict(re.findall(r"^\(typeattributeset (" + TOKEN + VERSION + r") \((" + TOKEN + r")\)\)$", mapping, re.M))
    aliases = {}
    decl = []
    memberships = []
    rules = []
    domains = []
    roletypes = set()
    types = set()
    counts = {}
    def symbol(s):
        if s.endswith(VERSION):
            if s not in public_names:
                raise ValueError("not public: " + s)
            return s if versioned else s[:-len(VERSION)]
        return s
    def operand(s):
        if s in aliases:
            members = aliases[s]
            for n in members:
                if n + VERSION not in public_names or singleton.get(n + VERSION) != n:
                    raise ValueError("historical alias not singleton: " + n)
            return "{ " + " ".join(symbol(n + VERSION) for n in members) + " }"
        return symbol(s)
    for line in projection.splitlines():
        line = line.strip()
        if not line:
            continue
        kind = line.split()[0][1:]
        counts[kind] = counts.get(kind, 0) + 1
        if m := re.fullmatch(r"\((type|typeattribute) (" + TOKEN + r")\)", line):
            k, name = m.groups()
            if name.startswith(ALIASES):
                if k != "typeattribute":
                    raise ValueError(line)
            else:
                decl.append(("attribute" if k == "typeattribute" else "type") + " " + name + ";")
                if k == "type":
                    types.add(name)
        elif m := re.fullmatch(r"\(typeattributeset (" + TOKEN + r") \((" + TOKEN + r"(?: " + TOKEN + r")*)\)\)", line):
            attr, members = m.groups()
            members = members.split()
            if attr.startswith(ALIASES):
                aliases[attr] = members
                continue
            for name in members:
                if name.endswith(VERSION):
                    if singleton.get(name) != name[:-len(VERSION)] or name not in public_names:
                        raise ValueError("non-singleton membership: " + name)
                    # An attribute cannot be used as the left-hand side of TE typeattribute.
                    name = name[:-len(VERSION)]
                memberships.append(f"typeattribute {name} {symbol(attr)};")
                if attr == "domain":
                    domains.append(name)
        elif m := re.fullmatch(r"\(roletype object_r (" + TOKEN + r")\)", line):
            roletypes.add(m[1])
        elif m := re.fullmatch(r"\((allow|dontaudit|neverallow) (" + TOKEN + r") (" + TOKEN + r") \((" + TOKEN + r") \((" + TOKEN + r"(?: " + TOKEN + r")*)\)\)\)", line):
            k, src, tgt, cls, perms = m.groups()
            # aliases occur before rules in the reviewed projection
            if any(x.startswith(ALIASES) and x not in aliases for x in (src, tgt)):
                raise ValueError(line)
            rules.append(f"{k} {operand(src)} {operand(tgt)}:{cls} {{ {perms} }};")
        elif m := re.fullmatch(r"\(typetransition ("+TOKEN+r") ("+TOKEN+r") ("+TOKEN+r") ("+TOKEN+r")\)", line):
            s,t,c,d=m.groups()
            rules.append(f"type_transition {operand(s)} {operand(t)}:{c} {symbol(d)};")
        elif m := re.fullmatch(r"\(allowx ("+TOKEN+r") ("+TOKEN+r") \(ioctl ("+TOKEN+r") \(\(range (0x[0-9a-f]+) (0x[0-9a-f]+)\)\)\)\)",line):
            s,t,c,lo,hi=m.groups()
            rules.append(f"allowxperm {operand(s)} {operand(t)}:{c} ioctl {{ {lo}-{hi} }};")
        else:
            raise ValueError("unsupported: " + line)
    if roletypes != types:
        raise ValueError("implicit object_r declarations differ")
    if set(aliases) != {ALIASES + i + "_202504" for i in ("proc","sysfs","untrusted_app")}:
        raise ValueError("unexpected historical aliases")
    return "\n".join(decl + memberships + rules) + "\n", domains, counts


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--projection",type=Path,required=True)
    p.add_argument("--public",type=Path,required=True)
    p.add_argument("--mapping",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--harness-baseline",type=Path)
    p.add_argument("--harness-output",type=Path)
    a=p.parse_args()
    args=[x.read_text() for x in (a.projection,a.public,a.mapping)]
    source, domains, counts=render(*args)
    a.output.write_text("# NX809J ONLY; INACTIVE review artifact. Not an Android policy build receipt.\n"+source)
    if a.harness_baseline:
        if not a.harness_output:
            p.error("--harness-output required")
        rendered,_,_=render(*args,versioned=True)
        base=a.harness_baseline.read_text()
        # Exporter expands role r to concrete domain names. Restore the new domains.
        role="role r types { "+" ".join(domains)+" };\n"
        # TE statements are inserted before the first access rule.
        i=base.index("\nallow ")+1
        # role statements occur later in the grammar (after access rules).
        j=base.index("\nrole r types ")+1
        if j <= i:
            raise ValueError("unexpected baseline ordering")
        a.harness_output.write_text(base[:i]+rendered+base[i:j]+role+base[j:])
    print(counts)

if __name__=="__main__":
    main()
