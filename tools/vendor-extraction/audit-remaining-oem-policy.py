#!/usr/bin/env python3
"""NX809J remaining OEM label/domain diagnostics. Never installs policy."""
import argparse
import importlib.util
import json
from pathlib import Path
import tempfile
import re
from collections import defaultdict
import subprocess

import boot_contract_policy as contract

spec = importlib.util.spec_from_file_location(
    "projection", Path(__file__).with_name("audit-oem-policy-projection.py"))
projection = importlib.util.module_from_spec(spec)
spec.loader.exec_module(projection)

# Explicit reviewed donor domains and the direct missing resource dependencies.
# These are diagnostic projections, not authorization to add any access.
GROUPS = {
    "vendorapdpswitch": ("vendorapdpswitch vendorapdpswitch_exec", "vendor_apdpswitch_prop vendor_logctrl_prop"),
    "camerahalvs": ("camerahalvs camerahalvs_exec", "chvsfirstboot_prop"),
    "check_qc_keybox": ("check_qc_keybox check_qc_keybox_exec",
        "factoryinfo_persist_file ftmd_default_prop hdcp_data_file keybox_data_file license_data_file omadm_data_file sys_proc sysfs_ftmmod_file sysfs_usbscript tcpip_debug_prop telephony_prop vendor_emmcid_prop vendor_feature_prop vendor_jsonweb_system_prop zte_nfc_device zte_securechip_device"),
    "vendor_acoustic_default": ("vendor_acoustic_default vendor_acoustic_default_exec vendor_acoustic vendor_acoustic_server vendor_acoustic_client vendor_acoustic_service",
        "aimodel_vendor_data_file vendor_acoustic_prop vendor_feature_prop vendor_llm_ossjson_prop vendor_llm_prop vendor_logctrl_prop"),
    "alipayServiced": ("alipayServiced alipayServiced_exec alipayServiced_server", "goodix_aidl_service thp_vendor_data_file hal_ifaa_hwservice"),
    "init-ssdaemon_vendor-sh": ("init-ssdaemon_vendor-sh init-ssdaemon_vendor-sh_exec", "vendor_feature_prop"),
    "ltm": ("ltm ltm_exec", ""),
    "odm_tsc": ("odm_tsc odm_tsc_exec", "gx_fpd_device syna_proc thp_vendor_data_file touchhal_service vendor_fingerprint_test_prop"),
    "zte_qrtrlookup": ("zte_qrtrlookup zte_qrtrlookup_exec", ""),
    "smartpa_cali": ("smartpa_cali smartpa_cali_exec", "smartpa_cali_data_file smartpa_cali_device vendor_smartpa_prop"),
    "ssdaemon_vendor": ("ssdaemon_vendor ssdaemon_vendor_exec hal_subsys hal_subsys_client hal_subsys_server",
        "aimodel_persist_file factoryinfo_persist_file omadm_data_file sysfs_beidou_file sysfs_sar tracer vendor_bdsms_hsuart_dev vendor_emmcid_prop vendor_logctrl_prop vendor_rchip_prop vendor_rf_aging_prop vendor_rf_selftest_prop vendor_sensor_prop vendor_subsys_vendor_data_file vendor_ttrpc_hsuart_dev hal_subsys_hwservice hal_subsys_service"),
    "variantidBin": ("variantidBin variantidBin_exec", "vendor_transform_varaint_prop"),
    "zsubdiagcallback": ("zsubdiagcallback zsubdiagcallback_exec", ""),
    "zte_rf_diag": ("zte_rf_diag zte_rf_diag_exec", ""),
    "zte_ftm": ("zte_ftm zte_ftm_exec", ""),
    "zte_ldd_test": ("zte_ldd_test zte_ldd_test_exec", "sys_proc vendor_feature_prop vendor_fingerprint_id_prop vendor_lddtest_prop"),
}
# Prioritize normal boot/late-start services before feature- or factory-triggered
# services, but treat stopped oneshots as potentially executed earlier.
NORMAL_BOOT = {"variantidBin", "camerahalvs", "init-ssdaemon_vendor-sh", "alipayServiced"}
DISPLAY_CAMERA = {"camerahalvs", "ltm", "odm_tsc", "alipayServiced"}
SECURITY_DIAGNOSTIC = {"check_qc_keybox", "vendorapdpswitch", "variantidBin", "zte_ftm"}
PATHS = {
    "variantidBin": "bin/variantid", "vendor_acoustic_default": "bin/hw/vendor.zte.acoustic-service",
    "alipayServiced": "bin/hw/vendor.zte.fingerprint.ifaaaidl-service",
    "init-ssdaemon_vendor-sh": "bin/init.ssdaemon_vendor.sh",
    "check_qc_keybox": "bin/check_qc_keybox.sh", "vendorapdpswitch": "bin/apdpswitch",
    "zte_qrtrlookup": "bin/qrtr-lookup", "zsubdiagcallback": "bin/zte_diag_callback",
    "zte_rf_diag": "bin/zte_diag_rf_selftest_callback",
}



