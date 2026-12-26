#!/usr/bin/env python3
"""Build a reviewable TheMuppets-style candidate from the pinned NX809J July vendor."""
import argparse
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
from bt_config_policy import PROVIDERS as BT_CONFIG_PROVIDERS, receipts as bt_receipts
from mapper_vintf import attach_stock_fragment, native_mapper_signature
import dependency_policy as dependency
import boot_contract_policy as boot_contract

DEVICE = Path("device/nubia/NX809J")
VENDOR = Path("vendor/nubia/NX809J")
RECIPE = Path("firmware/11.5.6/vendor-delta.json")
CONTRACT = Path("native-display-v5.json")
CANDIDATE = Path("proprietary-files-11.5.6-source.txt")
MAKEFILES = ("Android.bp", "Android.mk", "BoardConfigVendor.mk", "NX809J-vendor.mk")
RETENTION = Path("tools/vendor-extraction/runtime-retention.json")
# A frozen VINTF interface already provided by RR's hardware/interfaces.
# Preserve stock provenance, but let Soong own its vendor variant.
SOURCE_INTERFACES = {
    Path("vendor/lib64/android.hardware.usb-V3-ndk.so"): "android.hardware.usb-V3-ndk",
}
# RR fwk-detect owns both system_ext and vendor variants. The stock qti_vendor
# companion remains a separate byte-identical extracted library.
SOURCE_RUNTIME_LIBRARIES = {
    Path("vendor/lib64/libvndfwk_detect_jni.qti.so"): {
        "module": "libvndfwk_detect_jni.qti",
        "provider": "hardware/qcom-caf/common/fwk-detect/Android.bp",
    },
}
# The production vendor's generated Make rules omitted this XML because
# the pinned QCOM core-utils tree already owns the installed destination.
SOURCE_CONFIGS = {
    Path("vendor/etc/qspa_application_packages.xml"): {
        "module": "qspa_application_packages.xml",
        "provider": "vendor/qcom/opensource/core-utils-vendor/qspaframework/qspa_application_packages.xml",
    },
}

def require(condition, message):
    if not condition:
        raise RuntimeError(message)

def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()

def dump_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")

def run(*args, **kwargs):
    print("+", " ".join(map(str, args)), flush=True)
    subprocess.run([str(x) for x in args], check=True, **kwargs)

def safe_rel(s):
    p = Path(s)
    require(not p.is_absolute() and ".." not in p.parts and s.startswith("vendor/") and len(p.parts) > 1,
            "Unsafe or non-vendor blob path: " + s)
    return p

def file_list(path):
    result = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        spec = line.split("|", 1)[0].split(";", 1)[0].lstrip("-")
        source, sep, dest = spec.partition(":")
        src, dst = safe_rel(source), safe_rel(dest if sep else source)
        require(dst not in result, "Duplicate target " + str(dst))
        result[dst] = src
    return result

def direct_copy_rules(device):
    """Discover literal stock PCF sources without treating comments as rules."""
    refs = {}
    pattern = re.compile(
        r"vendor/nubia/NX809J/proprietary/(vendor/[^:\s\\]+):"
        r"\$\(TARGET_COPY_OUT_VENDOR\)/([^\s\\]+)"
    )
    prefix = "vendor/nubia/NX809J/proprietary/"
    for mk in sorted(device.rglob("*.mk")):
        for original in mk.read_text(errors="replace").splitlines():
            line = original.split("#", 1)[0]
            matches = list(pattern.finditer(line))
            require(line.count(prefix) == len(matches),
                    "Review nonliteral proprietary reference in " + str(mk.relative_to(device)) + ": " + line.strip())
            for match in matches:
                src = safe_rel(match.group(1))
                dst = safe_rel("vendor/" + match.group(2))
                require(src == dst, "Review nonidentical direct source/destination: " + match.group(0))
                require(src not in refs, "Duplicate manual copy destination: " + str(src))
                refs[src] = [str(mk.relative_to(device))]
    require(refs, "No manual stock copy rules found; review the device makefiles")
    return refs

# These six build selections are present in the boot-tested production tree
# (vendor commit 2bfeeb3fa255730175ec9f1276148b6cda187cc1). The previous
# vendor's generated file was edited manually, so extract-utils alone does
# not preserve them. Keep explicit build ownership without changing blobs.
SOURCE_PREFERRED = {"libaudioeffecthal.qti", "libdisplayconfig.qti", "libdisplaydebug"}
DISABLED_FRAGMENTS = {"Manifest_IAGM.xml", "Manifest_IPAL.xml"}
OVERRIDE_MODULE = "libtensorflowlite_jni_nubia_vendor"
OVERRIDDEN_MODULE = "libtensorflowlite_jni"

