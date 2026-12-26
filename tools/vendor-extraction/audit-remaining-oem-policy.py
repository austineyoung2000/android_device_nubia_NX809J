#!/usr/bin/env python3
"""NX809J remaining OEM label/domain diagnostics. Never installs policy."""
import argparse
import importlib.util
import json
from pathlib import Path
import tempfile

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
    "alipayServiced": ("alipayServiced alipayServiced_exec", "goodix_aidl_service thp_vendor_data_file"),
    "init-ssdaemon_vendor-sh": ("init-ssdaemon_vendor-sh init-ssdaemon_vendor-sh_exec", "vendor_feature_prop"),
    "ltm": ("ltm ltm_exec", ""),
    "odm_tsc": ("odm_tsc odm_tsc_exec", "gx_fpd_device syna_proc thp_vendor_data_file touchhal_service vendor_fingerprint_test_prop"),
    "zte_qrtrlookup": ("zte_qrtrlookup zte_qrtrlookup_exec", ""),
    "smartpa_cali": ("smartpa_cali smartpa_cali_exec", "smartpa_cali_data_file smartpa_cali_device vendor_smartpa_prop"),
    "ssdaemon_vendor": ("ssdaemon_vendor ssdaemon_vendor_exec",
        "aimodel_persist_file factoryinfo_persist_file omadm_data_file sysfs_beidou_file sysfs_sar tracer vendor_bdsms_hsuart_dev vendor_emmcid_prop vendor_logctrl_prop vendor_rchip_prop vendor_rf_aging_prop vendor_rf_selftest_prop vendor_sensor_prop vendor_subsys_vendor_data_file vendor_ttrpc_hsuart_dev"),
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


def policy_inputs(platform, previous, native):
    files = projection.inputs(platform, previous)
    old = previous/"vendor/etc/selinux"
    replacements = {old/"vendor_sepolicy.cil": native/"vendor-selinux/vendor_sepolicy.cil",
                    old/"plat_pub_versioned.cil": native/"plat_pub_versioned.cil"}
    return [replacements.get(p, p) for p in files]


def review(working, previous, platform, native, temporary, secilc=None):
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
    # Keep the older projector's original group definitions unchanged.
    projection.GROUPS = GROUPS.copy()
    for profile, partition in (("staged", platform), ("live", working)):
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
        for name in GROUPS:
            item = {"path": PATHS.get(name, "bin/"+name),
                    "normal_boot_or_late_start": name in NORMAL_BOOT,
                    "protected_display_camera_review": name in DISPLAY_CAMERA,
                    "security_diagnostic_review": name in SECURITY_DIAGNOSTIC}
            try:
                cil, info = projection.project(stock_lines, source, oldmap, newmap, [name])
                item.update(info)
                item["projection_sha256"] = projection.hashlib.sha256(cil.encode()).hexdigest()
                if secilc:
                    path = temporary/(profile+"-"+name+".cil")
                    path.write_text(cil)
                    item["strict"] = projection.strict_link(secilc,[*files,path],temporary/(profile+"-"+name+".policy"))
                else:
                    item["strict"] = "not-run"
            except ValueError as exc:
                item["blocked"] = str(exc)
            result[name] = item
        outputs[profile] = {"baseline": baseline, "groups": result}
    return {"status": "diagnostic-only-not-installable", "profiles": outputs,
            "limitations": ["A projection contains direct selected-domain rules, not a complete native policy port.",
                            "No neverallow or policy capability is disabled.",
                            "All sixteen domains remain blocked from installation pending strict native compilation and context/dependency review."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--native", type=Path, required=True)
    parser.add_argument("--secilc", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="nx809j-remaining-oem-") as tmp:
        root = Path(tmp)
        projection.extract(args.bundle, root/"archives")
        for name in ("working", "experimental", "platform"):
            projection.extract(root/"archives"/(name+".tar"), root/name)
        projection.extract(args.native, root/"native")
        print(json.dumps(review(root/"working", root/"experimental", root/"platform", root/"native", root, args.secilc),indent=2,sort_keys=True))


if __name__ == "__main__":
    main()
