#!/usr/bin/env python3
"""NX809J-only experimental vendor filesystem contract, fail closed."""
import argparse
import configparser
import struct
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys
import tempfile
import xml.etree.ElementTree as ET

MOUNT_DIRS = ("firmware_mnt", "bt_firmware", "soccp_firmware", "dsp", "vm-system")
QSPA_LIB = "lib64/vendor.qti.hardware.qspa-V1-ndk.so"
QSPA_LIB_SHA = "a80a0e542534665eb9b754176d6268f812cd0eab4e93c01efbac68ec5f08d336"
QSPA = ("bin/vendor.qti.qspa-service", "etc/init/vendor.qti.qspa-service.rc",
        "etc/init/qspa_vendor.rc", "etc/vintf/manifest/vendor.qti.qspa-service.xml", QSPA_LIB)
# Live NX809J RR service contract: all four groups were running and the relevant
# AIDL HALs were registered. Preserve exact donor providers; never synthesize HALs.
SERVICE_GROUPS = {
    "gto_secure_element_aidl_service": (
        "bin/hw/android.hardware.secure_element-service-aidl",
        "etc/init/android.hardware.secure_element.rc",
        ("lib64/android.hardware.secure_element.thales.libse.so",)),
    "vendor.audioadsprpcd_audiopd": (
        "bin/audioadsprpcd", "etc/init/vendor.qti.audio-adsprpc-service.rc", ()),
    "vendor.drm-clearkey-service": (
        "bin/hw/android.hardware.drm-service.clearkey",
        "etc/init/android.hardware.drm-service.clearkey.rc", ()),
    "vendor.ipacm": (
        "bin/ipacm", "etc/init/ipacm.rc",
        ("lib64/libnetfilter_conntrack.so", "lib64/libnfnetlink.so")),
}
SERVICE_ELF_SHA = {
    "bin/hw/android.hardware.secure_element-service-aidl": "1fd3b178e5ae3dc62aaa86d5ba1efefac91c61167fdcce1b9507e957ab0e4bdb",
    "lib64/android.hardware.secure_element.thales.libse.so": "57665ccbb7daf49a166107877682467a6759360b7198d62437ca0c3962e5ee40",
    "bin/audioadsprpcd": "acef925492dec609c24e4990dbc847509d885306ac722b357ddcac563ec1b206",
    "bin/hw/android.hardware.drm-service.clearkey": "39b0fe45d3a50a381d6b618cee8f469dd14319fc73059306aaf24b8205584409",
    "bin/ipacm": "68591f109bfec7b02087cdb0f72279c0b14992cf4dacc10e620675da7db87f30",
    "lib64/libnetfilter_conntrack.so": "035c575658f5daacadae6aef147d86e37883d393950c941d72d8d28b0ef09f08",
    "lib64/libnfnetlink.so": "214f17713b07086d01355ae0c261abe2f9489404e6201ed7eb895ebbf1149429",
}
CLEARKEY_MANIFEST = "etc/vintf/manifest/android.hardware.drm-service.clearkey.xml"
CLEARKEY_MODULE = "nx809j_stock_clearkey_vintf"
SERVICE_FILES = tuple(SERVICE_ELF_SHA) + tuple(x[1] for x in SERVICE_GROUPS.values()) + (CLEARKEY_MANIFEST,)
# These two services are already explicitly copied by device.mk. Only their
# missing stock declarations need a new native fragment install owner.
DIRECT_HAL = {
    "etc/vintf/manifest/boot-service.qti.xml": (
        "nx809j_stock_boot_control_vintf", "android.hardware.boot",
        "IBootControl/default", "1", "bin/hw/android.hardware.boot-service.qti",
        "etc/init/android.hardware.boot-service.qti.rc"),
    "etc/vintf/manifest/android.hardware.thermal-service.qti.xml": (
        "nx809j_stock_thermal_vintf", "android.hardware.thermal",
        "IThermal/default", "3", "bin/hw/android.hardware.thermal-service.qti",
        "etc/init/android.hardware.thermal-service.qti.rc"),
}
# Stock filesystem ownership observed in the mounted 11.5.6 donor.
STOCK_OWNER = {"bin/cnd": 1000, "bin/ims_rtp_daemon": 1001,
               "bin/imsdaemon": 1001, "bin/pd-mapper": 1000,
               "bin/pm-service": 1000}
