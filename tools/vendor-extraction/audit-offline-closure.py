#!/usr/bin/env python3
"""Read-only NX809J vendor ELF, init and VINTF evidence audit (not a boot test)."""
import argparse
from collections import Counter, defaultdict, deque
import hashlib
import errno
import importlib.util
import json
import os
from pathlib import Path
import posixpath
import re
import shlex
import stat
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

BASE = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("v5", BASE / "patches/rr-sm8850-experimental/native-display-v5.py")
v5 = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(v5)
STOCK_SHA = v5.NEW_VENDOR["sha256"]
FAILED_SHA = "d8cc3066e332ab8edcff9ae556ce69f2406ec926824934f6df593279a378c0c5"
FAILED_SIZE = 1347694592
PARTITIONS = ("system", "system_ext", "product", "odm", "vendor_dlkm", "system_dlkm")
MOUNT_DIRS = ("firmware_mnt", "bt_firmware", "soccp_firmware", "dsp", "vm-system")
QSPA_ROOT = "/vendor/bin/vendor.qti.qspa-service"


def need(ok, message):
    if not ok:
        raise ValueError(message)


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def parse_elf(text):
    def one(pattern):
        m = re.search(pattern, text, re.M)
        return m.group(1).strip() if m else ""
    result = {
        "class": one(r"^\s*Class:\s*(.*)$"), "machine": one(r"^\s*Machine:\s*(.*)$"),
        "type": one(r"^\s*Type:\s*(\S+)"),
        "interpreter": one(r"\[Requesting program interpreter:\s*([^\]]+)\]"),
        "soname": one(r"\(SONAME\).*?\[([^\]]+)\]"),
        "needed": re.findall(r"\(NEEDED\).*?\[([^\]]+)\]", text),
        "runpath": re.findall(r"\((?:RUNPATH|RPATH)\).*?\[([^\]]+)\]", text),
        "defined": set(), "undefined": set(),
    }
    need(result["class"] and result["machine"], "Invalid ELF headers")
    dynamic = False
    for line in text.splitlines():
        if line.startswith("Symbol table "):
            dynamic = "'.dynsym'" in line
        if not dynamic:
            continue
        parts = line.split(None, 7)
        if len(parts) != 8 or not re.fullmatch(r"\d+:", parts[0]):
            continue
        _, _, _, _, bind, vis, ndx, name = parts
        if bind not in ("GLOBAL", "WEAK", "UNIQUE") or vis not in ("DEFAULT", "PROTECTED"):
            continue
        name = re.sub(r"\s+\(\d+\)$", "", name)
        if ndx == "UND":
            if bind != "WEAK":
                result["undefined"].add(name)
        else:
            result["defined"].add(name.replace("@@", "@"))
            if "@@" in name:
                result["defined"].add(name.split("@@", 1)[0])
    return result


def inspect_elf(path, cache):
    digest = sha(path)
    if digest not in cache:
        proc = subprocess.run(["/usr/bin/readelf", "-W", "-h", "-l", "-d", "--dyn-syms", str(path)],
                              text=True, errors="replace", stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              env=dict(os.environ, LC_ALL="C"), timeout=90)
        need(proc.returncode == 0 and not proc.stderr.strip(), "readelf error: " + proc.stderr[:500])
        cache[digest] = parse_elf(proc.stdout)
    return dict(cache[digest], sha256=digest)


def label(path):
    try:
        return os.getxattr(path, "security.selinux", follow_symlinks=False).rstrip(b"\0").decode(errors="replace")
    except OSError as exc:
        if exc.errno in (errno.ENODATA, errno.EOPNOTSUPP):
            return None
        raise


