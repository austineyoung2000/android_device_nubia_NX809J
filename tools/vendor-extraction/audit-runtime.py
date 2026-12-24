#!/usr/bin/env python3
"""Read-only ELF and provider audit for the isolated NX809J source vendor build."""
import argparse
from collections import defaultdict
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess

def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def readelf(path, *flags):
    r = subprocess.run(["readelf", *flags, str(path)], capture_output=True, text=True,
                       env=dict(os.environ, LC_ALL="C"))
    if r.returncode:
        raise ValueError(f"readelf failed for {path}: {r.stderr.strip()}")
    return r.stdout

def needed(path):
    return re.findall(r"\(NEEDED\).*?\[([^\]]+)\]", readelf(path, "-d"))

def exported_symbols(path):
    """Visible dynamic definitions; not proof of all JNI/runtime compatibility."""
    symbols = set()
    for line in readelf(path, "--dyn-syms", "--wide").splitlines():
        fields = line.split(None, 7)
        if (len(fields) != 8 or not fields[0].endswith(":") or
                not fields[0][:-1].isdigit()):
            continue
        _, _, _, typ, bind, vis, ndx, name = fields
        if bind in ("GLOBAL", "WEAK", "UNIQUE") and vis in ("DEFAULT", "PROTECTED") and ndx != "UND":
            # readelf may print a trailing version index; retain symbol version.
            symbols.add(re.sub(r"\s+\([0-9]+\)$", "", name))
    return symbols

def elf_sections(path):
    data = path.read_bytes()
    if data[:6] != b"\x7fELF\x02\x01":
        raise ValueError(f"Expected little-endian ELF64: {path}")
    h = struct.unpack_from("<16sHHIQQQIHHHHHH", data)
    if h[2] != 183:
        raise ValueError(f"Expected AArch64 ELF: {path}")
    shoff, shsize, count, stridx = h[6], h[11], h[12], h[13]
    if shsize != 64 or not 0 < count < 65535 or not 0 <= stridx < count:
        raise ValueError(f"Unexpected ELF section table: {path}")
    table = [struct.unpack_from("<IIQQQQIIQQ", data, shoff+i*shsize) for i in range(count)]
    names = table[stridx]
    strings = data[names[4]:names[4]+names[5]]
    result = {}
    for item in table:
        name, typ, flags, addr, offset, size, *_ = item
        if not flags & 2:  # SHF_ALLOC, i.e. loaded into process address space.
            continue
        end = strings.index(b"\0", name)
        key = strings[name:end].decode("ascii")
        if key in result:
            raise ValueError(f"Repeated ELF section: {path}: {key}")
        if typ != 8 and offset + size > len(data):
            raise ValueError(f"Invalid section bounds: {path}: {key}")
        result[key] = {"size": size, "address": addr, "flags": flags,
                       "sha256": None if typ == 8 else hashlib.sha256(data[offset:offset+size]).hexdigest()}
    return result

def regular(p):
    return p.is_file() and not p.is_symlink()

