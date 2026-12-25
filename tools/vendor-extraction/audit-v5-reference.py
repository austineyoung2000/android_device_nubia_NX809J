#!/usr/bin/env python3
"""Compare rebuilt V5 ELF files only to exact hash-verified reference bytes."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import struct
import tarfile
import tempfile

spec = importlib.util.spec_from_file_location("runtime_audit", Path(__file__).with_name("audit-runtime.py"))
runtime = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runtime)


def digest(b):
    return hashlib.sha256(b).hexdigest()


def normalized_loads(path):
    data = bytearray(path.read_bytes())
    if data[:6] != b"\x7fELF\x02\x01":
        raise ValueError("Expected ELF64 little-endian")
    h = struct.unpack_from("<16sHHIQQQIHHHHHH", data)
    if h[2] != 183 or h[9] != 56 or h[11] != 64 or not 0 < h[12] < 65535 or not 0 <= h[13] < h[12]:
        raise ValueError("Unexpected AArch64 ELF tables")
    sections = [struct.unpack_from("<IIQQQQIIQQ", data, h[6]+n*h[11]) for n in range(h[12])]
    strings = sections[h[13]]
    names = data[strings[4]:strings[4]+strings[5]]
    notes = []
    for sec in sections:
        name = bytes(names[sec[0]:names.index(0, sec[0])])
        if name == b".note.gnu.build-id":
            if sec[1] != 7 or sec[4] + sec[5] > len(data) or not sec[5]:
                raise ValueError("Invalid build ID note")
            notes.append(sec)
    if len(notes) != 1:
        raise ValueError("Expected one GNU build ID note")
    note = notes[0]
    namesz, descsz, typ = struct.unpack_from("<III", data, note[4])
    if (namesz != 4 or typ != 3 or not descsz or data[note[4]+12:note[4]+16] != b"GNU\0"
            or 16+descsz > note[5]):
        raise ValueError("Malformed GNU build ID note")
    offset = note[4]+16
    # Normalize only the GNU build ID descriptor, not its headers/padding.
    data[offset:offset+descsz] = b"\0"*descsz
    loads = []
    for n in range(h[10]):
        typ, flags, off, va, pa, fs, ms, align = struct.unpack_from("<IIQQQQQQ", data, h[5]+n*h[9])
        if typ != 1:
            continue
        if off+fs > len(data):
            raise ValueError("Invalid PT_LOAD bounds")
        loads.append({"flags":flags,"offset":off,"vaddr":va,"paddr":pa,
                      "filesz":fs,"memsz":ms,"align":align,"sha256":digest(data[off:off+fs])})
    if not loads:
        raise ValueError("No loadable segments")
    return {"entry":h[4],"elf_flags":h[7],"segments":loads}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--contract", type=Path, required=True)
    ap.add_argument("--vendor", type=Path, required=True)
    ap.add_argument("--normal", type=Path, required=True)
    ap.add_argument("--archive", type=Path, action="append", default=[])
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    contract = json.loads(a.contract.read_text())
    results = {}
    with tempfile.TemporaryDirectory(prefix="nx809j-v5-reference-") as tmp:
        for rel, info in contract["files"].items():
            actual = a.vendor / rel
            expected = info["sha256"]
            result = {"expected":expected, "installed":runtime.sha(actual) if runtime.regular(actual) else None}
            results[rel] = result
            if result["installed"] == expected:
                result["status"] = "exact-byte-parity"
                continue
            if not runtime.regular(actual):
                result["status"] = "missing-candidate"
                continue
            normal = a.normal / rel
            ref = normal if runtime.regular(normal) and runtime.sha(normal) == expected else None
            if runtime.regular(normal):
                result["normal_sha256"] = runtime.sha(normal)
            result["reference_source"] = str(ref) if ref else None
            if ref is None:
                for archive in a.archive:
                    if not archive.is_file():
                        continue
                    with tarfile.open(archive, "r:*") as tar:
                        for member in tar:
                            if (not member.isfile() or Path(member.name).name != Path(rel).name
                                    or not 0 < member.size <= 16*1024*1024):
                                continue
                            with tar.extractfile(member) as f:
                                raw = f.read()
                            if digest(raw) == expected:
                                ref = Path(tmp) / Path(rel).name
                                ref.write_bytes(raw)
                                result["reference_source"] = str(archive)+":"+member.name
                                break
                    if ref is not None:
                        break
            if ref is None:
                result["status"] = "exact-contract-reference-unavailable"
                continue
            try:
                first, second = runtime.elf_sections(ref), runtime.elf_sections(actual)
                result["changed_allocated_sections"] = [n for n in sorted(first.keys()|second.keys()) if first.get(n)!=second.get(n)]
                result["normalized_pt_load_matches"] = normalized_loads(ref) == normalized_loads(actual)
                result["needed_matches"] = runtime.needed(ref) == runtime.needed(actual)
                result["exported_symbols_match"] = runtime.exported_symbols(ref) == runtime.exported_symbols(actual)
                if (result["normalized_pt_load_matches"] and result["needed_matches"]
                        and result["exported_symbols_match"]
                        and set(result["changed_allocated_sections"]) <= {".note.gnu.build-id"}):
                    result["status"] = "verified-reference-build-id-only-loaded-difference"
                else:
                    result["status"] = "reference-elf-difference-needs-review"
            except (OSError, ValueError, struct.error) as exc:
                result["status"] = "reference-elf-review-error"
                result["error"] = str(exc)
    report = {"status":"static-elf-reference-review-not-runtime-validation", "files":results,
              "all_exact_or_build_id_only_loaded_difference":all(
                  r["status"] in ("exact-byte-parity", "verified-reference-build-id-only-loaded-difference")
                  for r in results.values())}
    a.out.write_text(json.dumps(report, indent=2, sort_keys=True)+"\n")
    for rel, r in results.items():
        print(rel+":", r["status"])
    print("Report:", a.out)

if __name__ == "__main__":
    main()