def scan(root, partition, cache, *, external=False):
    """Never follow host symlinks; map path aliases in Android's namespace later."""
    result = {"paths": {}, "elf": {}, "errors": {}, "init": [], "vintf": [], "configs": {}}
    prefix = "/" + partition
    for folder, dirs, files in os.walk(root, followlinks=False, onerror=lambda exc: (_ for _ in ()).throw(exc)):
        for name in sorted(dirs + files):
            p = Path(folder) / name
            rel = p.relative_to(root).as_posix()
            key = prefix + "/" + rel
            st = p.lstat()
            metadata = {} if external else {"uid":st.st_uid, "gid":st.st_gid, "mode":stat.S_IMODE(st.st_mode), "label":label(p)}
            if stat.S_ISLNK(st.st_mode):
                result["paths"][key] = dict(metadata, kind="link", target=os.readlink(p))
                continue
            if stat.S_ISDIR(st.st_mode):
                result["paths"][key] = dict(metadata, kind="dir")
                continue
            if not stat.S_ISREG(st.st_mode):
                continue
            rec = dict(metadata, kind="file")
            result["paths"][key] = rec
            if rel.startswith("etc/init/") and rel.endswith(".rc"):
                result["init"].append((key, p))
            if rel == "etc/vintf/manifest.xml" or (rel.startswith("etc/vintf/manifest/") and rel.endswith(".xml")):
                result["vintf"].append((key, p))
            if rel.startswith("etc/") and ("linkerconfig" in rel or "ld.config" in rel or
                                            "public.libraries" in rel or "llndk.libraries" in rel):
                if st.st_size < 1024 * 1024:
                    result["configs"][key] = p.read_text(errors="replace")
            # No need to read large APK/APEX/firmware payloads in the external staging tree.
            if external and not (".so" in name or rel.startswith(("bin/", "lib/", "lib64/"))):
                continue
            try:
                with p.open("rb") as f:
                    if f.read(4) != b"\x7fELF":
                        continue
                result["elf"][key] = inspect_elf(p, cache)
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                result["errors"][key] = str(exc)
    return result


def merge(scans):
    out = {"paths": {}, "elf": {}, "errors": {}, "init": [], "vintf": [], "configs": {}}
    for scan_result in scans:
        for k in out:
            if isinstance(out[k], list):
                out[k].extend(scan_result[k])
            else:
                out[k].update(scan_result[k])
    return out


def normalize(path):
    p = posixpath.normpath(path)
    if p.startswith("/system/vendor/"):
        return "/vendor/" + p[len("/system/vendor/"):]
    if p.startswith("/system/system_ext/"):
        return "/system_ext/" + p[len("/system/system_ext/"):]
    if p.startswith("/system/product/"):
        return "/product/" + p[len("/system/product/"):]
    return p


def resolve_path(path, paths):
    """Resolve Android path aliases without resolving symlinks on the host."""
    path = normalize(path)
    seen = set()
    while path not in seen:
        seen.add(path)
        if not path.startswith("/"):
            return None
        parts = path.split("/")[1:]
        replacement = None
        for i in range(1, len(parts) + 1):
            current = "/" + "/".join(parts[:i])
            rec = paths.get(current, {})
            if rec.get("kind") == "link":
                target = rec["target"]
                if not target.startswith("/"):
                    target = posixpath.join(posixpath.dirname(current), target)
                replacement = normalize(posixpath.join(target, *parts[i:]))
                break
        if replacement is None:
            return path if path in paths else None
        path = replacement
    return None


def index(scan_result):
    out = defaultdict(set)
    for path, elf in scan_result["elf"].items():
        out[posixpath.basename(path)].add(path)
        if elf["soname"]:
            out[elf["soname"]].add(path)
    for path, rec in scan_result["paths"].items():
        if rec["kind"] != "link" or ".so" not in posixpath.basename(path):
            continue
        target = resolve_path(path, scan_result["paths"])
        if target in scan_result["elf"]:
            out[posixpath.basename(path)].add(target)
    return out


def compatible(consumer, provider):
    return (consumer["class"], consumer["machine"]) == (provider["class"], provider["machine"])


def options(name, consumer_path, consumer, scan_result, idx):
    if "/" in name:
        target = resolve_path(name, scan_result["paths"]) if name.startswith("/") else None
        paths = [target] if target else []
    else:
        paths = idx.get(name, ())
    return sorted(p for p in paths if p in scan_result["elf"] and
                  compatible(consumer, scan_result["elf"][p]))


def search_evidence(name, consumer_path, consumer, scan_result):
    # This is deliberately only local search-path evidence, not an Android namespace emulator.
    lib = "lib64" if consumer["class"] == "ELF64" else "lib"
    paths = ["/vendor/" + lib, "/odm/" + lib]
    for entry in consumer["runpath"]:
        for element in entry.split(":"):
            element = element.replace("${ORIGIN}", posixpath.dirname(consumer_path)).replace("$ORIGIN", posixpath.dirname(consumer_path))
            element = element.replace("${LIB}", lib).replace("$LIB", lib)
            if element.startswith("/") and "$" not in element:
                paths.append(normalize(element))
    return sorted({target for dirname in paths
                   if (target := resolve_path(posixpath.join(dirname, name), scan_result["paths"]))
                   in scan_result["elf"] and compatible(consumer, scan_result["elf"][target])})


