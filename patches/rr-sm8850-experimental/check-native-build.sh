#!/usr/bin/env bash
# Read-only verification of the effective RR manifest and NX809J namespace.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
top="$(cd "$here/../../../../.." && pwd)"
cd "$top"
[[ -d .repo ]] || { echo "Run from a synced RR Android source checkout." >&2; exit 1; }
tmp="$(mktemp)"
trap 'rm -f "$tmp"' EXIT
repo manifest -o "$tmp"
python3 - "$tmp" <<'PY'
import sys
import xml.etree.ElementTree as ET

root = ET.parse(sys.argv[1]).getroot()
projects = {}
for p in root.iter("project"):
    projects.setdefault(p.get("path", p.get("name")), []).append(p)
expected = {}
for chip in ("sm8750", "sm8850"):
    for part in ("core", "hal", "intf"):
        name = (f"hardware_qcom-caf_{chip}_display_{part}"
                if (chip, part) != ("sm8850", "intf")
                else "LineageOS/android_vendor_qcom_opensource_display-intf")
        expected[f"hardware/qcom-caf/{chip}/display/{part}"] = (name, None)
expected.update({
    "hardware/qcom-caf/sm8850/display/core": ("austineyoung2000/hardware_qcom-caf_sm8850_display_core", "cd41ca0ccf7e562901193bcd2adaadfa43fb8e50"),
    "hardware/qcom-caf/sm8850/display/hal": ("austineyoung2000/hardware_qcom-caf_sm8850_display_hal", "5d4394810ea68c75cbe29b29f8f79b80f036e87a"),
    "device/nubia/NX809J": ("austineyoung2000/android_device_nubia_NX809J", "nx809j-rr17"),
    "vendor/nubia/NX809J": ("austineyoung2000/android_vendor_nubia_NX809J", "2e46a4632b31430f2763c354c982cdb55b56655e"),
    "hardware/qcom-caf/sm8850/display/intf": ("LineageOS/android_vendor_qcom_opensource_display-intf", "70a4f1221f36758cb22595470571fcee5b976561"),
    "device/nubia/NX809J-kernel": ("IronShing/android_kernel_nubia_NX809J", "lineage-23"),
    "packages/apps/Settings": ("austineyoung2000/packages_apps_Settings", "379d714d2be631cdbdb755b85d2f83481559dcf5"),
    "frameworks/base": ("austineyoung2000/frameworks_base", "d6de00483a5a18602f78e280f54e241f42527fda"),
})
errors = []
if any(p.get("name") == "austineyoung2000/package_app_rm11toolbox" or p.get("path") == "packages/apps/RM11Toolbox" for p in root.iter("project")):
    errors.append("Native Toolbox project is still active")
for path, (name, rev) in expected.items():
    matches = projects.get(path, [])
    if len(matches) != 1 or matches[0].get("name") != name:
        errors.append(f"{path}: expected one project {name}; got {[p.get('name') for p in matches]}")
    elif rev and (matches[0].get("revision") or "").removeprefix("refs/heads/") != rev:
        errors.append(f"{path}: expected revision {rev}; got {matches[0].get('revision')}")
if errors:
    raise SystemExit("\n".join(errors))
print("Effective manifest: native display paths, pinned V5 native SM8850 sources and NX809J vendor contract.")
PY
for path in hardware/qcom-caf/{sm8750,sm8850}/display/{core,hal,intf} device/nubia/NX809J device/nubia/NX809J-kernel vendor/nubia/NX809J packages/apps/Settings frameworks/base; do
    [[ "$(git -C "$path" rev-parse --show-toplevel)" == "$(cd "$path" && pwd -P)" ]] || {
        echo "Not a separate synced project: $path" >&2; exit 1;
    }
    printf '%s %s\n' "$path" "$(git -C "$path" rev-parse HEAD)"
    if [[ -n "$(git -C "$path" status --porcelain --untracked-files=no)" ]]; then
        echo "WARNING: tracked local modifications in $path"
    fi
