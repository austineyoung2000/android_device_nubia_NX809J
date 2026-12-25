#!/usr/bin/env bash
# Experimental graph or vendor image build. Private bind mount; no normal OTA packaging.
set -euo pipefail
[[ $# == 1 || $# == 2 ]] || { echo "Usage: $0 /path/to/completed-extraction [--vendor-image]" >&2; exit 2; }
TARGET=nothing
if [[ $# == 2 ]]; then
    [[ "$2" == "--vendor-image" ]] || { echo "Unknown option: $2" >&2; exit 2; }
    TARGET=vendorimage
fi
[[ $EUID != 0 ]] || { echo "Run as your normal build user, not root" >&2; exit 2; }

SRC=$(pwd -P)
TOOLS_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
WORK=$(realpath -- "$1")
CANDIDATE="$WORK/source-root/vendor/nubia/NX809J"
MOUNTPOINT="$SRC/vendor/nubia/NX809J"
OUT="out/nx809j-source-vendor-probe"
DBASE="dff363861f078874ce2ced50b74090463f843791"

[[ -f "$SRC/build/envsetup.sh" && -d "$MOUNTPOINT" && -d "$CANDIDATE" ]] ||
    { echo "Run from RR root with a completed extraction" >&2; exit 1; }
[[ "$WORK" != "$SRC" && "$WORK" != "$SRC/"* ]] ||
    { echo "Extraction must remain outside the RR checkout" >&2; exit 1; }

python3 - "$WORK" "$TOOLS_DIR" <<'PY'
import hashlib, json, re, sys
from pathlib import Path
sys.path.insert(0, sys.argv[2])
from mapper_vintf import native_mapper_signature, verify_prebuilt_fragment
from bt_config_policy import verify_source as verify_bt_source
work = Path(sys.argv[1])
report = json.loads((work / "inventory.json").read_text())
assert report["status"] == "generated-candidate-needs-build-and-runtime-review"
assert not report["missing"] and not report["direct_copy_missing"] and not report["unresolved_direct_device_paths"]
assert report["preserved_build_selections"]["module_properties"]["libtensorflowlite_jni_nubia_vendor"]["overrides"] == ["libtensorflowlite_jni"]
root = work / "source-root/vendor/nubia/NX809J"
usb = "vendor/lib64/android.hardware.usb-V3-ndk.so"
assert report["source_interface_replacements"][usb]["module"] == "android.hardware.usb-V3-ndk"
assert not (root / "proprietary" / usb).exists()
source = Path("hardware/interfaces/usb/aidl/Android.bp").read_text()
assert re.search(r'vendor_available:\s*true', source)
assert re.search(r'version:\s*"3"', source) and re.search(r'frozen:\s*true', source)
print("Verified RR source USB AIDL V3 is frozen and vendor-available.")
qspa = "vendor/etc/qspa_application_packages.xml"
config = report["source_config_replacements"][qspa]
assert config["module"] == "qspa_application_packages.xml"
assert not (root / "proprietary" / qspa).exists()
qpa = Path(config["provider"])
assert qpa.is_file() and 'name: "qspa_application_packages.xml"' in (qpa.parent / "Android.bp").read_text()
stock_hash = config["sha256"]
source_hash = hashlib.sha256(qpa.read_bytes()).hexdigest()
print("QSPA stock XML SHA-256:", stock_hash)
print("QSPA RR provider SHA-256:", source_hash)
assert stock_hash == source_hash, "QSPA RR provider differs from verified stock XML"
print("QSPA stock/RR provider byte parity: identical")
gpu = "vendor/lib64/libtensorflowlite_gpu_jni.so"
assert gpu in report["generated_blob_sha256"]
with (root / "proprietary" / gpu).open("rb") as f:
    assert hashlib.file_digest(f, "sha256").hexdigest() == report["generated_blob_sha256"][gpu]
assert re.search(r'(?m)^    name: "libtensorflowlite_gpu_jni",', (root / "Android.bp").read_text())
print("Verified the generated vendor owns the extracted Nubia GPU JNI library.")
for f, expected in report["generated_makefiles"].items():
    assert hashlib.sha256((root / f).read_bytes()).hexdigest() == expected, f
print("Verified generated makefiles and recorded build selections.")
retention = report.get("runtime_retention")
if not retention:
    sys.exit("Fresh runtime-retention extraction required before this probe")
stock = Path(report["raw_dump_path"]) / "vendor"
for name, expected in retention["configs"].items():
    for f in (stock / name, root / "stock-runtime" / name):
        if not f.is_file() or f.is_symlink() or hashlib.sha256(f.read_bytes()).hexdigest() != expected:
            sys.exit("Retained configuration hash mismatch: " + str(f))
for name, target in retention["symlinks"].items():
    path = stock / name
    if not path.is_symlink() or path.readlink().as_posix() != target:
        sys.exit("Retained stock link mismatch: " + name)
for name in retention["extract_utils_libraries"]:
    rel = "vendor/" + name
    expected = report["present"][rel]["sha256"]
    path = root / "proprietary" / rel
    if not path.is_file() or path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        sys.exit("Retained CNE library hash mismatch: " + name)
# The original stock comparison stays available, but only RR's vendor
# variant may install libvndfwk_detect_jni.qti.so. Do not mask system_ext.
cne = "vendor/lib64/libvndfwk_detect_jni.qti.so"
entry = report["source_runtime_replacements"][cne]
assert entry["module"] == "libvndfwk_detect_jni.qti"
source = Path(entry["provider"]).read_text()
blocks = re.findall(r"(?m)^cc_library_shared\s*\{\n[\s\S]*?^\}", source)
matches = [b for b in blocks if 'name: "libvndfwk_detect_jni.qti",' in b]
assert len(matches) == 1 and re.search(r"vendor_available:\s*true", matches[0]) and re.search(r"system_ext_specific:\s*true", matches[0])
assert not (root / "proprietary" / cne).exists()
assert not re.search(r'(?m)^    name: "(libvndfwk_detect_jni.qti|libvndfwk_detect_jni_qti_nubia_vendor)",', (root / "Android.bp").read_text())
assert hashlib.sha256((stock / "lib64/libvndfwk_detect_jni.qti.so").read_bytes()).hexdigest() == entry["sha256"]
assert "PRODUCT_PACKAGES += libvndfwk_detect_jni.qti.vendor\n" in (root / "NX809J-vendor.mk").read_text()
print("Verified single RR CNE JNI vendor provider and separate stock companion.")
# Verify actual source RFS module names, vendor partition and stock-equivalent
# literal/default targets. Soong config-selected alternate targets are caught
# by the exact installed symlink audit below; never silently rewrite them.
source_rfs = report.get("source_rfs_symlink_providers", {})
expected_rfs = {name: {"module": name.replace("/", "_") + "_symlink", "target": target}
                for name, target in retention["symlinks"].items() if name.startswith("rfs/")}
assert source_rfs == expected_rfs and len(source_rfs) == 84
common = Path("hardware/qcom-caf/common/Android.bp").read_text()
blocks = re.findall(r"(?m)^install_symlink\s*\{\n[\s\S]*?^\}", common)
generated_bp = (root / "Android.bp").read_text()
generated_mk = (root / "NX809J-vendor.mk").read_text()
for name, info in source_rfs.items():
    matches = [block for block in blocks if re.search(
        r'(?m)^\s*installed_location:\s*"' + re.escape(name) + r'",\s*$', block)]
    assert len(matches) == 1, "RFS module destination missing or repeated: " + name
    block = matches[0]
    assert re.search(r'(?m)^\s*name:\s*"' + re.escape(info["module"]) + r'",\s*$', block)
    assert re.search(r"(?m)^\s*vendor:\s*true,\s*$", block)
    direct = re.search(r'(?m)^\s*symlink_target:\s*"([^"]+)",\s*$', block)
    default = re.search(r'(?m)^\s*default:\s*"([^"]+)",\s*$', block)
    assert bool(direct) != bool(default), "Unexpected RFS target expression: " + name
    assert (direct or default).group(1) == info["target"], "RR RFS default differs from stock: " + name
    assert not re.search(r'(?m)^\s*installed_location:\s*"' + re.escape(name) + r'",\s*$', generated_bp)
    assert "PRODUCT_PACKAGES += " + info["module"] + "\n" in generated_mk
print("Verified 84 existing RR common RFS providers and stock-equivalent default targets.")
cne_link_path = "app/CneApp/lib/arm64/libvndfwk_detect_jni.qti_vendor.so"
cne_links = report["source_cne_symlink_provider"]
assert cne_links == {cne_link_path: {
    "module": "CneApp.libvndfwk_detect_jni.qti_vendor_symlink",
    "provider": "vendor/qcom/opensource/core-utils-vendor/fwk-detect/Android.bp",
    "target": retention["symlinks"][cne_link_path],
}}
cne_link = cne_links[cne_link_path]
cne_bp = Path(cne_link["provider"]).read_text()
cne_blocks = re.findall(r"(?m)^install_symlink\s*\{\n[\s\S]*?^\}", cne_bp)
cne_matches = [b for b in cne_blocks if 'name: "' + cne_link["module"] + '",' in b]
assert len(cne_matches) == 1
assert 'vendor: true,' in cne_matches[0]
assert 'installed_location: "' + cne_link_path + '",' in cne_matches[0]
assert 'symlink_target: "' + cne_link["target"] + '",' in cne_matches[0]
assert 'required: ["libvndfwk_detect_jni.qti_vendor"],' in cne_matches[0]
assert not re.search(r'(?m)^\s*installed_location:\s*"' + re.escape(cne_link_path) + r'",\s*$', generated_bp)
assert "PRODUCT_PACKAGES += " + cne_link["module"] + "\n" in generated_mk
print("Verified explicit selection of the existing stock-equivalent CNE symlink.")
mapper = "etc/vintf/manifest/mapper.qti.xml"
mapper_entry = report["source_mapper_vintf_provider"]
assert mapper_entry == {
    "path": mapper, "module": "mapper.qti",
    "provider": "hardware/qcom-caf/sm8850/display/hal/gralloc/mapper.qti.xml",
    "stock_sha256": retention["configs"][mapper],
    "installed_by": "preferred-stock-prebuilt-vintf-fragment",
}
mapper_source = Path(mapper_entry["provider"])
mapper_bp = mapper_source.with_name("Android.bp").read_text()
mapper_blocks = re.findall(r"(?m)^cc_library_shared\s*\{\n[\s\S]*?^\}", mapper_bp)
mapper_matches = [b for b in mapper_blocks if 'name: "mapper.qti",' in b]
assert len(mapper_matches) == 1 and 'vendor: true,' in mapper_matches[0]
assert 'vintf_fragments: ["mapper.qti.xml"],' in mapper_matches[0]
assert "nx809j_stock_mapper_vintf_fragment" not in generated_bp + generated_mk
verify_prebuilt_fragment(generated_bp)
assert "stock-runtime/" + mapper not in generated_mk
assert native_mapper_signature(mapper_source) == native_mapper_signature(stock / mapper)
print("Verified stock mapper fragment attached to the preferred stock mapper, with equivalent RR native declaration.")
verify_bt_source(Path.cwd(), report["source_bt_config_providers"], retention["configs"], root)
for bt_path, info in report["source_bt_config_providers"].items():
    assert "stock-runtime/" + bt_path not in generated_bp + generated_mk
    assert "PRODUCT_PACKAGES += " + info["module"] + "\n" in generated_mk
print("Verified retained stock config, symlink and CNE library inputs.")
PY

# The experimental device branch has only extractor/README/manifest changes
# relative to this device baseline. Keep the actual build configuration fixed.
git -C "$SRC/device/nubia/NX809J" cat-file -e "$DBASE^{commit}"
git -C "$SRC/device/nubia/NX809J" diff --exit-code "$DBASE" -- BoardConfig.mk device.mk firmware_pcf.mk
echo "Device tree changes relative to baseline (review):"
git -C "$SRC/device/nubia/NX809J" diff --stat "$DBASE"

for entry in \
    "core cd41ca0ccf7e562901193bcd2adaadfa43fb8e50" \
    "hal 5d4394810ea68c75cbe29b29f8f79b80f036e87a" \
    "intf 70a4f1221f36758cb22595470571fcee5b976561"
do
    read -r name expected <<< "$entry"
    path="$SRC/hardware/qcom-caf/sm8850/display/$name"
    [[ $(git -C "$path" rev-parse HEAD) == "$expected" ]] ||
        { echo "Unexpected native V5 $name revision" >&2; exit 1; }
    git -C "$path" diff --exit-code HEAD --
done

# The production device namespace still contains the legacy stock GPU JNI
# prebuilt. The experimental branch removes it; mimic that change inside
# the probe namespace without touching the real production device tree.
LEGACY="$SRC/device/nubia/NX809J/tflite_gpu"
EMPTY=""
if [[ -d "$LEGACY" ]]; then
    expected=$(git -C "$SRC/device/nubia/NX809J" rev-parse "$DBASE:tflite_gpu/Android.bp")
    observed=$(git hash-object --no-filters "$LEGACY/Android.bp")
    [[ "$observed" == "$expected" ]] ||
        { echo "Legacy GPU JNI module changed: expected $expected; found $observed" >&2; exit 1; }
    echo "Legacy device and extracted vendor GPU JNI hashes:"
    sha256sum "$LEGACY/libtensorflowlite_gpu_jni.so" "$CANDIDATE/proprietary/vendor/lib64/libtensorflowlite_gpu_jni.so"
    EMPTY=$(mktemp -d "$WORK/tflite-probe-empty.XXXXXXXX")
    trap 'rmdir -- "$EMPTY"' EXIT
fi

# NX809J has a prebuilt kernel shim, not a raw kernel source tree.
# The original RR custom generator writes relative O= under make -C and
# declares only a dummy output in sbox. Use a standard genrule for the
# actual three UAPI outputs inside this private probe namespace.
HEADER_BP="$SRC/vendor/rr/build/soong"
HEADER_PATCH=$(mktemp -d "$WORK/kernel-header-probe.XXXXXXXX")
cp -a "$HEADER_BP/." "$HEADER_PATCH/"
python3 - "$SRC" "$HEADER_PATCH" <<'PY'
import hashlib, os, re, subprocess, sys
from pathlib import Path

src, overlay = map(Path, sys.argv[1:])
raw = (src / "device/nubia/NX809J-kernel/Makefile").read_bytes()
blob = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
if blob != "75484736c75e38d84050ab27c031f57ad505572a":
    sys.exit("Unexpected kernel header shim; review before applying probe-only rule: " + blob)

headers = {
    "bionic/libc/kernel/uapi/asm-arm64/asm/signal.h": "asm/signal.h",
    "bionic/libc/kernel/uapi/asm-generic/signal.h": "asm-generic/signal.h",
    "bionic/libc/kernel/uapi/linux/eventpoll.h": "linux/eventpoll.h",
}
stage = overlay / "nx809j-probe-headers"
stage.mkdir()
for path, dest in headers.items():
    data = (src / path).read_bytes()
    if b"auto-generated" not in data.lower():
        sys.exit("Unexpected Bionic header: " + path)
    target = stage / "usr/include" / dest
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    print("Bionic UAPI source:", path, hashlib.sha256(data).hexdigest(), flush=True)

# Apply exactly the production cleaner to fresh copies in the work directory.
# The clean tool can access its normal Bionic/Clang dependencies outside sbox.
env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
subprocess.run(["bash", str(src / "vendor/rr/tools/clean_headers.sh"), str(stage)],
               cwd=src, env=env, check=True)
for dest in headers.values():
    data = (stage / "usr/include" / dest).read_bytes()
    prior = src / "out/soong/.intermediates/vendor/rr/build/soong/generated_kernel_includes/gen/usr/include" / dest
    print("Cleaned RR UAPI:", dest, hashlib.sha256(data).hexdigest(), flush=True)
    if prior.is_file():
        if prior.read_bytes() != data:
            sys.exit("Production generated-header mismatch; investigate before building: " + dest)
        print("Production header byte parity: identical", dest, flush=True)
    else:
        print("No prior normal output available for comparison:", dest, flush=True)

# Only replace the named prebuilt-kernel generator in the private overlay.
bp = overlay / "Android.bp"
if bp.is_symlink():
    sys.exit("Refusing to modify a symlink: " + str(bp))
text = bp.read_text()
start = text.index('lineage_generator {\n    name: "generated_kernel_includes",')
end = text.index("\n}\n", start) + 2
block = text[start:end]
if 'dep_root: "$(TARGET_KERNEL_SOURCE)"' not in block or "clean_headers.sh" not in block:
    sys.exit("RR kernel generator changed; review before applying probe")
outputs = ["usr/include/" + dest for dest in headers.values()]
inputs = ["nx809j-probe-headers/" + out for out in outputs]
# Soong standard genrule maps locations to the real sandbox inputs and
# outputs, and tracks all three output files rather than a dummy marker.
import json
lines = [
    'genrule {',
    '    name: "generated_kernel_includes",',
    '    srcs: ' + json.dumps(inputs) + ',',
    '    out: ' + json.dumps(outputs) + ',',
    '    ' + re.search(r'export_include_dirs:\s*\[[^\]]+\],', block).group(),
    '    cmd: "mkdir -p $(genDir)/usr/include/asm $(genDir)/usr/include/asm-generic $(genDir)/usr/include/linux && " +',
]
for i, (inp, out) in enumerate(zip(inputs, outputs)):
    tail = ' && " +' if i < len(outputs) - 1 else '",'
    lines.append('         "cp $(location ' + inp + ') $(location ' + out + ')' + tail)
lines.append('}')
bp.write_text(text[:start] + "\n".join(lines) + text[end:])
print("Prepared probe-only standard kernel header genrule:", bp, flush=True)
PY

# Declare real proprietary interface names using Android's metadata-only
# prebuilt_hidl_interfaces mechanism. Validate the exact RC/library evidence
# first; don't introduce a fake HAL or turn off any init verifier checks.
DEVICE_BP="$SRC/device/nubia/NX809J/Android.bp"
DEVICE_PATCH=$(mktemp "$WORK/device-hidl-probe.XXXXXXXX.bp")
python3 - "$SRC" "$WORK" "$DEVICE_BP" "$DEVICE_PATCH" <<'PY'
import hashlib, json, re, sys
from pathlib import Path

src, work, bp, patch = map(Path, sys.argv[1:])
report = json.loads((work / "inventory.json").read_text())
root = work / "source-root/vendor/nubia/NX809J/proprietary/vendor"
stock = Path(report["raw_dump_path"]) / "vendor"
expected = {
    "vendor.qti.hardware.wifi.wifilearner@1.0::IWifiStats",
    "vendor.qti.hardware.wigig.netperftuner@1.0::INetPerfTuner",
}
found = {}
for rc in sorted((root / "etc/init").rglob("*.rc")):
    for match in re.finditer(r"(?m)^\s*interface[ \t]+(\S+@[0-9]+\.[0-9]+::\w+)[ \t]+([^\s#]+)", rc.read_text(errors="surrogateescape")):
        found.setdefault(match[1], []).append((rc, match[2]))
if set(found) != expected:
    sys.exit("Unexpected extracted HIDL init declarations; review: " + repr(sorted(found)))
for name, declarations in sorted(found.items()):
    package = name.split("::", 1)[0]
    lib = Path("lib64") / (package + ".so")
    artifacts = {lib, *(rc.relative_to(root) for rc, instance in declarations)}
    for rel in sorted(artifacts):
        data = (root / rel).read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if report["generated_blob_sha256"].get("vendor/" + str(rel)) != digest:
            sys.exit("Candidate HIDL artifact differs from extraction receipt: " + str(rel))
        if (stock / rel).read_bytes() != data:
            sys.exit("Candidate HIDL artifact differs from stock: " + str(rel))
    if name.encode() + b"\0" not in (root / lib).read_bytes():
        sys.exit("Interface descriptor missing from stock library: " + name)
    print("Verified stock HIDL:", name, "instances:", ", ".join(instance for rc, instance in declarations), flush=True)

hidl_build = (src / "system/tools/hidl/build/hidl_interface.go").read_text()
if '"prebuilt_hidl_interfaces"' not in hidl_build:
    sys.exit("RR HIDL metadata-only module type not found; review")
common = (src / "hardware/qcom-caf/common/Android.bp").read_text()
if not re.search(r'prebuilt_hidl_interfaces\s*\{[^}]*"vendor\.qti\.hardware\.wigig\.netperftuner@1\.0::INetPerfTuner"[^}]*\}', common):
    sys.exit("RR common WiGig HIDL metadata declaration missing; review before building")
print("Verified existing RR common WiGig HIDL metadata; no duplicate added.", flush=True)
text = bp.read_text()
block = '''
// Stock 11.5.6 Wi-Fi learner metadata for init name validation only.
// WiGig INetPerfTuner is already declared by hardware/qcom-caf/common.
prebuilt_hidl_interfaces {
    name: "nx809j_stock_1156_hidl_interfaces",
    interfaces: [
        "vendor.qti.hardware.wifi.wifilearner@1.0::IWifiStats",
    ],
}
'''
# Check the precise production device Android.bp baseline or the already
# integrated experimental version. The probe never writes the source file.
base = "e4a9fd7b134bbf73eedae25c5a9683b66a7799da"
def blob_hash(s):
    data = s.encode()
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
if blob_hash(text) == base:
    updated = text + block
elif text.endswith(block) and blob_hash(text[:-len(block)]) == base:
    updated = text
else:
    sys.exit("Device Android.bp diverged from the pinned baseline or exact HIDL integration; review")
patch.write_text(updated)
print("Prepared probe-only stock HIDL metadata:", patch, flush=True)
PY

# Preserve existing RR production behavior for the OEM-only init builtin.
# The normal RR init parser lacks concat_props_zte; the production vendor
# source already comments out this standalone command. Stage the exact
# one-line fix (including CRLF/LF preservation) without editing the candidate.
INIT_REL="vendor/etc/init/hw/init.vendor.rc"
INIT_TARGET="$MOUNTPOINT/proprietary/$INIT_REL"
INIT_PATCH=$(mktemp "$WORK/init-vendor-probe.XXXXXXXX.rc")
python3 - "$WORK" "$INIT_REL" "$INIT_PATCH" <<'PY'
import hashlib, json, re, sys
from pathlib import Path

work, rel, patch = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
report = json.loads((work / "inventory.json").read_text())
raw = (Path(report["raw_dump_path"]) / rel).read_bytes()
candidate = (work / "source-root/vendor/nubia/NX809J/proprietary" / rel).read_bytes()
digest = lambda b: hashlib.sha256(b).hexdigest()
entry = report["present"][rel]
if entry["source"] != rel or entry["sha256"] != digest(raw):
    sys.exit("Stock init.vendor.rc differs from verified extraction receipt")
if report["generated_blob_sha256"][rel] != digest(candidate):
    sys.exit("Candidate init.vendor.rc differs from generation receipt")
pattern = rb"(?m)^([ \t]*)concat_props_zte([ \t]*)(?=\r?$)"
replacement = rb"\1# concat_props_zte  # Disabled: ZTE-custom init keyword not available in AOSP/LineageOS\2"
fixed, count = re.subn(pattern, replacement, raw)
if count != 1:
    sys.exit("Expected exactly one standalone stock concat_props_zte command; review")
if candidate not in (raw, fixed):
    sys.exit("Candidate init.vendor.rc has unexpected changes; review")
patch.write_bytes(fixed)
receipt = {
    "path": rel, "stock_sha256": digest(raw), "candidate_sha256": digest(candidate),
    "patched_sha256": digest(fixed), "changed_commands": count,
    "policy": "Existing RR production vendor: disable unavailable standalone concat_props_zte builtin",
}
Path(str(patch) + ".json").write_text(json.dumps(receipt, indent=2) + "\n")
print("Verified stock init input; applied one-line production-compatible fix:", patch, flush=True)
print("Stock init fixup receipt:", str(patch) + ".json", flush=True)
PY

# Explicitly select the identical RR QSPA provider. Older generated candidates
# omitted this package, so use a private makefile overlay without changing their
# inventory or rebuilding the extraction. New candidates already select it.
QSPA_MK="$MOUNTPOINT/NX809J-vendor.mk"
QSPA_PATCH=$(mktemp "$WORK/qspa-vendor-probe.XXXXXXXX.mk")
python3 - "$WORK" "$QSPA_PATCH" <<'PY'
import hashlib, json, re, sys
from pathlib import Path
work, patch = map(Path, sys.argv[1:])
report = json.loads((work / "inventory.json").read_text())
mk = work / "source-root/vendor/nubia/NX809J/NX809J-vendor.mk"
original = mk.read_bytes()
if hashlib.sha256(original).hexdigest() != report["generated_makefiles"]["NX809J-vendor.mk"]:
    sys.exit("Candidate vendor makefile differs from extraction receipt")
package = b"qspa_application_packages.xml"
lines = re.findall(rb"(?m)^PRODUCT_PACKAGES[ \t]*\+=[ \t]*qspa_application_packages\.xml[ \t]*$", original)
if len(lines) == 1:
    fixed = original
elif package not in original:
    fixed = original + b"\n# Install verified source-owned stock-equivalent QSPA config.\nPRODUCT_PACKAGES += qspa_application_packages.xml\n"
else:
    sys.exit("Unexpected QSPA package selection in generated vendor makefile")
patch.write_bytes(fixed)
print("Prepared QSPA package selection:", patch, flush=True)
PY

# Prepare fresh-mtime inputs so Ninja will not reuse an older source JSON
# intermediary from a previous probe. The production source stays untouched.
BT_PATCH=$(mktemp -d "$WORK/bt-json-probe.XXXXXXXX")
for kind in configurations scenarios; do
    file="aidl_default_audio_set_$kind.json"
    cp -- "$CANDIDATE/stock-runtime/etc/aidl/le_audio/$file" "$BT_PATCH/$file"
    cmp "$CANDIDATE/stock-runtime/etc/aidl/le_audio/$file" "$BT_PATCH/$file"
done

# Stock mapper binary is preferred and was already byte-identical in the
# previous probe. Only its VINTF ownership moves. Remove the source module's
# competing fragment in a private, pinned, one-line Android.bp overlay.
MAPPER_BP="$SRC/hardware/qcom-caf/sm8850/display/hal/gralloc/Android.bp"
MAPPER_PATCH=$(mktemp "$WORK/mapper-vintf-probe.XXXXXXXX.bp")
python3 - "$MAPPER_BP" "$MAPPER_PATCH" "$TOOLS_DIR" <<'PY_MAPPER'
from pathlib import Path
import sys
source, out = map(Path, sys.argv[1:3])
sys.path.insert(0, sys.argv[3])
from mapper_vintf import remove_source_fragment
out.write_text(remove_source_fragment(source.read_text()))
print("Prepared one-line mapper fragment ownership overlay:", out)
PY_MAPPER

command -v sudo >/dev/null
command -v unshare >/dev/null
echo "Building target $TARGET with isolated output: $OUT"
echo "The existing vendor directory and legacy GPU JNI provider are only overlaid within a private mount namespace."
sudo unshare --mount --propagation private -- bash -s -- "$SRC" "$CANDIDATE" "$MOUNTPOINT" "$OUT" "$(id -un)" "$HOME" "$PATH" "$LEGACY" "$EMPTY" "$TARGET" "$HEADER_BP" "$HEADER_PATCH" "$DEVICE_BP" "$DEVICE_PATCH" "$INIT_TARGET" "$INIT_PATCH" "$QSPA_MK" "$QSPA_PATCH" "$BT_PATCH" "$MAPPER_BP" "$MAPPER_PATCH" "$TOOLS_DIR" "$WORK" <<'ROOT'
set -euo pipefail
src=$1 candidate=$2 mountpoint=$3 out=$4 owner=$5 home=$6 user_path=$7 legacy=$8 empty=$9 target=${10} header_bp=${11} header_patch=${12} device_bp=${13} device_patch=${14} init_target=${15} init_patch=${16} qspa_mk=${17} qspa_patch=${18} bt_patch=${19} mapper_bp=${20} mapper_patch=${21} tools_dir=${22} work=${23}
mount --bind "$candidate" "$mountpoint"
mount -o remount,bind,ro "$mountpoint"
bt_input="$src/hardware/interfaces/bluetooth/audio/utils/le_audio_configuration_set"
bt_stock="$candidate/stock-runtime/etc/aidl/le_audio"
cleanup() {
    for kind in configurations scenarios; do
        if mountpoint -q "$bt_input/audio_set_$kind.json"; then
            umount "$bt_input/audio_set_$kind.json" || true
        fi
    done
    umount "$mapper_bp" || true
    umount "$qspa_mk" || true
    umount "$init_target" || true
    umount "$device_bp" || true
    umount "$header_bp" || true
    if [[ -n "$empty" ]]; then umount "$legacy" || true; fi
    umount "$mountpoint" || true
}
trap cleanup EXIT
mount --bind "$header_patch" "$header_bp"
mount -o remount,bind,ro "$header_bp"
echo "NX809J standard kernel header genrule overlay active inside probe only."
mount --bind "$device_patch" "$device_bp"
mount -o remount,bind,ro "$device_bp"
echo "NX809J stock HIDL metadata active inside probe only."
mount --bind "$init_patch" "$init_target"
mount -o remount,bind,ro "$init_target"
echo "NX809J init vendor RC compatibility overlay active inside probe only."
mount --bind "$qspa_patch" "$qspa_mk"
mount -o remount,bind,ro "$qspa_mk"
echo "NX809J stock-equivalent QSPA provider selected inside probe only."
for kind in configurations scenarios; do
    mount --bind "$bt_patch/aidl_default_audio_set_$kind.json" "$bt_input/audio_set_$kind.json"
    mount -o remount,bind,ro "$bt_input/audio_set_$kind.json"
    cmp "$bt_stock/aidl_default_audio_set_$kind.json" "$bt_input/audio_set_$kind.json"
done
echo "NX809J stock LE Audio JSON inputs active inside private probe only."
mount --bind "$mapper_patch" "$mapper_bp"
mount -o remount,bind,ro "$mapper_bp"
echo "NX809J stock mapper VINTF ownership overlay active inside probe only."
if [[ -n "$empty" ]]; then
    mount --bind "$empty" "$legacy"
    mount -o remount,bind,ro "$legacy"
    echo "Legacy device GPU JNI provider hidden inside probe only."
fi
echo "Candidate mount:"
findmnt -n --target "$mountpoint"
runuser -u "$owner" -- env HOME="$home" USER="$owner" LOGNAME="$owner" PATH="$user_path" OUT_DIR="$out" \
    bash -c '
set -eo pipefail
cd "$1"
source build/envsetup.sh
lunch lineage_NX809J cp2a userdebug
export LINEAGE_BUILD=NX809J
# Analyze and audit the actual fresh graph before building the image.
m nothing
python3 "$3/audit-copy-owners.py" --work "$4" \
    --installs "$OUT_DIR/soong/installs-lineage_NX809J.mk" \
    --out "$4/copy-owner-preflight.json" --require-retained-providers
if [[ "$2" == vendorimage ]]; then
    m "$2" flatc
fi
' _ "$src" "$target" "$tools_dir" "$work"
ROOT
if [[ "$TARGET" == vendorimage ]]; then
    cmp "$INIT_PATCH" "$SRC/$OUT/target/product/NX809J/$INIT_REL"
    echo "Installed init.vendor.rc matches verified production-compatible fix."
    python3 - "$WORK" "$SRC/$OUT/target/product/NX809J/vendor/etc/qspa_application_packages.xml" <<'PY'
import hashlib, json, sys
from pathlib import Path
work, installed = map(Path, sys.argv[1:])
expected = json.loads((work / "inventory.json").read_text())["source_config_replacements"]["vendor/etc/qspa_application_packages.xml"]["sha256"]
if not installed.is_file() or installed.is_symlink() or hashlib.sha256(installed.read_bytes()).hexdigest() != expected:
    sys.exit("Installed QSPA config is missing or differs from verified stock")
print("Installed QSPA config matches stock:", expected)
PY
    HEADER_OUT="$SRC/$OUT/soong/.intermediates/vendor/rr/build/soong/generated_kernel_includes/gen"
    for dest in asm/signal.h asm-generic/signal.h linux/eventpoll.h; do
        cmp "$HEADER_PATCH/nx809j-probe-headers/usr/include/$dest" "$HEADER_OUT/usr/include/$dest"
        echo "Actual generated header byte parity: identical $dest"
    done
fi
if [[ "$TARGET" == nothing ]]; then
    echo "Graph-only test complete. No vendor image, release OTA, flashing or production artifact pruning requested."
else
    PRODUCT="$SRC/$OUT/target/product/NX809J"
    [[ -s "$PRODUCT/vendor.img" && -d "$PRODUCT/vendor" ]] ||
        { echo "Build returned success but vendor image or staging directory is missing" >&2; exit 1; }
    python3 - "$WORK" "$PRODUCT" "$TOOLS_DIR" <<'PY'
from pathlib import Path
import hashlib, json, os, re, sys
import xml.etree.ElementTree as ET
sys.path.insert(0, sys.argv[3])
from mapper_vintf import native_mapper_signature
from bt_config_policy import verify_installed as verify_bt_installed

work, product = map(Path, sys.argv[1:3])
inventory = json.loads((work / "inventory.json").read_text())
candidate = work / "source-root/vendor/nubia/NX809J"
contract = json.loads((candidate / "native-display-v5.json").read_text())
dump = Path(inventory["raw_dump_path"]) / "vendor"
stage = product / "vendor"
image = product / "vendor.img"
out = work / "installed-audit"
out.mkdir(exist_ok=True)

def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def paths(root):
    found, links = set(), {}
    for base, dirs, files in os.walk(root, followlinks=False):
        for name in dirs + files:
            p = Path(base) / name
            rel = str(p.relative_to(root))
            if p.is_symlink():
                links[rel] = os.readlink(p)
                found.add(rel)
            elif p.is_file():
                found.add(rel)
    return found, links

def describe(rel):
    s, b = dump / rel, stage / rel
    def digest(p):
        return sha(p) if p.is_file() and not p.is_symlink() else None
    stock, built = digest(s), digest(b)
    return {"stock_sha256": stock, "installed_sha256": built,
            "stock_match": bool(stock and built and stock == built)}

stock, sl = paths(dump)
installed, il = paths(stage)
missing = sorted(stock - installed)
extra = sorted(installed - stock)
link_missing = sorted(set(sl) - set(il))
link_changed = sorted(p for p in sl.keys() & il.keys() if sl[p] != il[p])
(out / "missing-stock-paths.txt").write_text("".join(p + "\n" for p in missing))
(out / "extra-installed-paths.txt").write_text("".join(p + "\n" for p in extra))
(out / "missing-stock-symlinks.txt").write_text("".join(f"{p}\t{sl[p]}\n" for p in link_missing))
(out / "changed-stock-symlinks.txt").write_text("".join(f"{p}\t{sl[p]}\t{il[p]}\n" for p in link_changed))

v5 = {}
for rel, expected in contract["files"].items():
    p = stage / rel
    actual = sha(p) if p.is_file() and not p.is_symlink() else None
    v5[rel] = {"expected": expected["sha256"], "installed": actual, "matches": actual == expected["sha256"]}
review = [
    "lib64/libtensorflowlite_gpu_jni.so",
    "lib64/libmodem_device_ids_bindgen.dylib.so",
    "lib64/android.hardware.usb-V3-ndk.so",
    "etc/qspa_application_packages.xml",
    "bin/hw/vendor.qti.hardware.display.allocator-service",
    "bin/hw/vendor.qti.hardware.display.demura-service",
    "lib64/vendor.qti.hardware.display.snapalloc-impl.so",
    "lib64/hw/mapper.qti.so",
    "etc/vintf/manifest/mapper.qti.xml",
]
retention = inventory["runtime_retention"]
retention_failures = []
bt_result = verify_bt_installed(Path.cwd(), product, work, inventory["source_bt_config_providers"])
(out / "bluetooth-config-audit.json").write_text(json.dumps(bt_result, indent=2, sort_keys=True) + "\n")
retention_failures.extend("bluetooth:" + rel for rel in bt_result["failures"])
print("Bluetooth source config audit:", out / "bluetooth-config-audit.json")
mapper = "etc/vintf/manifest/mapper.qti.xml"
mapper_result = {"stock_sha256": retention["configs"][mapper],
                 "installed_sha256": describe(mapper)["installed_sha256"],
                 "provider": inventory["source_mapper_vintf_provider"],
                 "declaration_matches": False}

try:
    if (mapper_result["installed_sha256"] is not None
            and sha(dump / mapper) == mapper_result["stock_sha256"]
            and native_mapper_signature(dump / mapper) == native_mapper_signature(stage / mapper)):
        mapper_result["declaration_matches"] = True
except (ValueError, ET.ParseError, OSError) as exc:
    mapper_result["error"] = str(exc)
for rel, expected in retention["configs"].items():
    if rel == mapper:
        if not mapper_result["declaration_matches"]:
            retention_failures.append("vintf_fragment:" + rel)
        if not describe("lib64/hw/mapper.qti.so")["stock_match"]:
            retention_failures.append("mapper:stock-binary-parity")
    elif rel in inventory["source_bt_config_providers"] and inventory["source_bt_config_providers"][rel]["policy"] == "rr-generated-schema-validate-stock-json":
        # Only the two source schema binaries may differ from stock, and
        # verify_bt_installed must have validated the actual installed schema.
        if not bt_result["files"].get(rel, {}).get("validated"):
            retention_failures.append("schema:" + rel)
    elif describe(rel)["installed_sha256"] != expected:
        retention_failures.append("config:" + rel)
for rel, target in retention["symlinks"].items():
    if il.get(rel) != target:
        retention_failures.append("symlink:" + rel)
for rel in retention["extract_utils_libraries"]:
    if describe(rel)["installed_sha256"] != inventory["present"]["vendor/" + rel]["sha256"]:
        retention_failures.append("library:" + rel)
cne_source = describe("lib64/libvndfwk_detect_jni.qti.so")
if (cne_source["installed_sha256"] is None or cne_source["stock_sha256"] !=
        inventory["source_runtime_replacements"]["vendor/lib64/libvndfwk_detect_jni.qti.so"]["sha256"]):
    retention_failures.append("source-runtime:lib64/libvndfwk_detect_jni.qti.so")
summary = {
    "source_cne_jni_provider": cne_source,
    "runtime_retention_configs": len(retention["configs"]),
    "runtime_retention_symlinks": len(retention["symlinks"]),
    "runtime_retention_source_rfs_symlinks": len(inventory["source_rfs_symlink_providers"]),
    "runtime_retention_existing_cne_symlink": inventory["source_cne_symlink_provider"],
    "runtime_retention_libraries": len(retention["extract_utils_libraries"]),
    "runtime_retention_failures": retention_failures,
    "mapper_vintf_fragment": mapper_result,
    "bluetooth_config_audit": bt_result,
    "status": "vendor-image-built-staging-review-only-not-flash-ready",
    "image": str(image), "image_size": image.stat().st_size, "image_sha256": sha(image),
    "v5_installed_contract_matches": all(x["matches"] for x in v5.values()),
    "v5_installed": v5,
    "selected_runtime_files": {rel: describe(rel) for rel in review},
    "stock_paths": len(stock), "installed_paths": len(installed),
    "stock_paths_not_in_stage": len(missing), "extra_stage_paths": len(extra),
    "stock_symlinks": len(sl), "installed_symlinks": len(il),
    "stock_symlink_paths_not_present_as_symlinks": len(link_missing),
    "stock_symlink_targets_changed": len(link_changed),
}
(out / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
print(json.dumps(summary, indent=2, sort_keys=True))
print("Reports:", out)
print("Staging inventory is not a verification of the final filesystem, AVB, SELinux, or VINTF. Do not flash.")
if retention_failures:
    sys.exit("Retained stock runtime stage verification failed; review summary.json")
PY
    echo "Source vendor image built. No release OTA, flashing or production artifact pruning requested."
fi