def summarize_elf(elf):
    return {k: v for k, v in elf.items() if k not in ("defined", "undefined")}


def init_records(files):
    services, errors, imports = defaultdict(list), [], []
    for path, p in files:
        current = None
        try:
            lines = p.read_text(errors="strict").replace("\\\n", " ").splitlines()
            for line in lines:
                if not line.strip() or line.lstrip().startswith("#"):
                    continue
                if not line[0].isspace():
                    parts = shlex.split(line, comments=True)
                    current = None
                    if not parts:
                        continue
                    if parts[0] == "service" and len(parts) >= 3:
                        current = {"file": path, "executable": parts[2], "args": parts[3:], "options": []}
                        services[parts[1]].append(current)
                    elif parts[0] == "import" and len(parts) > 1:
                        imports.append({"file": path, "target": parts[1]})
                elif current is not None:
                    current["options"].append(line.strip())
        except (UnicodeError, ValueError, OSError) as exc:
            errors.append({"file": path, "error": str(exc)})
    return dict(services), imports, errors


def vintf_records(files):
    records, errors = defaultdict(list), []
    for path, p in files:
        try:
            root = ET.parse(p).getroot()
            for hal in root.findall("hal"):
                name = hal.findtext("name")
                if not name:
                    continue
                records[name].append({"file": path, "format": hal.get("format", "hidl"),
                                      "override": hal.get("override"),
                                      "versions": sorted(x.text or "" for x in hal.findall("version")),
                                      "fqnames": sorted(x.text or "" for x in hal.findall("fqname")),
                                      "interfaces": sorted((x.findtext("name") or "",
                                                            sorted(i.text or "" for i in x.findall("instance")))
                                                           for x in hal.findall("interface"))})
        except (ET.ParseError, OSError) as exc:
            errors.append({"file": path, "error": str(exc)})
    return dict(records), errors


def signatures(records):
    return sorted(json.dumps({k:v for k,v in r.items() if k != "file"}, sort_keys=True) for r in records)


def analyze(stock, candidate, external):
    a, b, e = index(stock), index(candidate), index(external)
    pre, cur = stock["elf"], candidate["elf"]
    missing, changed, outside = {}, [], {}
    stock_refs = defaultdict(set)
    for path, elf in pre.items():
        for name in elf["needed"]:
            for provider in options(name, path, elf, stock, a):
                stock_refs[provider].add(path)
    # All candidate consumers, including ones not present in stock.
    for path, elf in cur.items():
        for name in elf["needed"]:
            providers = options(name, path, elf, candidate, b)
            old = options(name, path, elf, stock, a)
            ext = options(name, path, elf, external, e)
            local = search_evidence(name, path, elf, candidate)
            seen = {"consumer": path, "needed": name, "stock_providers": old,
                    "candidate_providers": providers, "local_search_evidence": local,
                    "external_stage_providers": ext,
                    "same_stock_consumer_needed": name in pre.get(path, {}).get("needed", [])}
            if not providers:
                missing.setdefault(name, []).append(seen)
            elif not local:
                outside.setdefault(name, []).append(seen)
            # Compare stock exports actually imported by this consumer; not all ABI deltas.
            if old and providers and any(pre[x]["sha256"] != cur[y]["sha256"] for x in old for y in providers):
                imports = elf["undefined"]
                expected = set().union(*(pre[x]["defined"] for x in old))
                available = set().union(*(cur[y]["defined"] for y in providers))
                missing_symbols = sorted(imports & (expected - available))
                if missing_symbols:
                    changed.append(dict(seen, missing_stock_exports=missing_symbols,
                                        ambiguous=len(old) != 1 or len(providers) != 1))
    # All stock-only ELF paths, direct consumer evidence; no-NEEDED never means unused.
    missing_objects = {}
    for path, elf in pre.items():
        if path not in cur:
            missing_objects[path] = dict(summarize_elf(elf), stock_consumers=sorted(stock_refs[path]),
                                         candidate_same_name_providers=options(elf["soname"] or posixpath.basename(path), path, elf, candidate, b))
    # Recursive donor closure for QSPA and any omitted stock init executable.
    old_services, _, _ = init_records(stock["init"])
    roots = {QSPA_ROOT}
    roots.update(normalize(s["executable"]) for services in old_services.values() for s in services
                 if normalize(s["executable"]) in pre and normalize(s["executable"]) not in cur)
    closures = {}
    for root in sorted(roots):
        if root not in pre:
            continue
        queue, visited, gaps, symbol_gaps = deque([root]), set(), {}, []
        while queue:
            path = queue.popleft()
            if path in visited:
                continue
            visited.add(path)
            elf = pre[path]
            for name in elf["needed"]:
                old = options(name, path, elf, stock, a)
                providers = options(name, path, elf, candidate, b)
                if old and not providers:
                    gaps.setdefault(name, {"stock_providers": old, "consumers": []})["consumers"].append(path)
                if old and providers:
                    expected = set().union(*(pre[x]["defined"] for x in old))
                    available = set().union(*(cur[x]["defined"] for x in providers))
                    absent = sorted(elf["undefined"] & (expected-available))
                    if absent:
                        symbol_gaps.append({"consumer":path,"needed":name,"stock_providers":old,
                                            "candidate_providers":providers,"missing_stock_exports":absent})
                queue.extend(x for x in old if x not in visited)
        closures[root] = {"stock_vendor_elf_count": len(visited), "vendor_provider_gaps": gaps,
                          "stock_paths_absent_from_candidate": sorted(visited - cur.keys()),
                          "changed_provider_symbol_gaps":symbol_gaps}
    direct_gaps = {name:[edge for edge in edges if edge["stock_providers"]]
                   for name,edges in missing.items() if any(edge["stock_providers"] for edge in edges)}
    return {"no_same_arch_candidate_vendor_provider": missing,
            "stock_vendor_provider_gaps_for_candidate_consumers": direct_gaps,
            "nonstandard_vendor_search_evidence": outside,
            "changed_provider_missing_imported_stock_symbols": changed, "stock_only_elf_objects": missing_objects,
            "stock_service_dependency_closures": closures}