done
# Verify the actual checked-out commits, not just the declared manifest.
[[ "$(git -C hardware/qcom-caf/sm8850/display/core rev-parse HEAD)" == "cd41ca0ccf7e562901193bcd2adaadfa43fb8e50" ]]
[[ "$(git -C hardware/qcom-caf/sm8850/display/hal rev-parse HEAD)" == "5d4394810ea68c75cbe29b29f8f79b80f036e87a" ]]
[[ "$(git -C hardware/qcom-caf/sm8850/display/core rev-parse HEAD:sdm/libs/dal/hw_device_drm.cpp)" == "4129634547e73729e041892698f45c6ecc874286" ]]
[[ "$(git -C hardware/qcom-caf/sm8850/display/hal rev-parse HEAD:Android.bp)" == "47ef8e924f46e72c4b1e5e921b5d1049fa251b62" ]]
[[ "$(git -C hardware/qcom-caf/sm8850/display/hal rev-parse HEAD:composer/AidlComposerClient.cpp)" == "82f34afb380d2e4b66f44c076a20791f009b9bdc" ]]
[[ "$(git -C hardware/qcom-caf/sm8850/display/intf rev-parse HEAD)" == "70a4f1221f36758cb22595470571fcee5b976561" ]]
[[ "$(git -C vendor/nubia/NX809J rev-parse HEAD)" == "2e46a4632b31430f2763c354c982cdb55b56655e" ]]
[[ "$(git -C packages/apps/Settings rev-parse HEAD)" == "379d714d2be631cdbdb755b85d2f83481559dcf5" ]]
[[ "$(git -C frameworks/base rev-parse HEAD)" == "d6de00483a5a18602f78e280f54e241f42527fda" ]]
[[ "$(git -C device/nubia/NX809J-kernel rev-parse HEAD)" == "95442962661f862822e0053b7c7d277db9b5431f" ]]
for p in hardware/qcom-caf/sm8850/display/{core,hal,intf} packages/apps/Settings vendor/nubia/NX809J device/nubia/NX809J device/nubia/NX809J-kernel frameworks/base; do
    [[ -z "$(git -C "$p" status --porcelain --untracked-files=no)" ]] || {
        echo "STOP: unexpected tracked changes in $p" >&2; exit 1;
    }
done
grep -Fq '$(call soong_config_set,qtidisplay,nx809j_native,true)' device/nubia/NX809J/vendor_hals.mk
grep -Fq 'name: "nx809j_qti_display_uapi"' device/nubia/NX809J-kernel/Android.bp
grep -Eq '^ *hardware/qcom-caf/sm8850[[:space:]]' device/nubia/NX809J/device.mk
grep -Eq '"hardware/qcom-caf/sm8850"' vendor/nubia/NX809J/Android.bp
grep -Eq '^TARGET_USES_PREBUILT_VENDOR_SEPOLICY[[:space:]]*:=[[:space:]]*true' device/nubia/NX809J/BoardConfig.mk
grep -Eq '^UM_6_12_FAMILY[[:space:]]*:?=[[:space:]].*\bcanoe\b' hardware/qcom-caf/common/qcom_defs.mk
test -f vendor/nubia/NX809J/native-display-v5.json
test -f vendor/nubia/NX809J/firmware/11.5.6/vendor-delta.json
test -f vendor/nubia/NX809J/firmware/11.5.9/vendor-delta.json
grep -Fq 'com.resurrectedremix.feature.nx809j_refresh_rate' device/nubia/NX809J/permissions/com.resurrectedremix.feature.nx809j_refresh_rate.xml
grep -Fq 'com.resurrectedremix.feature.nx809j_refresh_rate.xml:$(TARGET_COPY_OUT_PRODUCT)/etc/permissions/' device/nubia/NX809J/lineage_NX809J.mk
grep -Fq 'name="config_show_peak_refresh_rate_switch">false' device/nubia/NX809J/overlay/packages/apps/Settings/res/values/config.xml
grep -Fq 'inherit-product, vendor/nubia/NX809J/native-display-v5.mk' device/nubia/NX809J/vendor_hals.mk
[[ ! -e packages/apps/RM11Toolbox && ! -L packages/apps/RM11Toolbox ]] || { echo "STOP: native Toolbox checkout still in source tree"; exit 1; }
grep -Eq '(^|[[:space:]])RedMagicControl([[:space:]]|$)' device/nubia/NX809J/device.mk
if grep -Eq 'RM11ToolboxNative|RM11PumpRootCompanion' device/nubia/NX809J/device.mk; then echo 'STOP: native Toolbox still selected'; exit 1; fi
[[ ! -e packages/apps/Settings/src/com/android/settings/homepage/Nx809jToolboxEntry.java ]] || { echo 'STOP: native Toolbox Settings entry still present'; exit 1; }
echo "Native SM8850 V5 source preflight passed. OTA builder must verify all eight source binaries, donor metadata and final payload."