def restore_build_selections(stage):
    bp = stage / "Android.bp"
    mk = stage / "NX809J-vendor.mk"
    wanted = {**{name: "prefer" for name in SOURCE_PREFERRED},
              **{name: "enabled" for name in DISABLED_FRAGMENTS}}
    applied = {}
    def patch(m):
        block = m[0]
        names = re.findall(r'(?m)^    name: "([^"]+)",[ \t]*$', block)
        if len(names) != 1:
            return block
        name = names[0]
        if name == OVERRIDE_MODULE:
            require(name not in applied, "Duplicate Nubia TensorFlow module")
            require(re.search(r'(?m)^    stem: "libtensorflowlite_jni",', block),
                    "Review changed Nubia TensorFlow install stem")
            require('"proprietary/vendor/lib64/libtensorflowlite_jni.so"' in block,
                    "Review changed Nubia TensorFlow source path")
            overrides = re.findall(r"(?m)^    overrides:\s*\[([\s\S]*?)\],", block)
            if overrides:
                require(len(overrides) == 1 and re.findall(r'"([^"]+)"', overrides[0]) == [OVERRIDDEN_MODULE],
                        "Review competing Nubia TensorFlow overrides")
            else:
                block = re.sub(r"(?m)^}[ \t]*$", '    overrides: [\n        "libtensorflowlite_jni",\n    ],\n}', block)
            applied[name] = {"overrides": [OVERRIDDEN_MODULE]}
            return block
        if name not in wanted:
            return block
        require(name not in applied, "Duplicate module needing selection: " + name)
        prop = wanted[name]
        pattern = rf"(?m)^    {prop}:.*$"
        matches = re.findall(pattern, block)
        require(len(matches) <= 1, "Ambiguous top-level property: " + name)
        if matches:
            require(re.fullmatch(r"    " + prop + r": (true|false),[ \t]*(?://.*)?", matches[0]),
                    "Review nonboolean property: " + name)
            block = re.sub(pattern, f"    {prop}: false,", block)
        else:
            block = re.sub(r"(?m)^}[ \t]*$", f"    {prop}: false,\n" + "}", block)
        applied[name] = {prop: False}
        return block
    content = re.sub(r"(?m)^[A-Za-z_][A-Za-z_0-9]*[ \t]*\{[ \t]*\n[\s\S]*?^}[ \t]*$",
                     patch, bp.read_text())
    expected = set(wanted) | {OVERRIDE_MODULE}
    require(set(applied) == expected, "Generated modules changed: " +
            ", ".join(sorted(expected - set(applied))))
    # Disabled manifests must not be selected by PRODUCT_PACKAGES; source
    # providers own the installed fragments. Do not drop their stock files.
    lines = mk.read_text().splitlines(keepends=True)
    output = []
    active = False
    removed = set()
    for line in lines:
        stripped = line.strip()
        if not active:
            match = re.match(r"^PRODUCT_PACKAGES\s*(?:\+=|:=|=)\s*(.*)$", stripped)
            if not match:
                output.append(line)
                continue
            require(not set(match[1].rstrip("\\").split()) & DISABLED_FRAGMENTS,
                    "Review inline fragment package list")
            active = stripped.endswith("\\")
            output.append(line)
            continue
        more = stripped.endswith("\\")
        word = stripped.rstrip("\\").strip()
        if word in DISABLED_FRAGMENTS:
            removed.add(word)
            if not more:
                require(output and output[-1].rstrip().endswith("\\"),
                        "Unexpected PRODUCT_PACKAGES termination")
                output[-1] = output[-1].rstrip().removesuffix("\\").rstrip() + "\n"
        else:
            require(not set(word.split()) & DISABLED_FRAGMENTS,
                    "Review nonstandard fragment package list")
            output.append(line)
        active = more
    bp.write_text(content)
    mk.write_text("".join(output))
    return {"module_properties": applied, "disabled_fragment_packages_removed": sorted(removed)}

def regular(root, rel):
    p = root / rel
    return p.is_file() and not p.is_symlink() and p.resolve() == p.absolute()

def copy_metadata(repo, stage):
    for name in ("native-display-v5.mk", "native-display-v5.json"):
        shutil.copy2(repo / name, stage / name)
    shutil.copytree(repo / "firmware/11.5.6", stage / "firmware/11.5.6")