# Raw kernel xattrs from the pinned mounted donor; revision 2, effective
# bit set, exact permitted masks and zero inheritable masks.
STOCK_CAPS = {
    "bin/cnd": "0100000200140000000000001000000000000000",
    "bin/imsdaemon": "0100000200040000000000001800000000000000",
    "bin/ims_rtp_daemon": "0100000200040000000000000000000000000000",
    "bin/pd-mapper": "0100000200040000000000000000000000000000",
    "bin/pm-service": "0100000200040000000000000000000000000000",
}
CAP_BITS = {"NET_BIND_SERVICE": 10, "NET_ADMIN": 12, "WAKE_ALARM": 35, "BLOCK_SUSPEND": 36}


def expected_cap_xattr(names):
    names = names.split()
    require(len(names) == len(set(names)) and set(names) <= CAP_BITS.keys(),
            "Unreviewed or duplicate capability in config.fs")
    mask = sum(1 << CAP_BITS[name] for name in names)
    return struct.pack("<5I", 0x02000001, mask & 0xffffffff, 0, mask >> 32, 0).hex()


def verify_owner_config(path):
    cfg = configparser.ConfigParser()
    require(bool(cfg.read(path)), "Missing config.fs: " + str(path))
    ids = {1000: "AID_SYSTEM", 1001: "AID_RADIO"}
    for rel, uid in STOCK_OWNER.items():
        section = cfg["vendor/" + rel]
        require(section["mode"] == "0755" and section["user"] == ids[uid] and
                section["group"] == ids[uid] and
                expected_cap_xattr(section["caps"]) == STOCK_CAPS[rel],
                "config.fs differs from audited donor metadata: " + rel)


CONFIG = "etc/qspa_application_packages.xml"
VERSIONS = ("etc/selinux/plat_sepolicy_vers.txt", "etc/selinux/genfs_labels_version.txt")
# Native compile of e42a195, strict link against the existing RR platform.
# Only full-line comments are ignored in CIL and compiled contexts. All
# semantic statements and context ordering are pinned.
NATIVE_POLICY_COMMIT = "e42a195355301c3333d831aec6da80b33be7a5bd"
NATIVE_POLICY = {
    "vendor_file_contexts": "bed5b6574d1dc7e6cc8ee4bacf63e56ab2a2ccf9286a1eb754c60eb86bd6e712",
    "vendor_hwservice_contexts": "1b039eb6d09e723ba92150f49d3c57e83a6983e5ef42e5d564a3e35b9c373f51",
    "vendor_property_contexts": "ca3b461406522ca8c90ff639cb63f552433990d63b4d1b87b89786d21c85dc2f",
    "vendor_sepolicy.cil": "2b8238ffe25a093c2bba46039b16b2f284556f421d7132366d63a306e278053e",
    "vendor_service_contexts": "4a6ac1c5b1cb7b04947d76d8577665b2f1046096af977364efae9dca29856925",
    "plat_pub_versioned.cil": "b8f426a9495d37fea872839bffe6e2ad6880df29279ded6120eb5f94c5ed6ff0",
}
NATIVE_BINARY_SHA = "302fcb456da59cbea02bc7ed3416769be7199fd58a603abadaedc03e02445721"
NATIVE_EMPTY_CONTEXTS = {"etc/selinux/vendor_keystore2_key_contexts", "etc/selinux/vendor_tee_service_contexts"}
NATIVE_POLICY_PATHS = {"etc/selinux/" + name for name in NATIVE_POLICY} | set(VERSIONS) | NATIVE_EMPTY_CONTEXTS

# The 11.5.6 donor labels these exact files vendor_file. The validated A17
# policy has specific executable domains or same-process HAL labels instead.
# Retain their existing native labels, not a generic relabel or new allow rule.
# No exception for any other path, uid/gid, file kind, mode, caps, or V5 hash.
NATIVE_RETAINED_LABELS = {
    "bin/StoreKeybox": "vendor_sectest_exec",
    "bin/athdiag": "vendor_wcnss_service_exec",
    "bin/hal_proxy_daemon": "vendor_wcnss_service_exec",
    "bin/init.qti.kernel.debug.sh": "vendor_qti_init_shell_exec",
    "bin/iwpriv": "vendor_wcnss_service_exec",
    "bin/pktlogconf": "vendor_wcnss_service_exec",
    "bin/qguard": "vendor_qguard_exec",
    "bin/qmi-framework-tests/qmi_test_mt_client_init_instance": "vendor_qmi_test_service_exec",
    "bin/qttestservice": "vendor_qttestservice_exec",
    "bin/sigma_dut": "vendor_wcnss_service_exec",
    **{f"lib64/{name}.so": "same_process_hal_file" for name in (
        "libaidenoiser", "libaidenoiserv2", "libbitmlengine", "libbitmlenginev2",
        "libdisplaydebug", "libjni_fdfeature", "libjni_imageutil",
        "libmmcamera_mfnr", "libopencv", "libqfdservice",
    )},
}