CONTEXT_FILES = ("vendor_file_contexts", "vendor_property_contexts",
                 "vendor_service_contexts", "vendor_hwservice_contexts")
CONTEXT_TYPE = re.compile(r"u:object_r:([^:\s]+):s0(?:\s|$)")
GENFS = re.compile(r'\(genfscon (\S+) ("[^"]+"|\S+)(?: (\w+))? \(u object_r (\S+) \(.+\)\)\)')


def context_inventory(stock, native):
    """Inventory exact selector differences; do not infer regex disjointness."""
    selected = set()
    for core, resources in GROUPS.values():
        selected.update((core + " " + resources).split())

    def entries(path):
        for raw in path.read_text().splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            match = CONTEXT_TYPE.search(line)
            if match:
                yield line.split()[0], match[1], line

    result = {}
    for name in CONTEXT_FILES:
        current = defaultdict(set)
        for key, typ, _ in entries(native / name):
            current[key].add(typ)
        rows = []
        for key, typ, line in entries(stock / name):
            if typ not in selected:
                continue
            existing = sorted(current.get(key, ()))
            status = ("missing-exact-selector" if not existing else
                      "retained" if existing == [typ] else "conflict")
            rows.append({"selector": key, "donor_type": typ,
                         "native_types": existing, "status": status,
                         "donor_entry": line})
        result[name] = {"counts": {status: sum(r["status"] == status for r in rows)
                                   for status in ("missing-exact-selector", "retained", "conflict")},
                        "entries": rows}
    return result



def candidate_context_parity(inventory, candidate):
    expected_types = {"zte_qrtrlookup_exec", "zsubdiagcallback_exec"}
    rows = [r for r in inventory["vendor_file_contexts"]["entries"]
            if r["donor_type"] in expected_types]
    expected = {tuple(r["donor_entry"].split()) for r in rows}
    actual = {tuple(l.split()) for l in candidate.read_text().splitlines()
              if l.strip() and not l.lstrip().startswith("#")}
    return {"match": (len(rows) == 2 and {r["donor_type"] for r in rows} == expected_types
                      and all(r["status"] == "missing-exact-selector" for r in rows)
                      and expected == actual),
            "expected_count": len(expected), "candidate_count": len(actual)}


def genfs_inventory(stock_lines, source_lines):
    """Preserve stock genfs evidence without changing touchscreen or other labels."""
    selected = {typ for core, resources in GROUPS.values()
                for typ in (core + " " + resources).split()}
    current = defaultdict(set)
    for line in source_lines:
        if match := GENFS.fullmatch(line):
            current[match.group(1, 2, 3)].add(match[4])
    result = []
    for line in stock_lines:
        match = GENFS.fullmatch(line)
        if not match or match[4] not in selected:
            continue
        key = match.group(1, 2, 3)
        native = sorted(current.get(key, ()))
        result.append({"filesystem": key[0], "path": key[1], "class": key[2],
                       "donor_type": match[4], "native_types": native,
                       "status": "missing-exact-selector" if not native else
                                 "retained" if native == [match[4]] else "conflict"})
    return result


def unresolved_attribute_sets(cil, source):
    declared = projection.symbols(source).keys() | projection.symbols(cil.splitlines()).keys()
    problems = []
    for line in cil.splitlines():
        if match := projection.SET.fullmatch(line):
            missing = ({match[1], *projection.TOKEN.findall(match[2])}
                       - declared - {"and", "or", "not", "all", "xor"})
            if missing:
                problems.append({"statement": line, "missing": sorted(missing)})
    return problems


def policy_inputs(platform, previous, native):
    files = projection.inputs(platform, previous)
    old = previous/"vendor/etc/selinux"
    replacements = {old/"vendor_sepolicy.cil": native/"vendor-selinux/vendor_sepolicy.cil",
                    old/"plat_pub_versioned.cil": native/"plat_pub_versioned.cil"}
    return [replacements.get(p, p) for p in files]