def retained_runtime(device, dump, blobs, direct, v5):
    """Validate the explicit audited stock path policy without following links."""
    policy = json.loads((device / RETENTION).read_text())
    require(policy["format"] == 1 and policy["device"] == "NX809J"
            and policy["stock_release"] == "11.5.6MR1-GB", "Wrong runtime retention policy")
    configs, links, libraries, review = (policy[k] for k in
        ("configs", "symlinks", "extract_utils_libraries", "remaining_review"))
    names = list(configs) + list(links) + list(libraries) + list(review)
    require(len(names) == len(set(names)) == policy["stock_missing_paths"],
            "Retention policy paths overlap or accounting differs")
    for name in names:
        require(bool(re.fullmatch(r"[A-Za-z0-9_./@+-]+", name)) and
                str(safe_rel("vendor/" + name)) == "vendor/" + name,
                "Unsafe retention path: " + name)
    special = {Path("vendor") / name for name in list(configs) + list(links)}
    require(not special.intersection(set(blobs) | set(direct) | v5 |
                                     set(SOURCE_INTERFACES) | set(SOURCE_CONFIGS) | set(SOURCE_RUNTIME_LIBRARIES)),
            "Runtime retention overlaps an existing declared owner")
    for name in libraries:
        src = Path("vendor") / name
        require(blobs.get(src) == src, "Missing extract-utils library declaration: " + name)
    files = {}
    for name in configs:
        require(name.startswith("etc/"), "Only explicit configuration paths may use direct copy")
        rel = Path("vendor") / name
        require(regular(dump, rel), "Missing/nonregular stock configuration: " + name)
        files[name] = sha(dump / rel)
    for name, target in links.items():
        path = dump / "vendor" / name
        require(path.parent.resolve() == path.parent.absolute() and path.is_symlink()
                and os.readlink(path) == target, "Stock symlink differs: " + name)
        require(bool(re.fullmatch(r"[A-Za-z0-9_./@+-]+", target)) and
                ".." not in Path(target).parts and os.path.normpath(target) == target,
                "Unsafe/unclean symlink target: " + target)
    return {"configs": files, "symlinks": links, "extract_utils_libraries": libraries,
            "remaining_review": review, "policy_sha256": sha(device / RETENTION)}