def index_libs(root):
    result = defaultdict(list)
    if not root.is_dir():
        return result
    for folder, dirs, files in os.walk(root, followlinks=False):
        for name in files:
            p = Path(folder) / name
            if (name.endswith(".so") or ".so." in name) and regular(p):
                result[name].append(p)
    return result

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--normal", type=Path, default=Path("out/target/product/NX809J"))
    ap.add_argument("--probe", type=Path, default=Path("out/nx809j-source-vendor-probe/target/product/NX809J"))
    a = ap.parse_args()
    work, normal, probe = map(Path.resolve, (a.work, a.normal, a.probe))
    inv = json.loads((work/"inventory.json").read_text())
    stock = Path(inv["raw_dump_path"])/"vendor"
    contract = json.loads((work/"source-root/vendor/nubia/NX809J/native-display-v5.json").read_text())
    report_dir = work/"installed-audit"
    report_dir.mkdir(exist_ok=True)
    stage = probe/"vendor"
    if not stage.is_dir() or not stock.is_dir():
        raise SystemExit("Missing probe vendor stage or verified raw stock dump")
    roots = {"stock_vendor": stock, "normal_vendor": normal/"vendor", "probe_vendor": stage}
    indices = {label: index_libs(root) for label,root in roots.items()}
    interesting = list(contract["files"]) + [
        "bin/hw/vendor.qti.hardware.display.allocator-service",
        "bin/hw/vendor.qti.hardware.display.demura-service",
        "lib64/vendor.qti.hardware.display.snapalloc-impl.so",
        "lib64/android.hardware.usb-V3-ndk.so",
        "lib64/libvndfwk_detect_jni.qti.so",
        "lib64/libvndfwk_detect_jni.qti_vendor.so",
    ]
    binary_report = {}
    for rel in interesting:
        entry = {}
        deps = set()
        sections = {}
        for label,root in roots.items():
            f = root/rel
            if not regular(f):
                entry[label] = None
                continue
            try:
                libs = needed(f)
                deps.update(libs)
                sections[label] = elf_sections(f)
                entry[label] = {"sha256":sha(f), "size":f.stat().st_size, "needed":libs,
                                "allocated_sections":sections[label],
                                "build_id":re.findall(r"Build ID:\s*(\w+)", readelf(f,"-n"))}
            except ValueError as exc:
                entry[label] = {"error":str(exc)}
        if rel == "lib64/libvndfwk_detect_jni.qti.so" and all(regular(roots[k]/rel) for k in ("stock_vendor","probe_vendor")):
            try:
                stock_exports, rr_exports = (exported_symbols(roots[k]/rel) for k in ("stock_vendor","probe_vendor"))
                entry["source_cne_abi_review"] = {
                    "stock_exports": len(stock_exports), "rr_exports": len(rr_exports),
                    "stock_exports_not_in_rr": sorted(stock_exports - rr_exports),
                    "rr_exports_not_in_stock": sorted(rr_exports - stock_exports),
                    "stock_soname": re.findall(r"\(SONAME\).*?\[([^\]]+)\]", readelf(roots["stock_vendor"]/rel,"-d")),
                    "rr_soname": re.findall(r"\(SONAME\).*?\[([^\]]+)\]", readelf(roots["probe_vendor"]/rel,"-d")),
                    "status": "review-only",
                }
            except ValueError as exc:
                entry["source_cne_abi_review"] = {"error": str(exc)}
        if rel in contract["files"]:
            entry["expected_v5_sha256"] = contract["files"][rel]["sha256"]
        if {"normal_vendor","probe_vendor"} <= sections.keys():
            first,second = sections["normal_vendor"],sections["probe_vendor"]
            entry["different_allocated_sections"] = [
                k for k in sorted(first.keys()|second.keys()) if first.get(k)!=second.get(k)]
        entry["dependency_providers"] = {
            n:{label:[{"path":str(f.relative_to(roots[label])), "sha256":sha(f)} for f in indices[label].get(n,[])]
               for label in roots} for n in sorted(deps)
        }
        binary_report[rel] = entry
        print(rel, "normal/probe changed mapped sections:",
              ", ".join(entry.get("different_allocated_sections",[])) or "none or unavailable", flush=True)

    # Identify direct ELF consumers of omitted stock libraries. This is a
    # basename triage, not runtime namespace resolution or a symbol ABI proof.
    missing = set((report_dir/"missing-stock-paths.txt").read_text().splitlines())
    missing_so = {Path(p).name for p in missing if p.endswith(".so") or ".so." in p}
    references = defaultdict(list)
    errors = []
    for base,dirs,files in os.walk(stage,followlinks=False):
        for name in files:
            f = Path(base)/name
            if not regular(f):
                continue
            with f.open("rb") as stream:
                if stream.read(4)!=b"\x7fELF":
                    continue
            try:
                for lib in needed(f):
                    if lib in missing_so:
                        references[lib].append(str(f.relative_to(stage)))
            except ValueError as exc:
                errors.append(str(exc))
    out = {"status":"read-only-stage-audit-not-runtime-validated",
           "display_and_cne":binary_report,
           "missing_stock_elf_direct_consumers":dict(sorted(references.items())),
           "readelf_errors":errors,
           "limitations":"Stock and vendor-stage provider hashes only. APEX/system/ODM runtime resolution, linker namespaces, dlopen, symbol ABI and final filesystem/SELinux/VINTF are not validated."}
    result = report_dir/"runtime-elf-audit.json"
    result.write_text(json.dumps(out,indent=2,sort_keys=True)+"\n")
    print("Missing stock library names referenced by stage ELF:",len(references))
    print("Written:",result)

if __name__=="__main__":
    main()