def module_hints(product, names):
    p = product / "module-info.json"
    if not p.is_file():
        return {"input": None, "matches": {}}
    try:
        data = json.loads(p.read_text())
    except (OSError, ValueError) as exc:
        return {"input": str(p), "error":str(exc), "matches":{}}
    if not isinstance(data, dict):
        return {"input":str(p),"error":"Unexpected module-info JSON shape","matches":{}}
    matches = {}
    for name in sorted(names):
        stem = name.removesuffix(".so")
        keys = [key for key in (name, stem, stem + ".vendor") if key in data]
        matches[name] = {key: {field: data[key].get(field) for field in ("path", "installed", "class")}
                         for key in keys}
    return {"input": str(p), "matches": matches}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("stock", "candidate", "product", "report"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--probe-product", type=Path)
    parser.add_argument("--linker-config", type=Path)
    parser.add_argument("--apex-paths", type=Path)
    a = parser.parse_args()
    need(os.geteuid() == 0 and int(os.environ.get("SUDO_UID", "0")) > 0, "Run from normal build account with sudo")
    need(a.product.name == "NX809J" and a.product.is_dir(), "Expected existing NX809J product staging tree")
    need(a.probe_product is None or a.probe_product.name == "NX809J", "Expected NX809J probe tree")
    need(a.report.parent.is_dir() and not os.path.lexists(a.report), "Report must be a new output file")
    stock, candidate = a.stock.resolve(strict=True), a.candidate.resolve(strict=True)
    need(stock.stat().st_size == v5.NEW_VENDOR["size"] and sha(stock) == STOCK_SHA, "Stock image pin differs")
    need(candidate.stat().st_size == FAILED_SIZE and sha(candidate) == FAILED_SHA, "Failed candidate image pin differs")
    need(os.access("/usr/bin/readelf", os.X_OK), "Host binutils readelf missing")
    cache = {}
    temp = Path(tempfile.mkdtemp(prefix="nx809j-offline-closure-", dir="/var/tmp"))
    try:
        with v5.mounted(stock, temp/"stock") as ar, v5.mounted(candidate, temp/"candidate") as br:
            print("Scanning stock ELF and filesystem metadata...", flush=True)
            s = scan(ar, "vendor", cache)
            print("Scanning failed vendor ELF and filesystem metadata...", flush=True)
            c = scan(br, "vendor", cache)
            ext_scans, external_roots = [], {}
            for name in PARTITIONS:
                root = a.product / name
                if root.is_dir() and not root.is_symlink():
                    print("Scanning available external staging partition:", name, flush=True)
                    external_roots[name] = str(root)
                    ext_scans.append(scan(root, name, cache, external=True))
            e = merge(ext_scans)
            print("Analyzing direct and recursive dependencies, init services and VINTF declarations...", flush=True)
            result = analyze(s, c, e)
            old_init, old_import, old_err = init_records(s["init"])
            new_init, new_import, new_err = init_records(c["init"])
            ext_init, _, ext_err = init_records(e["init"])
            old_hal, old_xml_err = vintf_records(s["vintf"])
            new_hal, new_xml_err = vintf_records(c["vintf"])
            ext_hal, ext_xml_err = vintf_records(e["vintf"])
            all_paths = dict(e["paths"], **c["paths"])
            result["init"] = {
                "stock_only_service_names": {k:v for k,v in old_init.items() if k not in new_init},
                "changed_same_name": {k: {"stock":old_init[k],"candidate":new_init[k]} for k in old_init.keys() & new_init.keys() if signatures(old_init[k]) != signatures(new_init[k])},
                "candidate_services_with_unlocated_executable": {k:[x for x in v if x["executable"].startswith("/") and resolve_path(x["executable"], all_paths) is None] for k,v in new_init.items() if any(x["executable"].startswith("/") and resolve_path(x["executable"], all_paths) is None for x in v)},
                "stock_duplicate_service_names": {k:v for k,v in old_init.items() if len(v)>1},
                "candidate_duplicate_service_names": {k:v for k,v in new_init.items() if len(v)>1},
                "external_same_name_hints": {k:ext_init[k] for k in old_init.keys()-new_init.keys() if k in ext_init},
                "stock_imports_not_in_candidate": [x for x in old_import if x not in new_import],
                "parse_errors": old_err+new_err+ext_err,
            }
            result["vintf"] = {
                "stock_only_hal_names": {k:v for k,v in old_hal.items() if k not in new_hal},
                "changed_same_name": {k:{"stock":old_hal[k],"candidate":new_hal[k]} for k in old_hal.keys() & new_hal.keys() if signatures(old_hal[k]) != signatures(new_hal[k])},
                "candidate_only_hal_names": {k:v for k,v in new_hal.items() if k not in old_hal},
                "external_same_name_hints": {k:ext_hal[k] for k in old_hal.keys()-new_hal.keys() if k in ext_hal},
                "parse_errors": old_xml_err+new_xml_err+ext_xml_err,
            }
            result["firmware_mount_dirs"] = {name:{"stock":s["paths"].get("/vendor/"+name), "candidate":c["paths"].get("/vendor/"+name)} for name in MOUNT_DIRS}
            result["missing_paths_by_category"] = dict(Counter(x.split("/")[2] for x in s["paths"].keys()-c["paths"].keys()))
            result["metadata_differences"] = {k:{"stock":s["paths"][k],"candidate":c["paths"][k]} for k in s["paths"].keys() & c["paths"].keys() if s["paths"][k]!=c["paths"][k]}
            result["v5"] = {}
            # Virtual reference selection for audit only: never overlay files on disk.
            pinned = {}
            for rel, expected in v5.PINS.items():
                ref = a.product / "vendor" / rel
                ref_hash = sha(ref) if ref.is_file() and not ref.is_symlink() and ref.resolve().is_relative_to((a.product/"vendor").resolve()) else None
                actual = c["elf"].get("/vendor/"+rel, {}).get("sha256")
                result["v5"][rel] = {"expected":expected,"candidate":actual,"working_stage":ref_hash,
                                     "exact_reference_available":expected in (actual,ref_hash)}
                path = "/vendor/"+rel
                if actual == expected:
                    pinned[path] = c["elf"][path]
                elif ref_hash == expected:
                    try:
                        pinned[path] = inspect_elf(ref, cache)
                    except (OSError,ValueError,subprocess.SubprocessError) as exc:
                        result["v5"][rel]["readelf_error"] = str(exc)
            virtual = dict(c, elf=dict(c["elf"], **pinned))
            virtual_index, stock_index, outside_index = index(virtual), index(s), index(e)
            pinned_closure = {}
            for path, elf in sorted(pinned.items()):
                queue, seen, edges = deque([path]), set(), []
                while queue:
                    consumer_path = queue.popleft()
                    if consumer_path in seen:
                        continue
                    seen.add(consumer_path)
                    consumer = virtual["elf"][consumer_path]
                    for name in consumer["needed"]:
                        providers = options(name, consumer_path, consumer, virtual, virtual_index)
                        old = options(name, consumer_path, consumer, s, stock_index)
                        external_providers = options(name, consumer_path, consumer, e, outside_index)
                        if not providers:
                            edges.append({"consumer":consumer_path,"needed":name,"stock_providers":old,
                                          "external_stage_providers":external_providers})
                        queue.extend(x for x in providers if x not in seen)
                pinned_closure[path] = {"vendor_elf_count":len(seen),"no_candidate_vendor_provider":edges}
            result["pinned_v5_virtual_dependency_closure"] = pinned_closure
            result["config_inputs"] = {"stock_vendor":s["configs"],"candidate_vendor":c["configs"],"external_staged":e["configs"]}
            if a.linker_config and a.linker_config.is_file():
                result["config_inputs"]["working_phone_linkerconfig"] = a.linker_config.read_text(errors="replace")
            if a.apex_paths and a.apex_paths.is_file():
                paths = sorted(set(p.strip() for p in a.apex_paths.read_text(errors="replace").splitlines() if p.startswith("/apex/")))
                result["working_phone_apex_path_hints"] = {name:[p for p in paths if posixpath.basename(p)==name] for name in result["no_same_arch_candidate_vendor_provider"] if any(posixpath.basename(p)==name for p in paths)}
            names = set(result["no_same_arch_candidate_vendor_provider"]) | {posixpath.basename(k) for k in result["stock_only_elf_objects"]}
            result["module_info_hints"] = {
                "probe": module_hints(a.probe_product, names) if a.probe_product else None,
                "working": module_hints(a.product, names),
            }
            result["elf_scan_errors"] = {"stock":s["errors"],"candidate":c["errors"],"external_stage":e["errors"]}
            result["elf_counts"] = {"stock":len(s["elf"]),"candidate":len(c["elf"]),"external_stage":len(e["elf"])}
            result["external_roots"] = external_roots
            result["input_sha256"] = {"stock":STOCK_SHA,"candidate":FAILED_SHA}
        need(sha(stock)==STOCK_SHA and sha(candidate)==FAILED_SHA, "Inputs changed")
        result["status"] = "offline-dependency-evidence-not-boot-validated"
        result["limitations"] = ["Staging trees are not final OTA images; external provider matches are hints only.",
            "Names, architecture, DT_NEEDED and dynamic symbol evidence do not emulate Android linker namespace access or prove ABI behavior.",
            "Weak symbols, dlopen, plugins, Binder RPC, APEX payloads without a live inventory, kernel/firmware and runtime policy cannot be proven by this audit.",
            "Missing VINTF declarations require review against the actual system compatibility matrix; do not restore blindly.",
            "No source changes, image generation, signing, flashing or boot validation performed by this tool.",
            "V5 virtual selection is an in-memory ELF graph using exact pinned reference hashes, not a modified filesystem."]
        result["summary"] = {k:len(result[k]) for k in ("no_same_arch_candidate_vendor_provider","stock_vendor_provider_gaps_for_candidate_consumers","nonstandard_vendor_search_evidence","changed_provider_missing_imported_stock_symbols","stock_only_elf_objects","stock_service_dependency_closures")}
        result["summary"]["scan_errors"] = sum(len(v) for v in result["elf_scan_errors"].values())
        result["summary"]["init_parse_errors"] = len(result["init"]["parse_errors"])
        result["summary"]["vintf_parse_errors"] = len(result["vintf"]["parse_errors"])
        receipt = temp/"closure-report.json"
        receipt.write_text(json.dumps(result, indent=2, sort_keys=True)+"\n")
        v5.export_new(receipt, a.report.absolute(), int(os.environ["SUDO_UID"]), int(os.environ["SUDO_GID"]))
        print(json.dumps(result["summary"], indent=2), flush=True)
        print("Report:", a.report, flush=True)
        return 0
    finally:
        if any(os.path.ismount(temp/name) for name in ("stock","candidate")):
            print("Mount remains active, inspect:", temp, file=sys.stderr)
        else:
            import shutil
            shutil.rmtree(temp)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        sys.exit("STOP: "+str(exc))