def generate_runtime(stage, dump, retention):
    """Generate explicit copy rules and native Soong symlink modules."""
    bp, mk = stage / "Android.bp", stage / "NX809J-vendor.mk"
    bp_text, mk_text = bp.read_text(), mk.read_text()
    bp_add, mk_add = [], ["\n# Verified stock runtime configuration and symlink retention."]
    mapper_provider = {}
    for name, expected in sorted(retention["configs"].items()):
        rel = Path(name)
        dst = stage / "stock-runtime" / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        require(dst.parent.resolve() == dst.parent.absolute() and not dst.exists()
                and not dst.is_symlink(), "Conflicting config source: " + name)
        shutil.copy2(dump / "vendor" / rel, dst)
        require(sha(dst) == expected, "Configuration changed during copy: " + name)
        if name == "etc/vintf/manifest/mapper.qti.xml":
            # The selected stock mapper prebuilt lacks the source module's
            # VINTF fragment. Attach the exact stock declaration to that
            # preferred prebuilt; the probe removes only the inactive source
            # module's duplicate fragment recipe in its private namespace.
            native_mapper_signature(dst)
            bp_text = attach_stock_fragment(bp_text)
            mapper_provider = {
                "path": name, "module": "mapper.qti",
                "provider": "hardware/qcom-caf/sm8850/display/hal/gralloc/mapper.qti.xml",
                "stock_sha256": expected,
                "installed_by": "preferred-stock-prebuilt-vintf-fragment",
            }
        elif name in BT_CONFIG_PROVIDERS:
            # Existing recipe ownership does not imply product selection.
            # Select every required config explicitly; do not add PCF rules.
            mk_add.append("PRODUCT_PACKAGES += " + BT_CONFIG_PROVIDERS[name]["module"])
            continue
        else:
            require(not name.startswith("etc/vintf/"),
                    "Unreviewed VINTF config must not use PRODUCT_COPY_FILES: " + name)
            mk_add.append("PRODUCT_COPY_FILES += vendor/nubia/NX809J/stock-runtime/" +
                          name + ":$(TARGET_COPY_OUT_VENDOR)/" + name)
    source_rfs = {}
    source_cne_link = {}
    for name, target in sorted(retention["symlinks"].items()):
        if name == "app/CneApp/lib/arm64/libvndfwk_detect_jni.qti_vendor.so":
            # Explicitly select the existing link provider: it was defined
            # in the graph but absent from the installed vendor. Keep the
            # separate stock JNI companion and check its installed digest.
            require(target == "/vendor/lib64/libvndfwk_detect_jni.qti_vendor.so",
                    "Unexpected stock CNE link target")
            source_cne_link[name] = {
                "module": "CneApp.libvndfwk_detect_jni.qti_vendor_symlink",
                "provider": "vendor/qcom/opensource/core-utils-vendor/fwk-detect/Android.bp",
                "target": target,
            }
            mk_add.append("PRODUCT_PACKAGES += " + source_cne_link[name]["module"])
            continue
        if name.startswith("rfs/"):
            # These exact destinations are implemented by RR/LineageOS
            # hardware/qcom-caf/common. Verify the real source modules and
            # installed targets in the probe, rather than installing twice.
            module = name.replace("/", "_") + "_symlink"
            source_rfs[name] = {"module": module, "target": target}
            mk_add.append("PRODUCT_PACKAGES += " + module)
            continue
        module = "nx809j_stock_link_" + hashlib.sha256(name.encode()).hexdigest()[:24]
        require(module not in bp_text and module not in mk_text, "Duplicate symlink module")
        bp_add.append("\ninstall_symlink {\n"
                      "    name: " + json.dumps(module) + ",\n"
                      "    soc_specific: true,\n"
                      "    installed_location: " + json.dumps(name) + ",\n"
                      "    symlink_target: " + json.dumps(target) + ",\n"
                      "}\n")
        mk_add.append("PRODUCT_PACKAGES += " + module)
    require(len(re.findall(r"(?m)^\s*mapper\.qti(?:\s*\\)?\s*$", mk_text))
            + len(re.findall(r"(?m)^PRODUCT_PACKAGES\s*\+=\s*mapper\.qti\s*$", mk_text)) >= 1,
            "Generated stock mapper not selected; inspect product rules")
    bp.write_text(bp_text + "".join(bp_add))
    mk.write_text(mk_text + "\n".join(mk_add) + "\n")
    return source_rfs, source_cne_link, mapper_provider


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", type=Path, default=next((p for p in Path(__file__).resolve().parents if (p / DEVICE).is_dir()), Path.cwd()))
    source = ap.add_mutually_exclusive_group(required=True)
    source.add_argument("--super", type=Path, help="Original 11.5.6 raw super.img")
    source.add_argument("--vendor-image", type=Path, help="Exact audited extracted vendor_a.img")
    ap.add_argument("--bin", type=Path, help="RR host tools directory (default out/host/linux-x86/bin)")
    ap.add_argument("--work", type=Path, required=True, help="New directory OUTSIDE the RR checkout")
    ap.add_argument("--reuse-work", type=Path, help="Reuse an earlier verified raw dump and per-file inventory; does not reuse generated files")
    ap.add_argument("--generate", action="store_true", help="Generate blobs and makefiles only in the isolated staging root")
    a = ap.parse_args()
    root = a.root.resolve()
    device, vendor = root / DEVICE, root / VENDOR
    out = a.work.resolve()
    require(not a.work.exists() and not a.work.is_symlink() and not out.is_relative_to(root),
            "Choose a new work directory outside the source checkout")
    require((device / CANDIDATE).is_file(), "Sync the experimental device branch")
    require((vendor / RECIPE).is_file() and (vendor / CONTRACT).is_file(), "Missing pinned vendor contracts")
    b = (a.bin or root / "out/host/linux-x86/bin").resolve()
    tools = ["fsck.erofs", "avbtool"] + (["lpunpack"] if a.super else [])
    for name in tools:
        require(os.access(b / name, os.X_OK), "Missing host tool " + str(b / name))
    recipe = json.loads((vendor / RECIPE).read_text())
    contract = json.loads((vendor / CONTRACT).read_text())
    require(recipe["device"] == "NX809J" and recipe["target"] == "11.5.6MR1-GB" and
            recipe["android_vendor_sdk"] == 36, "Incorrect stock recipe")
    require(contract["baseline"] == "native-sm8850-v5" and len(contract["files"]) == 8,
            "Incorrect V5 contract")
    blobs = file_list(device / CANDIDATE)
    v5 = {Path("vendor") / p for p in contract["files"]}
    require(not v5.intersection(blobs), "Candidate attempts to replace an eight-file V5 target")
    direct = direct_copy_rules(device)
    require(not set(direct).intersection(blobs), "Manual copy targets overlap extract-utils targets")
    require(not set(direct).intersection(v5), "Manual copy targets overlap source-built V5")
    require(not (set(SOURCE_INTERFACES) | set(SOURCE_CONFIGS) | set(SOURCE_RUNTIME_LIBRARIES)).intersection(set(blobs) | set(direct) | v5),
            "Stock source-owned path would compete with a build target")
    out.mkdir(parents=True)
    images = out / "images"
    images.mkdir()
    if a.super:
        run(b / "lpunpack", "-p", "vendor_a", a.super.resolve(strict=True), images)
        image = images / "vendor_a.img"
    else:
        image = a.vendor_image.resolve(strict=True)
    expected = recipe["target_vendor"]
    require(image.is_file() and image.stat().st_size == expected["size"] and
            sha(image) == expected["sha256"], "Input is not the exact audited July 11.5.6 vendor")
    verify = images / "vendor.img"
    verify.symlink_to(image)
    run(b / "avbtool", "verify_image", "--image", verify)
    run(b / "fsck.erofs", image)
    reused = None
    if a.reuse_work:
        reused = a.reuse_work.resolve(strict=True)
        require(reused != out and not reused.is_relative_to(root), "Reuse an earlier external extraction directory")
        previous = json.loads((reused / "inventory.json").read_text())
        require(previous["device"] == "NX809J" and previous["input_sha256"] == expected["sha256"],
                "Earlier inventory does not match the pinned stock image")
        # Repeated probes may reuse the same original verified extraction.
        # Only follow its recorded canonical external dump, never a generated
        # vendor tree or a symlink. The originating receipt must agree.
        dump = Path(previous["raw_dump_path"])
        require(dump.is_absolute() and dump.name == "dump" and dump.is_dir()
                and not dump.is_symlink() and dump.resolve(strict=True) == dump
                and not dump.is_relative_to(root) and not dump.is_relative_to(out)
                and not out.is_relative_to(dump),
                "Earlier raw dump is unavailable or unsafe; run a fresh extraction")
        origin = json.loads((dump.parent / "inventory.json").read_text())
        require(origin["device"] == "NX809J" and origin["input_sha256"] == expected["sha256"]
                and origin["raw_dump_path"] == str(dump),
                "Original raw dump receipt does not match the pinned vendor image")
        # Rehash every current declared source and compare it to the recorded
        # verified stock extraction. Never reuse the partially generated vendor.
        recorded = previous["present"]
        for dst, src in blobs.items():
            entry = recorded.get(str(dst), {})
            require(entry.get("source") == str(src) and regular(dump, src)
                    and entry.get("sha256") == sha(dump / src),
                    "Earlier dump lacks a verified matching source: " + str(src)
                    + " (run a fresh extraction instead)")
        # Earlier V4 receipts list USB as a generated blob; later receipts
        # list it separately as a source-owned comparison input.
        for src in SOURCE_INTERFACES:
            entry = previous.get("source_interface_replacements", {}).get(str(src), recorded.get(str(src), {}))
            require(regular(dump, src) and entry.get("sha256") == sha(dump / src),
                    "Earlier dump lacks a verified source-owned interface: " + str(src)
                    + " (run a fresh extraction instead)")
        for src in SOURCE_CONFIGS:
            entry = previous.get("source_config_replacements", {}).get(str(src), recorded.get(str(src), {}))
            require(regular(dump, src) and entry.get("sha256") == sha(dump / src),
                    "Earlier dump lacks a verified source-owned config: " + str(src)
                    + " (run a fresh extraction instead)")
        for src in SOURCE_RUNTIME_LIBRARIES:
            entry = previous.get("source_runtime_replacements", {}).get(str(src), recorded.get(str(src), {}))
            require(regular(dump, src) and entry.get("sha256") == sha(dump / src),
                    "Earlier dump lacks a verified source-owned runtime library: " + str(src))
        recorded_direct = previous.get("direct_copy_present", {})
        for src in direct:
            entry = recorded_direct.get(str(src), {})
            require(regular(dump, src) and entry.get("sha256") == sha(dump / src),
                    "Earlier dump lacks a verified manual-copy source: " + str(src)
                    + " (run a fresh extraction instead)")
        print("Reusing verified raw dump:", dump, flush=True)
    else:
        dump = out / "dump"
        dump.mkdir()
        run(b / "fsck.erofs", "--extract=" + str(dump / "vendor"), image)
    qspa_receipt = boot_contract.qspa_receipt(dump / "vendor")
    service_receipt = boot_contract.service_receipt(dump / "vendor")
    direct_hal_receipt = boot_contract.direct_hal_receipt(dump / "vendor")
    if reused:
        require(previous.get("boot_contract_qspa") == qspa_receipt,
                "Fresh extraction required for newly verified QSPA runtime files")
        require(previous.get("boot_contract_services") == service_receipt,
                "Fresh extraction required for newly verified live service files")
        require(previous.get("boot_contract_direct_hal") == direct_hal_receipt,
                "Fresh extraction required for direct HAL manifests")
    present, missing = {}, {}
    for dst, src in sorted(blobs.items()):
        if regular(dump, src):
            present[str(dst)] = {"source": str(src), "sha256": sha(dump / src)}
        else:
            missing[str(dst)] = str(src)
    direct_present = {
        str(p): {"source": str(p), "sha256": sha(dump / p)}
        for p in sorted(direct) if regular(dump, p)
    }
    direct_missing = sorted(str(p) for p in direct if str(p) not in direct_present)
    source_interfaces = {
        str(p): {"source": str(p), "module": module, "install_package": module + ".vendor", "sha256": sha(dump / p)}
        for p, module in SOURCE_INTERFACES.items() if regular(dump, p)
    }
    require(len(source_interfaces) == len(SOURCE_INTERFACES), "Missing stock source-owned interface comparison input")
    source_configs = {
        str(p): {"source": str(p), **provider, "sha256": sha(dump / p)}
        for p, provider in SOURCE_CONFIGS.items() if regular(dump, p)
    }
    require(len(source_configs) == len(SOURCE_CONFIGS), "Missing stock source-owned config comparison input")
    source_runtime = {
        str(p): {"source": str(p), **provider, "install_package": provider["module"] + ".vendor",
                 "sha256": sha(dump / p)}
        for p, provider in SOURCE_RUNTIME_LIBRARIES.items() if regular(dump, p)
    }
    require(len(source_runtime) == len(SOURCE_RUNTIME_LIBRARIES), "Missing stock source-owned runtime library")
    retention = retained_runtime(device, dump, blobs, direct, v5)
    require(not dependency.PATHS.intersection(set(blobs) | set(direct) | v5 | set(SOURCE_INTERFACES) | set(SOURCE_CONFIGS) | set(SOURCE_RUNTIME_LIBRARIES)),
            "Runtime dependency paths overlap existing owners")
    dependency_receipt = dependency.receipt(dump)
    require(set(dependency_receipt["libraries"]) <= set(retention["remaining_review"]),
            "Dependency paths not in reviewed omission inventory")
    if reused:
        require(previous.get("runtime_dependency_policy") == dependency_receipt,
                "Fresh stock extraction required for newly reviewed dependency paths")
    if reused:
        require(previous.get("runtime_retention") == retention,
                "Earlier dump has no matching runtime-retention receipts; run fresh extraction")
    selected = (set(blobs.values()) | v5 | set(direct) | set(SOURCE_INTERFACES) | set(SOURCE_CONFIGS)
                | set(SOURCE_RUNTIME_LIBRARIES) | dependency.PATHS | {Path("vendor") / name for name in list(retention["configs"]) + list(retention["symlinks"])})
    stock_unlisted = []
    for base, dirs, files in os.walk(dump / "vendor", followlinks=False):
        for name in files + [d for d in dirs if (Path(base) / d).is_symlink()]:
            rel = (Path(base) / name).relative_to(dump)
            if rel not in selected:
                stock_unlisted.append(str(rel))
    direct_review = {
        str(p): {"referenced_by": refs, "in_candidate": p in blobs,
                 "in_stock_vendor": str(p) in direct_present}
        for p, refs in sorted(direct.items())
    }
    report = {
        "direct_device_makefile_references": direct_review,
        "direct_copy_present": direct_present, "direct_copy_missing": direct_missing,
        "source_interface_replacements": source_interfaces,
        "source_config_replacements": source_configs,
        "source_runtime_replacements": source_runtime,
        "runtime_retention": retention,
        "runtime_dependency_policy": dependency_receipt,
        "boot_contract_qspa": qspa_receipt,
        "boot_contract_services": service_receipt,
        "boot_contract_direct_hal": direct_hal_receipt,
        "unresolved_direct_device_paths": sorted(direct_review),
        "input_sha256": expected["sha256"], "device": "NX809J",
        "candidate_entries": len(blobs), "present": present, "missing": missing,
        "stock_unlisted": sorted(stock_unlisted), "source_built_v5": sorted(map(str, v5)),
        "status": "inventory-only", "runtime_validated": False,
        "raw_dump_path": str(dump), "reused_work": str(reused) if reused else None,
    }
    dump_json(out / "inventory.json", report)
    (out / "missing.txt").write_text("".join(f"{d}\t{s}\n" for d, s in missing.items()))
    (out / "direct-copy-missing.txt").write_text("".join(p + "\n" for p in direct_missing))
    (out / "stock-unlisted.txt").write_text("".join(s + "\n" for s in sorted(stock_unlisted)))
    print(f"Declared: {len(blobs)}; stock files found: {len(present)}; missing: {len(missing)}")
    print(f"Manual direct-copy sources: {len(direct)}; stock files found: {len(direct_present)}; missing: {len(direct_missing)}")
    print("Inventory:", out / "inventory.json")
    if not a.generate:
        return
    require(not missing, "Unresolved source paths; review missing.txt (no old-blob fallback)")
    require(not direct_missing, "Unresolved manual stock sources; review direct-copy-missing.txt")
    # Extract-utils derives the Android root from its own real path. Copy it
    # into staging (do not symlink it); only the read-only tools are shared.
    stage = out / "source-root"
    staged_device, staged_vendor = stage / DEVICE, stage / VENDOR
    staged_device.mkdir(parents=True)
    staged_vendor.mkdir(parents=True)
    utils = root / "tools/extract-utils"
    require((utils / "extract_utils/main.py").is_file(), "Missing RR tools/extract-utils")
    shutil.copytree(utils, stage / "tools/extract-utils",
                    ignore=shutil.ignore_patterns(".git", "__pycache__"))
    for name in ("prebuilts", "system", "lineage"):
        if (root / name).is_dir():
            (stage / name).symlink_to(root / name, target_is_directory=True)
    shutil.copy2(device / "extract-files.py", staged_device / "extract-files.py")
    shutil.copy2(device / CANDIDATE, staged_device / "proprietary-files.txt")
    if (device / "setup-makefiles.py").is_file():
        shutil.copy2(device / "setup-makefiles.py", staged_device / "setup-makefiles.py")
    env = os.environ.copy()
    env["PYTHONPATH"] = str(stage / "tools/extract-utils")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    print("Extract-utils detailed log:", out / "extract-utils.log", flush=True)
    with (out / "extract-utils.log").open("w") as log:
        run(sys.executable, staged_device / "extract-files.py", "--no-cleanup", dump,
            cwd=staged_device, env=env, stdout=log, stderr=subprocess.STDOUT)
    # Some extract-utils versions return zero on incomplete extraction.
    # An empty vendor stage ensures no stale fallback, and we check all files.
    absent = [str(p) for p in blobs if not regular(staged_vendor / "proprietary", p)]
    require(not absent, "Extraction incomplete: " + ", ".join(absent[:20]))
    for name in MAKEFILES:
        require((staged_vendor / name).is_file() and (staged_vendor / name).stat().st_size > 0,
                "Extraction did not generate " + name)
    for p in v5:
        require(not (staged_vendor / "proprietary" / p).exists(), "Unexpected V5 prebuilt " + str(p))
    for p, module in SOURCE_INTERFACES.items():
        path = staged_vendor / "proprietary" / p
        require(not path.exists() and not path.is_symlink(), "Unexpected source interface prebuilt " + str(p))
        require(not re.search(r'(?m)^    name: "' + re.escape(module) + r'",', (staged_vendor / "Android.bp").read_text()),
                "Unexpected source interface module " + module)
    for p, provider in SOURCE_CONFIGS.items():
        path = staged_vendor / "proprietary" / p
        require(not path.exists() and not path.is_symlink(), "Unexpected duplicate source config " + str(p))
        require(not re.search(r'(?m)^    name: "' + re.escape(provider["module"]) + r'",', (staged_vendor / "Android.bp").read_text()),
                "Unexpected duplicate source config module " + provider["module"])
    for p, provider in SOURCE_RUNTIME_LIBRARIES.items():
        path = staged_vendor / "proprietary" / p
        require(not path.exists() and not path.is_symlink(), "Unexpected duplicate runtime library " + str(p))
        require(not re.search(r'(?m)^    name: "' + re.escape(provider["module"]) + r'",',
                              (staged_vendor / "Android.bp").read_text()),
                "Unexpected duplicate runtime module " + provider["module"])
    # Existing device PRODUCT_COPY_FILES rules own these destinations.
    # Keep the raw source files outside proprietary-files.txt, so extract-utils
    # does not generate competing install rules or apply ELF fixups to them.
    direct_hashes = {}
    for p in sorted(direct):
        dst = staged_vendor / "proprietary" / p
        require(not dst.exists() and not dst.is_symlink(),
                "Manual copy source overlaps generated output: " + str(p))
        dst.parent.mkdir(parents=True, exist_ok=True)
        require(dst.parent.resolve() == dst.parent.absolute(), "Unsafe generated parent path: " + str(p))
        shutil.copy2(dump / p, dst)
        digest = sha(dst)
        require(digest == direct_present[str(p)]["sha256"],
                "Manual copy digest differs from raw stock: " + str(p))
        direct_hashes[str(p)] = digest
    report["preserved_build_selections"] = restore_build_selections(staged_vendor)
    copy_metadata(vendor, staged_vendor)
    mk = staged_vendor / "NX809J-vendor.mk"
    with mk.open("a") as f:
        f.write("\n# Preserve source-built V5 targets.\n$(call inherit-product, vendor/nubia/NX809J/native-display-v5.mk)\n")
        f.write("\n# Install RR's frozen vendor AIDL variant, not the OEM prebuilt.\n")
        for module in SOURCE_INTERFACES.values():
            f.write("PRODUCT_PACKAGES += " + module + ".vendor\n")
        f.write("\n# Install the verified RR provider instead of a duplicate proprietary config.\n")
        for provider in SOURCE_CONFIGS.values():
            f.write("PRODUCT_PACKAGES += " + provider["module"] + "\n")
        f.write("\n# RR owns vendor variant of the CNE JNI library; keep stock companion.\n")
        for provider in SOURCE_RUNTIME_LIBRARIES.values():
            f.write("PRODUCT_PACKAGES += " + provider["module"] + ".vendor\n")
    (report["source_rfs_symlink_providers"], report["source_cne_symlink_provider"],
     report["source_mapper_vintf_provider"]) = generate_runtime(staged_vendor, dump, retention)
    require(len(report["source_rfs_symlink_providers"]) == 84 and
            len(report["source_cne_symlink_provider"]) == 1 and
            report["source_mapper_vintf_provider"].get("path") == "etc/vintf/manifest/mapper.qti.xml",
            "Unexpected source provider inventory")
    print("Existing RR RFS link modules:", len(report["source_rfs_symlink_providers"]),
          "existing CNE link:", len(report["source_cne_symlink_provider"]), flush=True)
    dependency.generate(staged_vendor, dump, dependency_receipt)
    boot_contract.generate_qspa(staged_vendor, dump / "vendor", qspa_receipt)
    boot_contract.generate_services(staged_vendor, dump / "vendor", service_receipt)
    boot_contract.generate_direct_hal(staged_vendor, dump / "vendor", direct_hal_receipt, set(direct_present))
    report["source_bt_config_providers"] = bt_receipts(retention["configs"])
    print("Retained five existing RR Bluetooth configuration providers with stock receipts.", flush=True)
    for name in retention["extract_utils_libraries"]:
        rel = Path("vendor") / name
        require(sha(staged_vendor / "proprietary" / rel) == present[str(rel)]["sha256"],
                "CNE JNI library changed during extraction: " + name)
    print("Source-owned runtime library comparison receipts:", source_runtime, flush=True)
    print("Retained stock runtime configs:", len(retention["configs"]),
          "symlink declarations:", len(retention["symlinks"]),
          "CNE libraries:", len(retention["extract_utils_libraries"]), flush=True)
    report["status"] = "generated-candidate-needs-build-and-runtime-review"
    report["generated_makefiles"] = {name: sha(staged_vendor / name) for name in MAKEFILES}
    report["unresolved_direct_device_paths"] = [
        p for p in direct_review if not regular(staged_vendor / "proprietary", Path(p))
    ]
    require(not report["unresolved_direct_device_paths"], "Unresolved manual copy destinations")
    report["generated_direct_copy_sha256"] = direct_hashes
    report["generated_blob_sha256"] = {
        str(p): sha(staged_vendor / "proprietary" / p) for p in sorted(blobs)
    }
    # Explicitly prove the OEM init command fix is the only byte change.
    init_path = "vendor/etc/init/hw/init.vendor.rc"
    original_rc = (dump / init_path).read_bytes()
    fixed_rc = (staged_vendor / "proprietary" / init_path).read_bytes()
    pattern = rb"(?m)^([ \t]*)concat_props_zte([ \t]*)(?=\r?$)"
    replacement = rb"\1# concat_props_zte  # Disabled: ZTE-custom init keyword not available in AOSP/LineageOS\2"
    expected_rc, count = re.subn(pattern, replacement, original_rc)
    require(count == 1 and fixed_rc == expected_rc,
            "Unexpected concat_props_zte fixup; review raw and generated init.vendor.rc")
    report["stock_init_fixups"] = {
        init_path: {"stock_sha256": sha(dump / init_path),
                    "patched_sha256": sha(staged_vendor / "proprietary" / init_path),
                    "changed_commands": count,
                    "policy": "Existing RR production omission of unavailable ZTE builtin"}
    }
    dump_json(out / "inventory.json", report)
    print("Preserved production build selections:", report["preserved_build_selections"])
    print("Source-owned interfaces (stock comparison receipts):", source_interfaces)
    print("Source-owned configs (stock comparison receipts):", source_configs)
    print(f"Preserved {len(direct_hashes)} byte-identical manual stock sources; unresolved direct paths: 0")
    print("Generated candidate:", staged_vendor)
    print("Do NOT replace the production vendor or flash a build yet. Review generated rules and missing runtime paths first.")

if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, OSError, ValueError, subprocess.CalledProcessError) as e:
        sys.exit("STOP: " + str(e))