def review(working, previous, platform, native, temporary, secilc=None, profiles=None, groups=None):
    stock = working/"vendor/etc/selinux"
    if projection.sha(stock/"vendor_sepolicy.cil") != projection.STOCK_SHA:
        raise ValueError("Unexpected donor policy")
    if projection.sha(previous/"vendor/etc/selinux/vendor_sepolicy.cil") != projection.SOURCE_SHA:
        raise ValueError("Unexpected previous source policy")
    for name, expected in contract.NATIVE_POLICY.items():
        path = native/("plat_pub_versioned.cil" if name == "plat_pub_versioned.cil" else "vendor-selinux/"+name)
        if contract.native_policy_digest(path) != expected:
            raise ValueError("Unexpected native policy/context: " + name)
    if (projection.sha(native/"linked.policy") != contract.NATIVE_BINARY_SHA or
            projection.sha(native/"odm-selinux/precompiled_sepolicy") != contract.NATIVE_BINARY_SHA):
        raise ValueError("Unexpected previously strict-linked native binary")
    stock_files = projection.inputs(working, working)
    stock_lines = [l for f in (stock/"vendor_sepolicy.cil", stock/"plat_pub_versioned.cil")
                   for l in f.read_text().splitlines()]
    oldmap = projection.mappings(stock_files)
    outputs = {}
    profiles = profiles or ("staged", "live")
    groups = groups or [*GROUPS, "all-sixteen", "all-except-acoustic"]
    # Keep the older projector's original group definitions unchanged.
    projection.GROUPS = GROUPS.copy()
    for profile, partition in (("staged", platform), ("live", working)):
        if profile not in profiles:
            continue
        files = policy_inputs(partition, previous, native)
        source = [l for f in files for l in f.read_text().splitlines()]
        newmap = projection.mappings(files)
        baseline = None
        if secilc:
            baseline = projection.strict_link(secilc, files, temporary/(profile+"-baseline.policy"))
            if baseline["exit"] != 0:
                raise ValueError("Native strict baseline failed: " + baseline["log"])
            if profile == "staged" and baseline["sha256"] != contract.NATIVE_BINARY_SHA:
                raise ValueError("Staged strict baseline binary differs")
        result = {}
        for name in groups:
            names = (list(GROUPS) if name == "all-sixteen" else
                     [n for n in GROUPS if n != "vendor_acoustic_default"]
                     if name == "all-except-acoustic" else [name])
            item = {"path": None if name not in GROUPS else PATHS.get(name, "bin/"+name),
                    "normal_boot_or_late_start": name in NORMAL_BOOT,
                    "protected_display_camera_review": name in DISPLAY_CAMERA,
                    "security_diagnostic_review": name in SECURITY_DIAGNOSTIC}
            try:
                cil, info = projection.project(stock_lines, source, oldmap, newmap, names)
                item.update(info)
                missing_attributes = unresolved_attribute_sets(cil, source)
                if missing_attributes:
                    raise ValueError("Unresolved attribute sets: " + json.dumps(missing_attributes))
                item["projection_sha256"] = projection.hashlib.sha256(cil.encode()).hexdigest()
                if name in {"zte_qrtrlookup", "zsubdiagcallback"}:
                    candidate = Path(__file__).with_name("policy-candidates")/(name+".te")
                    item["candidate_te_parity"] = projection.verify_te(candidate, cil)
                    if not item["candidate_te_parity"]["match"]:
                        raise ValueError("Candidate source differs from the exact stock-rule projection")
                if secilc:
                    path = temporary/(profile+"-"+name+".cil")
                    path.write_text(cil)
                    try:
                        item["strict"] = projection.strict_link(secilc,[*files,path],temporary/(profile+"-"+name+".policy"))
                    except subprocess.TimeoutExpired:
                        item["strict"] = {"exit": None, "log": "Strict compiler timed out", "sha256": None}
                    lines = cil.splitlines()
                    hits = projection.re.findall(projection.re.escape(str(path))+r":(\d+)", item["strict"]["log"])
                    item["compiler_lines"] = {n: lines[int(n)-1] for n in hits if 1 <= int(n) <= len(lines)}
                else:
                    item["strict"] = "not-run"
            except ValueError as exc:
                item["blocked"] = str(exc)
            result[name] = item
        outputs[profile] = {"baseline": baseline, "groups": result,
                            "genfs_inventory": genfs_inventory(stock_lines, source)}
    inventory = context_inventory(stock, native/"vendor-selinux")
    candidate_contexts = candidate_context_parity(
        inventory, Path(__file__).with_name("policy-candidates")/"file_contexts")
    return {"status": "diagnostic-only-not-installable", "profiles": outputs,
            "compiler_sha256": projection.sha(secilc) if secilc else None,
            "context_inventory": inventory,
            "candidate_context_parity": candidate_contexts,
            "limitations": ["A projection contains direct selected-domain rules, not a complete native policy port.",
                            "No neverallow or policy capability is disabled.",
                            "Context inventory compares exact selectors only; overlaps, genfs, service registrations and runtime access still need review.",
                            "All sixteen domains remain blocked from installation pending strict native compilation and context/dependency review."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--native", type=Path, required=True)
    parser.add_argument("--secilc", type=Path)
    parser.add_argument("--profile", choices=["staged", "live"], action="append", help="Limit to a platform profile; strict baseline still required")
    parser.add_argument("--group", choices=[*GROUPS, "all-sixteen", "all-except-acoustic"], action="append", help="Limit to selected diagnostic groups")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="nx809j-remaining-oem-") as tmp:
        root = Path(tmp)
        projection.extract(args.bundle, root/"archives")
        for name in ("working", "experimental", "platform"):
            projection.extract(root/"archives"/(name+".tar"), root/name)
        projection.extract(args.native, root/"native")
        print(json.dumps(review(root/"working", root/"experimental", root/"platform", root/"native", root, args.secilc, args.profile, args.group),indent=2,sort_keys=True))


if __name__ == "__main__":
    main()
