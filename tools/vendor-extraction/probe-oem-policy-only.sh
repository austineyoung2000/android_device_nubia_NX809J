#!/usr/bin/env bash
# Compile policy in a private mount namespace. Never build/flash a ROM.
set -euo pipefail
[[ $(id -u) != 0 ]] || { echo "Run as build user, not root"; exit 1; }
SRC=$(realpath "${1:-$HOME/android/ressurected}")
MODE=${2:-narrow}
case "$MODE" in narrow|fifteen) ;; *) echo "Mode must be narrow or fifteen"; exit 2;; esac
DEVICE="$SRC/device/nubia/NX809J"
BASE=e42a195355301c3333d831aec6da80b33be7a5bd
REVIEW=ed872e7650b9e8eb0286cba0ab20866aed200588
[[ -f "$SRC/build/envsetup.sh" && -d "$DEVICE/sepolicy" && ! -L "$DEVICE/sepolicy" ]]
for c in "$BASE" "$REVIEW"; do git -C "$DEVICE" cat-file -e "$c^{commit}"; done
STAMP=$(date +%Y%m%d-%H%M%S)-$$
REPORT="$HOME/Downloads/NX809J-policy-only-$MODE-$STAMP"
OUT="out/nx809j-oem-policy-$MODE-$STAMP"
[[ ! -e "$SRC/$OUT" && ! -e "$REPORT" ]]
mkdir -p "$REPORT"
WORK=$(mktemp -d "$REPORT/overlay.XXXXXXXX")
trap 'rm -rf -- "$WORK"' EXIT
git -C "$DEVICE" archive "$BASE" sepolicy | tar -xf - -C "$WORK"
git -C "$DEVICE" archive "$REVIEW" tools/vendor-extraction/policy-candidates | tar -xf - -C "$WORK"
C="$WORK/tools/vendor-extraction/policy-candidates"
S="$WORK/sepolicy"
# Do not modify the current tree or the previously compiled source receipt.
if [[ "$MODE" == narrow ]]; then
    for n in zte_qrtrlookup zsubdiagcallback; do
        [[ ! -e "$S/$n.te" ]]
        cp "$C/$n.te" "$S/"
    done
    grep -E '^/vendor/bin/(qrtr-lookup|zte_diag_callback) ' "$C/file_contexts.review" > "$WORK/labels"
    [[ $(wc -l < "$WORK/labels") == 2 ]]
else
    [[ ! -e "$S/nx809j_oem_review.te" ]]
    cp "$C/fifteen-domains.te.review" "$S/nx809j_oem_review.te"
    grep -v '^#' "$C/file_contexts.review" > "$WORK/labels"
    [[ $(wc -l < "$WORK/labels") == 10 ]]
fi
printf '\n# Private NX809J policy-only review overlay\n' >> "$S/file_contexts"
cat "$WORK/labels" >> "$S/file_contexts"
(
    echo "Baseline $BASE"
    echo "Review $REVIEW"
    echo "Mode $MODE"
    echo "Source $SRC"
    echo "Isolated OUT_DIR $OUT"
    git -C "$DEVICE" status --porcelain=v1
    (cd "$S"; find . -type f -print0 | sort -z | xargs -0 sha256sum)
) > "$REPORT/inputs.txt"
# Select a fresh OUT_DIR; the policy override itself
# is a private read-only bind. No changes to source checkout or other targets.
sudo unshare --mount --propagation private -- bash -s -- "$SRC" "$S" "$OUT" "$(id -un)" "$HOME" "$PATH" <<'ROOT' 2>&1 | tee "$REPORT/build.log"
set -euo pipefail
src=$1 policy=$2 out=$3 owner=$4 home=$5 user_path=$6
mount --bind "$policy" "$src/device/nubia/NX809J/sepolicy"
mount -o remount,bind,ro "$src/device/nubia/NX809J/sepolicy"
trap 'umount "$src/device/nubia/NX809J/sepolicy"' EXIT
runuser -u "$owner" -- env HOME="$home" PATH="$user_path" OUT_DIR="$out" bash -s -- "$src" <<'BUILD'
set -eo pipefail
cd "$1"
source build/envsetup.sh
lunch lineage_NX809J cp2a userdebug
[[ "$(get_build_var TARGET_DEVICE)" == NX809J ]]
[[ "$(get_build_var TARGET_BOARD_PLATFORM)" == canoe ]]
[[ "$(get_build_var TARGET_PRODUCT)" == lineage_NX809J ]]
[[ "$OUT_DIR" == out/nx809j-oem-policy-* ]]
# These targets were present in the prior NX809J native policy-only build.
m vendor_sepolicy.cil odm_sepolicy.cil precompiled_sepolicy \
  vendor_file_contexts vendor_property_contexts vendor_service_contexts vendor_hwservice_contexts
BUILD
ROOT
P="$SRC/$OUT/target/product/NX809J"
for f in vendor_sepolicy.cil vendor_file_contexts vendor_property_contexts vendor_service_contexts vendor_hwservice_contexts; do
    [[ -s "$P/vendor/etc/selinux/$f" ]]
done
[[ -s "$P/odm/etc/selinux/precompiled_sepolicy" ]]
# Explicitly reject a full image output. Compilation alone never authorizes
# promotion: compare the resulting policy and context ownership separately.
for f in vendor.img super.img boot.img system.img; do [[ ! -e "$P/$f" ]]; done
(cd "$P"; find vendor/etc/selinux odm/etc/selinux -type f -print0 | sort -z | xargs -0 sha256sum) > "$REPORT/output-sha256.txt"
I="$SRC/$OUT/soong/.intermediates/system/sepolicy"
[[ -d "$I" ]]
# Include actual generated platform and compatibility CIL metadata, not a
# full target filesystem or proprietary blobs. Keep the exact paths in a manifest.
(
    cd "$I"
    find . -type f -name '*.cil' -print0 | sort -z | xargs -0 sha256sum
) > "$REPORT/platform-intermediate-sha256.txt"
(
    cd "$I"
    find . -type f -name '*.cil' -print0 | sort -z |
        tar --null -T - -czf "$REPORT/platform-intermediate-cil.tar.gz"
)
tar -czf "$REPORT/compiled-policy.tar.gz" -C "$P" vendor/etc/selinux odm/etc/selinux
echo "Policy-only compile finished; review remains inactive. Report: $REPORT"
