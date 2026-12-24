#!/usr/bin/env bash
# Experimental graph-only build. Private bind mount; no normal OTA packaging.
set -euo pipefail
[[ $# == 1 ]] || { echo "Usage: $0 /path/to/completed-extraction" >&2; exit 2; }
[[ $EUID != 0 ]] || { echo "Run as your normal build user, not root" >&2; exit 2; }

SRC=$(pwd -P)
WORK=$(realpath -- "$1")
CANDIDATE="$WORK/source-root/vendor/nubia/NX809J"
MOUNTPOINT="$SRC/vendor/nubia/NX809J"
OUT="out/nx809j-source-vendor-probe"
DBASE="dff363861f078874ce2ced50b74090463f843791"

[[ -f "$SRC/build/envsetup.sh" && -d "$MOUNTPOINT" && -d "$CANDIDATE" ]] ||
    { echo "Run from RR root with a completed extraction" >&2; exit 1; }
[[ "$WORK" != "$SRC" && "$WORK" != "$SRC/"* ]] ||
    { echo "Extraction must remain outside the RR checkout" >&2; exit 1; }

python3 - "$WORK" <<'PY'
import hashlib, json, re, sys
from pathlib import Path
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
print("QSPA config comparison:", "identical" if stock_hash == source_hash else "different; review stock parity before flashing")
gpu = "vendor/lib64/libtensorflowlite_gpu_jni.so"
assert gpu in report["generated_blob_sha256"]
with (root / "proprietary" / gpu).open("rb") as f:
    assert hashlib.file_digest(f, "sha256").hexdigest() == report["generated_blob_sha256"][gpu]
assert re.search(r'(?m)^    name: "libtensorflowlite_gpu_jni",', (root / "Android.bp").read_text())
print("Verified the generated vendor owns the extracted Nubia GPU JNI library.")
for f, expected in report["generated_makefiles"].items():
    assert hashlib.sha256((root / f).read_bytes()).hexdigest() == expected, f
print("Verified generated makefiles and recorded build selections.")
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

command -v sudo >/dev/null
command -v unshare >/dev/null
echo "Probing graph with isolated output: $OUT"
echo "The existing vendor directory and legacy GPU JNI provider are only overlaid within a private mount namespace."
sudo unshare --mount --propagation private -- bash -s -- "$SRC" "$CANDIDATE" "$MOUNTPOINT" "$OUT" "$(id -un)" "$HOME" "$PATH" "$LEGACY" "$EMPTY" <<'ROOT'
set -euo pipefail
src=$1 candidate=$2 mountpoint=$3 out=$4 owner=$5 home=$6 user_path=$7 legacy=$8 empty=$9
mount --bind "$candidate" "$mountpoint"
mount -o remount,bind,ro "$mountpoint"
cleanup() {
    if [[ -n "$empty" ]]; then umount "$legacy" || true; fi
    umount "$mountpoint" || true
}
trap cleanup EXIT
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
m nothing
' _ "$src"
ROOT
echo "Graph-only test complete. No vendor image, signing, flashing or production artifact pruning requested."