# The remaining donor executable labels need real OEM domains. Do not
# spend a full vendorimage build on the known-incomplete native policy.
# Keep the list explicit: no generic init domain or permissive fallback.
PENDING_OEM_DOMAINS = {
    "bin/apdpswitch": "vendorapdpswitch",
    "bin/camerahalvs": "camerahalvs",
    "bin/check_qc_keybox.sh": "check_qc_keybox",
    "bin/hw/vendor.zte.acoustic-service": "vendor_acoustic_default",
    "bin/hw/vendor.zte.fingerprint.ifaaaidl-service": "alipayServiced",
    "bin/init.ssdaemon_vendor.sh": "init-ssdaemon_vendor-sh",
    "bin/ltm": "ltm",
    "bin/odm_tsc": "odm_tsc",
    "bin/qrtr-lookup": "zte_qrtrlookup",
    "bin/smartpa_cali": "smartpa_cali",
    "bin/ssdaemon_vendor": "ssdaemon_vendor",
    "bin/variantid": "variantidBin",
    "bin/zte_diag_callback": "zsubdiagcallback",
    "bin/zte_diag_rf_selftest_callback": "zte_rf_diag",
    "bin/zte_ftm": "zte_ftm",
    "bin/zte_ldd_test": "zte_ldd_test",
}


def missing_oem_transitions(cil):
    lines = set(cil.splitlines())
    return {path: domain for path, domain in PENDING_OEM_DOMAINS.items()
            if f"(typetransition init_202604 {domain}_exec process {domain})" not in lines}


def label_xattr_matches(value, type_name):
    expected = f"u:object_r:{type_name}:s0".encode()
    return value in {expected.hex(), (expected + b"\0").hex()}


def retained_native_label_errors(stock, candidate):
    errors = []
    for rel, label in NATIVE_RETAINED_LABELS.items():
        a, b = stock.get(rel, {}), candidate.get(rel, {})
        if (a.get("type") != stat.S_IFREG or b.get("type") != stat.S_IFREG or
                not label_xattr_matches(dict(a.get("xattrs", ())).get("security.selinux"), "vendor_file") or
                not label_xattr_matches(dict(b.get("xattrs", ())).get("security.selinux"), label)):
            errors.append("Reviewed native label contract differs: " + rel)
    return errors



def native_policy_digest(path):
    data = path.read_bytes()
    if path.suffix == ".cil":
        data = b"\n".join(l for l in data.splitlines() if not l.lstrip().startswith(b";")) + b"\n"
    elif path.name.endswith("_contexts"):
        data = b"\n".join(l for l in data.splitlines() if not l.lstrip().startswith(b"#")) + b"\n"
    return hashlib.sha256(data).hexdigest()


def native_policy_errors(root):
    errors = []
    for name, digest in NATIVE_POLICY.items():
        rel = "etc/selinux/" + name
        try:
            if native_policy_digest(regular(root, rel)) != digest:
                errors.append("Native policy digest differs: " + rel)
        except (ValueError, OSError) as exc:
            errors.append(str(exc))
    for rel in VERSIONS:
        try:
            if regular(root, rel).read_text().strip() != "202604":
                errors.append("Native policy mapping version differs: " + rel)
        except (ValueError, OSError) as exc:
            errors.append(str(exc))
    # Both pinned stock and failed source inputs had only comments here.
    # Any active entry needs review; build-directory comments are not policy.
    for rel in sorted(NATIVE_EMPTY_CONTEXTS):
        try:
            if effective_lines(regular(root, rel)):
                errors.append("Previously empty native context has active entries: " + rel)
        except (ValueError, OSError) as exc:
            errors.append(str(exc))
    return errors


