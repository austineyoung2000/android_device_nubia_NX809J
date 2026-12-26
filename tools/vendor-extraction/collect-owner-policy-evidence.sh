#!/usr/bin/env bash
# NX809J only: inspect existing source and generated artifacts; never builds.
set -uo pipefail
[[ $# == 1 && -d "$1/device/nubia/NX809J" ]] || {
    echo "Usage: bash collect-owner-policy-evidence.sh /path/to/RR" >&2
    exit 2
}
cd "$1" || exit 2
probe=out/nx809j-source-vendor-probe
working=out/target/product/NX809J
product="$probe/target/product/NX809J"
[[ -d "$product" ]] || { echo "Missing existing probe product output"; exit 2; }
pattern='bluetooth_audio[.]xml|boot-service[.]qti[.]xml|power[.]xml|soundtrigger[.]qti[.]xml|tetheroffload[.]service[.]xml|thermal-service[.]qti[.]xml|Manifest_IAGM[.]xml|Manifest_IPAL[.]xml|manifest_audiocorehal_default[.]xml|wifi[.]supplicant[.]xml|audiohalservice[.]qti|ISupplicantVendor|IAGM/default|IPAL/default|IBluetoothAudioProviderFactory/default|ISoundTriggerHw/default|IOffload/default|IBootControl/default|IThermal/default'
echo "===== CHECKOUT ====="
git -C device/nubia/NX809J rev-parse HEAD
echo "===== EXISTING GRAPH (NO REGENERATION) ====="
for graph in "$probe/soong/installs-lineage_NX809J.mk" "$probe/soong/Android-lineage_NX809J.mk" "$probe"/build-lineage_NX809J*.ninja; do
    [[ -f "$graph" ]] || continue
    echo "--- $graph"
    grep -nE "$pattern" "$graph" | cut -c 1-1800 | head -180 || true
done
echo "===== OWNERS IN CHECKED OUT SOURCE ====="
roots=()
for dir in device/nubia/NX809J vendor/nubia/NX809J hardware/interfaces hardware/qcom-caf vendor/qcom/opensource device/qcom; do
    [[ -d "$dir" ]] && roots+=("$dir")
done
if command -v rg >/dev/null; then
    rg -n --no-heading --max-columns 500 --glob '*.bp' --glob '*.mk' --glob '*.xml' --glob '*.rc' "$pattern" "${roots[@]}" 2>&1 || true
else
    find "${roots[@]}" -type f \( -name '*.bp' -o -name '*.mk' -o -name '*.xml' -o -name '*.rc' \) -print0 |
        xargs -0 -r grep -nHE "$pattern" 2>&1 || true
fi
echo "===== STAGED MANIFEST DECLARATIONS (WORKING AND FAILED) ====="
for base in "$working" "$product"; do
    for partition in vendor odm system system_ext product; do
        d="$base/$partition/etc/vintf"
        [[ -d "$d" ]] || continue
        echo "--- $d"
        grep -R -nE --include='*.xml' "$pattern|android[.]hardware[.]audio[.]core|android[.]hardware[.]power|android[.]hardware[.]bluetooth[.]audio|vendor[.]qti[.]hardware[.]agm|vendor[.]qti[.]hardware[.]pal" "$d" || true
    done
done
echo "===== STAGED SELINUX POLICY INVENTORY ====="
for base in "$working" "$product"; do
    for partition in system system_ext product vendor odm; do
        d="$base/$partition/etc/selinux"
        [[ -d "$d" ]] || { echo "ABSENT: $d"; continue; }
        echo "--- $d"
        find "$d" -maxdepth 2 -type f \( -name '*.cil' -o -name '*version*.txt' -o -name '*vers.txt' -o -name '*contexts' -o -name '*sha256' \) -print0 |
            sort -z | xargs -0 -r sha256sum
        for f in "$d/plat_sepolicy_vers.txt" "$d/genfs_labels_version.txt"; do
            [[ ! -f "$f" ]] || { echo "$f"; cat "$f"; }
        done
        for f in "$d"/*file_contexts; do
            [[ -f "$f" ]] || continue
            grep -nE 'NookModemDaemon|camerahalvs|apdpswitch|battery_record|qspa|secure_element|audioadsprpcd|ipacm|boot-service|thermal-service|/cnd|imsdaemon|ims_rtp_daemon|pd-mapper|pm-service|zte[.]acoustic|zte[.]ldd' "$f" || true
        done
    done
done
echo "===== POLICY BUILD AND RUNTIME SELECTION ====="
for f in build/make/core/config.mk build/make/core/board_config.mk system/core/init/selinux.cpp; do
    [[ -f "$f" ]] || continue
    echo "--- $f"
    grep -nE -C 3 'BOARD_SEPOLICY_VERS|PLATFORM_SEPOLICY_VERSION|BOARD_GENFS_LABELS_VERSION|BOARD_API_LEVEL_PROP_OVERRIDE|GetVendorMappingVersion|GetGenfsLabelsVersion|mapping/|secilc|precompiled_sepolicy' "$f" || true
done
echo "===== END (NO BUILD OR FLASH) ====="