def strict_native_link(root, platform, secilc, output):
    spec = importlib.util.spec_from_file_location("policy_link", Path(__file__).with_name("audit-policy-link.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mapping, genfs, files = mod.inputs(platform, root)
    require(mapping == genfs == "202604", "Native mapping/genfs version mismatch")
    result = mod.run_link(secilc, files, 30, output, False)
    require(result["exit"] == 0, "Strict native policy link failed: " + result["log"])
    require(result["output_sha256"] == NATIVE_BINARY_SHA,
            "Strict linked native policy differs from validated binary; review platform and source changes")
    return result

MODULE = "nx809j_stock_qspa_vintf"
ANCHOR = '\tcase "vendor":\n\t\tfsProps.Gen_aconfig_flags_pb = proptools.BoolPtr(true)'


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def regular(root, rel):
    p = root / rel
    require(p.is_file() and not p.is_symlink() and p.resolve() == root.resolve() / rel,
            "Missing or non-regular stock contract file: " + str(p))
    return p


def patch_fsgen(text):
    require(text.count(ANCHOR) == 1, "Unexpected Soong vendor filesystem creator")
    require(text.index("func partitionSpecificFsProps(") < text.index(ANCHOR),
            "Vendor filesystem anchor outside expected function")
    require("NX809J stock firmware mount directories" not in text, "Already patched")
    return text.replace(ANCHOR, ANCHOR.split("\n")[0] + """
		// NX809J stock firmware mount directories (experimental probe only).
		if ctx.Config().DeviceName() == "NX809J" {
			fsProps.Dirs.AppendSimpleValue([]string{
				"firmware_mnt", "bt_firmware", "soccp_firmware", "dsp", "vm-system",
			})
		}
""" + ANCHOR.split("\n")[1])


def qspa_receipt(stock):
    paths = {rel: regular(stock, rel) for rel in QSPA}
    data = paths[QSPA[0]].read_bytes()
    require(data[:6] == b"\x7fELF\x02\x01" and data[18:20] == b"\xb7\x00",
            "QSPA service is not a little-endian AArch64 ELF")
    library = paths[QSPA_LIB]
    with library.open("rb") as f:
        header = f.read(20)
    require(header[:6] == b"\x7fELF\x02\x01" and header[16:20] == b"\x03\x00\xb7\x00",
            "QSPA AIDL dependency is not a little-endian AArch64 shared object")
    require(sha(library) == QSPA_LIB_SHA, "QSPA AIDL dependency differs from the audited 11.5.6 stock hash")
    require(re.search(r"(?m)^service\s+vendor\.qspa-service\s+/vendor/bin/vendor\.qti\.qspa-service(?:\s|$)",
                      paths[QSPA[1]].read_text()), "Unexpected QSPA service init declaration")
    manifest = ET.parse(paths[QSPA[3]]).getroot()
    require(manifest.tag == "manifest" and manifest.findall("hal"), "Invalid QSPA VINTF fragment")
    return {rel: sha(p) for rel, p in paths.items()}


def generate_qspa(stage, stock, receipt):
    require(qspa_receipt(stock) == receipt, "Stock QSPA receipt mismatch")
    mk, bp = stage / "NX809J-vendor.mk", stage / "Android.bp"
    text = mk.read_text() + bp.read_text()
    require(not any(rel in text for rel in QSPA) and MODULE not in text,
            "Potential duplicate QSPA provider; review source rules")
    for rel in QSPA:
        dst = stage / "stock-runtime" / rel
        require(not dst.exists() and not dst.is_symlink(), "Duplicate stock QSPA path: " + rel)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(regular(stock, rel), dst)
    with mk.open("a") as f:
        f.write("\n# Pinned NX809J stock QSPA runtime service and init files.\n")
        for rel in (*QSPA[:3], QSPA_LIB):
            f.write("PRODUCT_COPY_FILES += vendor/nubia/NX809J/stock-runtime/" + rel
                    + ":$(TARGET_COPY_OUT_VENDOR)/" + rel + "\n")
        f.write("PRODUCT_PACKAGES += " + MODULE + "\n")
    with bp.open("a") as f:
        f.write('\n// Stock QSPA HAL declaration, native VINTF install rule.\n'
                'vintf_fragment {\n    name: "' + MODULE + '",\n'
                '    src: "stock-runtime/' + QSPA[3] + '",\n    vendor: true,\n}\n')


def service_receipt(stock):
    paths = {rel: regular(stock, rel) for rel in SERVICE_FILES}
    for rel, expected in SERVICE_ELF_SHA.items():
        with paths[rel].open("rb") as f:
            header = f.read(20)
        require(header[:6] == b"\x7fELF\x02\x01" and header[16:20] == b"\x03\x00\xb7\x00",
                "Unexpected stock service AArch64 ELF: " + rel)
        require(sha(paths[rel]) == expected, "Service ELF digest differs from offline audit: " + rel)
    for service, (binary, rc, _) in SERVICE_GROUPS.items():
        exe = "/system/vendor/" + binary if service == "vendor.ipacm" else "/vendor/" + binary
        require(re.search(r"(?m)^service\s+" + re.escape(service) + r"\s+" + re.escape(exe) + r"(?:\s|$)",
                          paths[rc].read_text()), "Unexpected stock init service: " + service)
    manifest = ET.parse(paths[CLEARKEY_MANIFEST]).getroot()
    require(manifest.tag == "manifest" and any(
        hal.findtext("name") == "android.hardware.drm" and
        any(x.text == "IDrmFactory/clearkey" for x in hal.findall("fqname"))
        for hal in manifest.findall("hal")), "Unexpected stock ClearKey manifest")
    return {rel: sha(p) for rel,p in paths.items()}


def generate_services(stage, stock, receipt):
    require(service_receipt(stock) == receipt, "Stock live service receipt mismatch")
    mk, bp = stage / "NX809J-vendor.mk", stage / "Android.bp"
    text = mk.read_text() + bp.read_text()
    require(not any(rel in text for rel in SERVICE_FILES) and CLEARKEY_MODULE not in text,
            "Potential duplicate live service provider; review source rules")
    for rel in SERVICE_FILES:
        dst = stage / "stock-runtime" / rel
        require(not dst.exists() and not dst.is_symlink(), "Duplicate live service path: " + rel)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(regular(stock, rel), dst)
    with mk.open("a") as f:
        f.write("\n# Live-confirmed NX809J donor service closures; exact ELF and RC bytes.\n")
        for rel in SERVICE_FILES:
            if rel != CLEARKEY_MANIFEST:
                f.write("PRODUCT_COPY_FILES += vendor/nubia/NX809J/stock-runtime/" + rel
                        + ":$(TARGET_COPY_OUT_VENDOR)/" + rel + "\n")
        f.write("PRODUCT_PACKAGES += " + CLEARKEY_MODULE + "\n")
    with bp.open("a") as f:
        f.write('\n// Exact stock ClearKey HAL declaration; secure-element manifest is already retained.\n'
                'vintf_fragment {\n    name: "' + CLEARKEY_MODULE + '",\n'
                '    src: "stock-runtime/' + CLEARKEY_MANIFEST + '",\n    vendor: true,\n}\n')


def direct_hal_receipt(stock):
    receipt = {}
    for rel, (_, hal_name, instance, version, binary, rc) in DIRECT_HAL.items():
        p = regular(stock, rel)
        root = ET.parse(p).getroot()
        hals = root.findall("hal")
        require(root.tag == "manifest" and root.get("type") == "device" and
                len(hals) == 1, "Unexpected donor VINTF fragment: " + rel)
        hal = hals[0]
        require(hal.get("format") == "aidl" and hal.findtext("name") == hal_name and
                (hal.findtext("version") or "1") == version and
                [x.text for x in hal.findall("fqname")] == [instance] and
                not hal.findall("interface"), "Unexpected donor HAL signature: " + rel)
        exe = regular(stock, binary)
        with exe.open("rb") as f:
            header = f.read(20)
        require(header[:6] == b"\x7fELF\x02\x01" and header[18:20] == b"\xb7\x00",
                "Unexpected donor executable: " + binary)
        init = regular(stock, rc)
        require(re.search(r"(?m)^service\s+\S+\s+/vendor/" + re.escape(binary) + r"(?:\s|$)",
                          init.read_text()), "Unexpected donor service executable: " + rc)
        receipt.update({name: sha(regular(stock, name)) for name in (rel, binary, rc)})
    return receipt


def generate_direct_hal(stage, stock, receipt, direct_paths):
    require(direct_hal_receipt(stock) == receipt, "Donor direct HAL receipt mismatch")
    mk, bp = stage / "NX809J-vendor.mk", stage / "Android.bp"
    text = mk.read_text() + bp.read_text()
    for rel, (module, _, _, _, binary, rc) in DIRECT_HAL.items():
        require({"vendor/" + binary, "vendor/" + rc} <= direct_paths,
                "Existing device direct-copy owner missing: " + rel)
        require(rel not in text and module not in text,
                "Duplicate fragment provider: " + rel)
        dst = stage / "stock-runtime" / rel
        require(not dst.exists() and not dst.is_symlink(), "Duplicate fragment path: " + rel)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(regular(stock, rel), dst)
        with mk.open("a") as f:
            f.write("\n# Existing direct-copy HAL, restore verified donor manifest only.\nPRODUCT_PACKAGES += " + module + "\n")
        with bp.open("a") as f:
            f.write('\nvintf_fragment {\n    name: "' + module + '",\n'
                    '    src: "stock-runtime/' + rel + '",\n    vendor: true,\n}\n')


def verify_graph(work, installs):
    verify_generated(work)
    spec = importlib.util.spec_from_file_location("owners", Path(__file__).with_name("audit-install-owners.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    owners = mod.install_recipes(installs)
    for rel, (module, _, _, _, binary, rc) in DIRECT_HAL.items():
        rules = owners.get(rel, [])
        require(len(rules) == 1 and "/vendor/nubia/NX809J/" + module + "/" in rules[0]["rule"],
                "Expected exactly one native VINTF owner: " + rel)
        for path in (binary, rc):
            require(not owners.get(path), "Direct stock copy overlaps Soong owner: " + path)


def verify_generated(work):
    report = json.loads((work / "inventory.json").read_text())
    receipt = report.get("boot_contract_qspa")
    require(receipt is not None, "Fresh QSPA-aware extraction required")
    stock = Path(report["raw_dump_path"]) / "vendor"
    require(qspa_receipt(stock) == receipt, "Stock QSPA receipt mismatch")
    root = work / "source-root/vendor/nubia/NX809J"
    for rel, digest in receipt.items():
        require(sha(regular(root / "stock-runtime", rel)) == digest, "Generated QSPA mismatch: " + rel)
    services = report.get("boot_contract_services")
    require(services == service_receipt(stock), "Fresh live-service-aware extraction required")
    for rel,digest in services.items():
        require(sha(regular(root / "stock-runtime", rel)) == digest, "Generated live service mismatch: " + rel)


    direct = report.get("boot_contract_direct_hal")
    require(direct == direct_hal_receipt(stock), "Fresh direct-HAL-aware extraction required")
    for rel in DIRECT_HAL:
        require(sha(regular(root / "stock-runtime", rel)) == direct[rel],
                "Generated direct HAL manifest mismatch: " + rel)
        for path in DIRECT_HAL[rel][-2:]:
            require(sha(regular(root / "proprietary/vendor", path)) == direct[path],
                    "Generated direct HAL provider mismatch: " + path)


def verify_stock_owners(inventory):
    for rel, uid in STOCK_OWNER.items():
        info = inventory.get(rel, {})
        require(info.get("type") == stat.S_IFREG and info.get("mode") == 0o755 and
                info.get("uid") == uid and info.get("gid") == uid and
                dict(info.get("xattrs", ())).get("security.capability") == STOCK_CAPS[rel],
                "Donor fs_config metadata requires review: " + rel + ": " + repr(info))


def stock_contract(root, inventory):
    for rel in MOUNT_DIRS:
        require(inventory.get(rel, {}).get("type") == stat.S_IFDIR,
                "Missing real mount directory: " + rel)
    verify_stock_owners(inventory)
    receipt = qspa_receipt(root)
    receipt[CONFIG] = sha(regular(root, CONFIG))
    for rel in VERSIONS:
        require(regular(root, rel).read_text().strip() == "202504",
                "Stock vendor policy version mismatch: " + rel)
    return receipt


def contract_differences(stock, candidate, pins, native_verified=False):
    """Review common filesystem metadata, missing contract nodes and V5 hashes."""
    errors = retained_native_label_errors(stock, candidate) if native_verified else []
    for rel in STOCK_OWNER:
        if rel not in candidate:
            errors.append("missing audited daemon: " + rel)
    for rel in MOUNT_DIRS:
        if candidate.get(rel, {}).get("type") != stat.S_IFDIR:
            errors.append("missing mount directory: " + rel)
    for rel in QSPA + SERVICE_FILES + tuple(DIRECT_HAL) + tuple(p for v in DIRECT_HAL.values() for p in v[-2:]) + (CONFIG,) + (() if native_verified else VERSIONS):
        if stock.get(rel, {}).get("sha256") != candidate.get(rel, {}).get("sha256"):
            errors.append("stock runtime/policy file differs: " + rel)
    for rel, expected in pins.items():
        if candidate.get(rel, {}).get("sha256") != expected:
            errors.append("V5 digest differs: " + rel)
    for rel in sorted(stock.keys() & candidate.keys()):
        a, b = stock[rel], candidate[rel]
        fields = [key for key in ("type", "uid", "gid") if a.get(key) != b.get(key)]
        if (rel in STOCK_OWNER or (native_verified and rel in NATIVE_RETAINED_LABELS)) and a.get("mode") != b.get("mode"):
            fields.append("mode")
        ax, bx = dict(a.get("xattrs", ())), dict(b.get("xattrs", ()))
        for key in ("security.selinux", "security.capability"):
            if ax.get(key) != bx.get(key):
                if (key == "security.selinux" and native_verified and rel in NATIVE_RETAINED_LABELS
                        and label_xattr_matches(ax.get(key), "vendor_file")
                        and label_xattr_matches(bx.get(key), NATIVE_RETAINED_LABELS[rel])):
                    continue
                fields.append(key)
        if fields:
            errors.append(rel + ": " + ", ".join(fields))
    for rel in sorted(stock):
        if rel.startswith("etc/selinux/") and stock[rel].get("sha256") is not None and not (native_verified and rel in NATIVE_POLICY_PATHS):
            if candidate.get(rel, {}).get("sha256") != stock[rel]["sha256"]:
                errors.append("stock policy file differs: " + rel)
    return errors


def effective_lines(path):
    return [" ".join(line.split("#", 1)[0].split()) for line in path.read_text().splitlines()
            if line.split("#", 1)[0].strip()]


def runtime_config_differences(a, b):
    errors = []
    # Treat different comments/spacing as equivalent, retain active mount and ueventd rules.
    fstab = "etc/fstab.qcom"
    if effective_lines(regular(a, fstab)) != effective_lines(regular(b, fstab)):
        errors.append("Effective fstab rules differ")
    ueventd = "etc/ueventd.rc"
    for root in (a, b):
        require(regular(root, ueventd).is_file(), "Missing ueventd rules")
    # Stock names the actual UFS BSG node, not "rpmb" in the active rule.
    rpmb = lambda root: [line for line in effective_lines(root / ueventd)
                         if line.split()[0] == "/dev/0:0:0:49476"]
    if not rpmb(a) or rpmb(a) != rpmb(b):
        errors.append("RPMB permissions differ or missing")
    for rel in ("etc/init/qseecomd.rc",
                "etc/init/android.hardware.security.onekeymint-service-qti.rc",
                "etc/init/android.hardware.gatekeeper-service-qti.rc"):
        if effective_lines(regular(a, rel)) != effective_lines(regular(b, rel)):
            errors.append("Secure-service init rules differ: " + rel)
    return errors


def v5_helper():
    helper = Path(__file__).resolve().parents[2] / "patches/rr-sm8850-experimental/native-display-v5.py"
    spec = importlib.util.spec_from_file_location("v5", helper)
    v5 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(v5)
    return v5


def metadata_preflight(stock):
    v5 = v5_helper()
    require(sha(stock) == v5.NEW_VENDOR["sha256"], "Stock input digest differs")
    temp = Path(tempfile.mkdtemp(prefix="nx809j-metadata-", dir="/var/tmp"))
    try:
        with v5.mounted(stock, temp/"stock") as root:
            # Only stat the five selected files; no extraction or image writes.
            records = {}
            for rel in STOCK_OWNER:
                p = regular(root, rel)
                st = p.lstat()
                records[rel] = {"type": stat.S_IFMT(st.st_mode),
                                "mode": stat.S_IMODE(st.st_mode), "uid": st.st_uid,
                                "gid": st.st_gid, "xattrs": v5.attributes(p)}
            print(json.dumps(records, indent=2, sort_keys=True), flush=True)
            verify_stock_owners(records)
            print("Verified donor owner/mode and exact file capability xattrs for five files.")
    finally:
        if not os.path.ismount(temp/"stock"):
            shutil.rmtree(temp)
        else:
            print("Mount remains active: " + str(temp), file=sys.stderr)


def audit(stock, candidate, platform=None, secilc=None):
    v5 = v5_helper()
    require(sha(stock) == v5.NEW_VENDOR["sha256"], "Stock input digest differs")
    temp = Path(tempfile.mkdtemp(prefix="nx809j-contract-", dir="/var/tmp"))
    try:
        with v5.mounted(stock, temp/"stock") as a, v5.mounted(candidate, temp/"candidate") as b:
            before, after = v5.inventory(a), v5.inventory(b)
            stock_contract(a, before)
            service_receipt(a)
            direct_hal_receipt(a)
            errors = []
            native = None
            if platform is not None:
                native_errors = native_policy_errors(b)
                for rel in sorted(NATIVE_EMPTY_CONTEXTS):
                    if effective_lines(regular(a, rel)):
                        native_errors.append("Unexpected active donor context: " + rel)
                if not native_errors:
                    try:
                        native = strict_native_link(b, platform, secilc, temp/"native.policy")
                    except (ValueError, OSError) as exc:
                        native_errors.append(str(exc))
                errors.extend(native_errors)
            # Never waive metadata, runtime files, unreviewed auxiliary policy,
            # or V5 hashes. Only substitute the proven native policy byte contract.
            errors.extend(contract_differences(before, after, v5.PINS, native_verified=native is not None))
            errors.extend(runtime_config_differences(a, b))
            spec = importlib.util.spec_from_file_location("source_vintf", Path(__file__).with_name("source-vintf-owners.py"))
            source_vintf = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(source_vintf)
            try:
                source_vintf.installed(b)
            except (ValueError, OSError, ET.ParseError) as exc:
                errors.append("Source VINTF installation: " + str(exc))
            result = {"status": "blocked" if errors else "static-contract-only-not-boot-verified",
                      "candidate_sha256": sha(candidate), "errors": errors,
                      "native_policy_strict_link": native,
                      "reviewed_native_labels": NATIVE_RETAINED_LABELS if native is not None else {},
                      "stock_paths_missing": sorted(before.keys()-after.keys()),
                      "candidate_only_paths": sorted(after.keys()-before.keys())}
            print(json.dumps(result, indent=2), flush=True)
            return 1 if errors else 0
    finally:
        if any(os.path.ismount(temp / name) for name in ("stock", "candidate")):
            print("Mount remains active; inspect before cleanup: " + str(temp), file=sys.stderr)
        else:
            shutil.rmtree(temp)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    patch = sub.add_parser("fsgen")
    patch.add_argument("source", type=Path)
    patch.add_argument("output", type=Path)
    verify = sub.add_parser("verify")
    verify.add_argument("work", type=Path)
    graph = sub.add_parser("graph")
    graph.add_argument("work", type=Path)
    graph.add_argument("installs", type=Path)
    config = sub.add_parser("owner-config")
    config.add_argument("path", type=Path)
    meta = sub.add_parser("metadata-preflight")
    meta.add_argument("stock", type=Path)
    preflight = sub.add_parser("native-preflight")
    preflight.add_argument("vendor", type=Path)
    preflight.add_argument("platform", type=Path)
    preflight.add_argument("secilc", type=Path)
    preflight.add_argument("--require-oem-transitions", action="store_true")
    check = sub.add_parser("audit")
    check.add_argument("stock", type=Path)
    check.add_argument("candidate", type=Path)
    check.add_argument("--platform-product", type=Path)
    check.add_argument("--secilc", type=Path)
    a = p.parse_args()
    if a.command == "fsgen":
        a.output.write_text(patch_fsgen(a.source.read_text()))
    elif a.command == "verify":
        verify_generated(a.work)
    elif a.command == "graph":
        verify_graph(a.work, a.installs)
    elif a.command == "owner-config":
        verify_owner_config(a.path)
    elif a.command == "metadata-preflight":
        metadata_preflight(a.stock)
    elif a.command == "native-preflight":
        errors = native_policy_errors(a.vendor)
        require(not errors, "Native policy verification failed: " + "; ".join(errors))
        with tempfile.TemporaryDirectory(prefix="nx809j-native-policy-") as temp:
            result = strict_native_link(a.vendor, a.platform, a.secilc, Path(temp)/"linked.policy")
            print(json.dumps(result, indent=2), flush=True)
        pending = missing_oem_transitions(regular(a.vendor, "etc/selinux/vendor_sepolicy.cil").read_text())
        print(json.dumps({"missing_oem_transitions": pending}, indent=2), flush=True)
        if a.require_oem_transitions:
            require(not pending, "Do not build vendorimage: OEM init transitions still require validated source policy")
        print("Native policy preflight passed; auxiliary contexts and image metadata still require review.")
    else:
        require(bool(a.platform_product) == bool(a.secilc),
                "Native policy audit requires both --platform-product and --secilc")
        return audit(a.stock, a.candidate, a.platform_product, a.secilc)
    return 0

if __name__ == "__main__":
    sys.exit(main())
