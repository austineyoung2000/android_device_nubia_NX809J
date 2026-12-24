# Resurrected Remix 17 — RedMagic 11 Pro (NX809J)

Device tree for **Resurrected Remix (RR) 17 / Android 17** on the REDMAGIC 11 Pro, maintained by **Austin Young (EliteDarkKaiser)**.

This branch, `nx809j-rr17`, integrates the **native SM8850 V5 display stack** into RR. It replaces the previous SM8850-at-SM8750 display arrangement with RR-based native SM8850 repositories while preserving compatibility with the stock-derived Android 16 vendor. The default runtime vendor is REDMAGIC OS 11.5.6 MR1 GB (July 9, 2026), with the same eight source-built V5 binaries.

## Experimental recovery input fix

This test branch, `nx809j-rr17-recovery-input-exp`, is based on the primary
11.5.6 native V5 tree. It changes only recovery-specific initialization, not
the donor images, kernel, Android display stack, Settings or vendor overlay.

Physical key events and Synaptics touchscreen events were verified on real
hardware after loading the missing existing ramdisk modules manually.
The first image booted, but its second-stage `insmod` commands were denied
by enforcing SELinux. Revision 2 packages
`recovery/modules.load.recovery` at `/lib/modules/modules.load.recovery`
in the standalone recovery ramdisk. It preserves all 149 lines of the
observed donor list, including the repeated smcinvoke entry, and adds only
reboot-mode, Qualcomm PON, PMIC pwrkey and Qualcomm SPI before zte_tpd.
Android's first-stage recovery loader selects this list; the donor
vendor_boot supplies the existing module binaries and dependency metadata.
The recovery init script only waits for input registration. SELinux, vendor
boot and the usual Android module load list remain untouched. The GPIO
Nubia switch driver was not necessary for navigation; no touchscreen
firmware file is added.

**Revision 2 validation:** physical Volume Up/Down and Power navigation
worked after a cold recovery boot with SELinux enforcing. Synaptics also
registered successfully and produced live touch events, but the recovery
UI used the reported 12159 x 26879 range even though the touch capture
reported physical pixel coordinates (maximum observed X=1178, Y=2680).

**Revision 3:** the recovery UI patch corrects the range to 1215 x 2687
only when the device is NX809J, the input name is synaptics_tcm_touch, and
the advertised ranges match the faulty values. The known-working V2
module list and init wait remain unchanged. Apply the patch with
`bash device/nubia/NX809J/patches/a17/apply-recovery-touch.sh`
(the normal A17 patch setup also invokes it), then build only
`m recoveryimage`. Inspect the resulting image with the normal
`nx809j-ota --recovery-only` helper. Keep a tested recovery image for rollback.
V3 has not yet been compiled or tested on hardware; do not merge into
`nx809j-rr17` until its cold-boot button, touch, ADB and fastbootd tests pass.

## Device and build information

| | |
|---|---|
| Device | REDMAGIC 11 Pro (ZTE Nubia NX809J) |
| Board platform | `canoe` |
| SoC | Qualcomm Snapdragon 8 Elite Gen 5 (SM8850) |
| Display | 1216 × 2688; 60/90/120/144 Hz physical modes reported by the working RR baseline |
| ROM | Resurrected Remix 17 (Android 17) |
| Vendor baseline | REDMAGIC OS 11.5.6 MR1 GB (Android 16, July 9, 2026) |
| RR manifest branch | `rr-17.0` |
| Device product / release / variant | `lineage_NX809J` / `cp2a` / `userdebug` |
| Device tree branch | `nx809j-rr17` |
| Maintainer | EliteDarkKaiser |

## Native SM8850 display V5

The previous display arrangement placed older SM8850 trees under SM8750 paths. This branch uses RR's native SM8850 layout instead, retaining RR's genuine SM8750 projects for other devices.

| Component | Source | Pinned revision |
|---|---|---|
| Device tree | [Austin's NX809J tree](https://github.com/austineyoung2000/android_device_nubia_NX809J/tree/nx809j-rr17) | `nx809j-rr17` |
| Vendor tree | [Austin's NX809J vendor](https://github.com/austineyoung2000/android_vendor_nubia_NX809J/tree/nx809j-rr17) | `2bfeeb3fa255730175ec9f1276148b6cda187cc1` |
| Prebuilt kernel and UAPI | [IronShing NX809J kernel](https://github.com/IronShing/android_kernel_nubia_NX809J/tree/lineage-23) | `lineage-23` |
| Display core | [RR-based SM8850 core](https://github.com/austineyoung2000/hardware_qcom-caf_sm8850_display_core/tree/rr-17.0-nx809j-zte-exp) | `cd41ca0ccf7e562901193bcd2adaadfa43fb8e50` |
| Display HAL | [RR-based SM8850 HAL](https://github.com/austineyoung2000/hardware_qcom-caf_sm8850_display_hal/tree/rr-17.0-nx809j-zte-exp) | `5d4394810ea68c75cbe29b29f8f79b80f036e87a` |
| Settings (NX809J refresh picker) | [RR-based Settings](https://github.com/austineyoung2000/packages_apps_Settings/tree/rr-17.0-nx809j-display) | `3dae00b95be3a2ef7d2ffac9e60ccc6fe926db8f` |
| Display interface | [LineageOS display-intf](https://github.com/LineageOS/android_vendor_qcom_opensource_display-intf) | `70a4f1221f36758cb22595470571fcee5b976561` |

The display repositories are checked out at `hardware/qcom-caf/sm8850/display/{core,hal,intf}`. The NX809J-only Soong gate selects the compatibility path.

Eight source-built files are integrated into the hybrid vendor during UPDATE packaging:

- `libsdmcore.so`, `libsdmclient.so`, `libsdmdal.so`, `libsdmutils.so`
- `libdrmutils.so`, `libsdedrm.so`, `libgpu_tonemapper.so`
- `vendor.qti.hardware.display.composer-service`

The remaining donor vendor files—including the allocator, mapper, SnapAlloc, ZTE interfaces, demura components and proprietary SDM extension—are retained. ODM, DLKM and the donor boot chain are preserved by the hybrid packaging process. This is **not** a full source-built vendor or kernel conversion.

**Validation (December 24, 2026):** The 11.5.6 V5 signed test UPDATE passed full payload verification and booted on physical NX809J with SELinux enforcing. The maintainer confirmed 60/90/120/144 Hz, Auto configuration, camera and camera audio quality, incoming SMS, and idle thermal readings. Dynamic refresh switching, active calls/data, gaming, and extended soak remain unverified; the initial rollout is not a blanket stability guarantee. See the [V5 integration notes](patches/rr-sm8850-experimental/README.md) and [validation checklist](SOAK_CHECKLIST.md).

## 11.5.6 vendor inputs and rollback

The new source manifest pins the vendor recipe, not a distributed vendor image. The build-time proprietary definitions remain V5-compatible; the actual vendor changes at hybrid UPDATE packaging. The local input is either a verified delta derived from the exact old and new stock vendor images, or the exact audited 11.5.6 stock image. The builder will not silently fall back to the older vendor.

```bash
# Generate once, from your own trusted extracted images:
bash vendor/nubia/NX809J/firmware/11.5.6/make-delta.sh OLD_VENDOR.img NEW_VENDOR.img
# Or use the exact verified new stock image directly:
NX809J_VENDOR_1156_IMAGE=/absolute/path/to/vendor_a.img nx809j
````

The delta lives at `~/.cache/nx809j/vendor-11.5.6/vendor.xdelta` (109 MiB in the audited build). It is not stored in Git. See the [vendor guide](https://github.com/austineyoung2000/android_vendor_nubia_NX809J/tree/nx809j-rr17/firmware/11.5.6) for extraction, hashes, and manual review tooling. The earlier `nx809j-rr17-display-exp` 11.0.18 V5 branch and `nx809j-rr17-vendor-11.5.6-exp` test branch remain available. Archive a known-working rollback ZIP outside automatic retention before updating.

## Refresh rate settings

After building the integrated RR Settings and device feature declaration, Settings → Display → Refresh rate offers Auto (up to the highest available rate) and the panel's actual 60, 90, 120 and 144 Hz physical modes. Auto clears the minimum render-rate constraint; fixed selections request equal minimum and peak rates using the actual advertised floats. Android's safety and power policy still applies. This does not change V5's validated HAL or vendor overlay. The selector is gated to NX809J; fixed physical modes and Auto configuration were verified on the 11.5.6 test build.

## Build from source

### Initialize a new RR checkout

Use the official RR base; do not initialize Evolution X or import old framework forks from the inherited device tree.

```bash
mkdir -p ~/android/ressurected
cd ~/android/ressurected

repo init -u https://github.com/ResurrectedRemixOS/manifest -b rr-17.0 --git-lfs --depth=1
mkdir -p .repo/local_manifests
curl -fL \
  https://raw.githubusercontent.com/austineyoung2000/android_device_nubia_NX809J/nx809j-rr17/manifest/nx809j-rr17.xml \
  -o .repo/local_manifests/zz-nx809j-rr17.xml
repo sync -c -j8 --fail-fast
```

[`manifest/nx809j-rr17.xml`](manifest/nx809j-rr17.xml) is the RR local manifest. [`manifest/nx809j.xml`](manifest/nx809j.xml) is an identical compatibility alias. **Install only one**. These manifests manage the device, kernel, vendor, native display projects and the RR-based NX809J Settings branch. The Settings branch starts from the maintainer's RR test branch and adds a device-only feature-gated refresh-rate selector. RR frameworks and other separately maintained RR test-branch changes remain independent.

### Update an existing RR display checkout

Preserve unrelated local manifest entries and local commits. The manifest migration helper backs up the existing file.

```bash
cd ~/android/ressurected
# Point the existing device project at the promoted RR branch first.
cp -a .repo/local_manifests "$HOME/nx809j-manifest-backup-$(date +%Y%m%d-%H%M%S)"
python3 - <<'PY'
import xml.etree.ElementTree as ET
from pathlib import Path
p = Path(".repo/local_manifests/zz-nx809j-rr17.xml")
t = ET.parse(p, parser=ET.XMLParser(target=ET.TreeBuilder(insert_comments=True)))
matches = [x for x in t.getroot().findall("project")
           if x.get("path") == "device/nubia/NX809J"
           and x.get("name") == "austineyoung2000/android_device_nubia_NX809J"]
if len(matches) != 1:
    raise SystemExit("STOP: expected exactly one Austin NX809J device project")
matches[0].set("revision", "nx809j-rr17")
matches[0].attrib.pop("upstream", None)
ET.indent(t, space="  ")
t.write(p, encoding="utf-8", xml_declaration=True)
PY
repo sync -c -j1 device/nubia/NX809J

python3 device/nubia/NX809J/patches/rr-sm8850-experimental/install-v5-manifest.py \
  .repo/local_manifests/zz-nx809j-rr17.xml

repo sync -c -j4 --fail-fast \
  device/nubia/NX809J device/nubia/NX809J-kernel vendor/nubia/NX809J \
  hardware/qcom-caf/sm8750/display/{core,hal,intf} \
  hardware/qcom-caf/sm8850/display/{core,hal,intf} \
  packages/apps/Settings
```

If the local manifest has a different filename, pass that file to the helper instead. Older SM8750 alias overrides require explicit review; do not force-sync over uncommitted work. Do not load multiple NX809J overlays.

### Compile and verify

Install the pinned APK prerequisites listed in [microg/prebuilt/README.md](microg/prebuilt/README.md) if they are absent. The current RR product uses full GMS; the tree still checks those prebuilts at product configuration.

```bash
bash device/nubia/NX809J/patches/rr-sm8850-experimental/check-native-build.sh
bash device/nubia/NX809J/patches/a17/apply-a17-patches.sh
source build/envsetup.sh
lunch lineage_NX809J cp2a userdebug
export LINEAGE_BUILD=NX809J
m nothing
m target-files-package
```

The A17 patcher restores the remaining shared-repository fixes; review its output and stop on failures. It does not reapply the historical SM8750 alias/platform-family patches. See [patches/README.md](patches/README.md). Building target files is a source/build check, **not** a validated flashable update by itself.

### Maintainer release packaging

The normal RR `nx809j` and `nx809j-ota` host helpers are maintained in the maintainer's separate [private build scripts repository](https://github.com/austineyoung2000/scripts-for-backup/tree/main/Austin/RedMagic). The integrated builder requires the original donor kit, RR signing keys, pinned prerequisites and supported host tools. These are not distributed by this device tree.

With the matching helpers and donor installed, run:

```bash
cd ~/android/ressurected
nx809j
```

The V5 pipeline verifies the actual native Soong binaries and the installed target-files entries against the vendor contract, reconstructs the exact audited 11.5.6 vendor while preserving metadata, runs VINTF checks, and signs/verifies a full A/B UPDATE. Output:

```text
ResurrectedRemix-17-NX809J-*-VENDOR-11.5.6-NATIVE-SM8850-V5-UPDATE.zip
```

A SHA-256 sidecar, partition report and display reconstruction receipt accompany the ZIP. The pipeline stops if the display binary hashes or donor baseline change. It verifies each target partition and retains the current and two previous completed generations only after successful signed publication. Use `nx809j-ota --native-v5 --update --vintf-only` for preflight without signing; a normal build signs automatically. Re-audit and test new outputs before changing the contract. The intermediate EDL kit is a donor/recovery staging kit, not a V5 EDL release. The V5 path supports UPDATE only; CLEAN, stock-to-RR migration and a raw source-built vendor image are not validated V5 paths.

## Installation and development

- [RR V5 installation scope](release-docs/INSTALL.md)
- [Display integration and reproducibility](patches/rr-sm8850-experimental/README.md)
- [A17 patches and historical patch sets](patches/README.md)
- [Testing checklist](SOAK_CHECKLIST.md)
- [Development roadmap](ROADMAP.md)

The stock **REDMAGIC OS 11.0.18 GB** baseline and the appropriate unlocked/Orange State setup are required before the supported RR initial installation path. Use the current RR installation guide and a verified backup for your exact release; do not use the old LineageOS or Evolution X installation commands from earlier port history. Donor vbmeta bytes are retained; do not relock the bootloader on this modified hybrid.

## Credits

- **Austin Young (EliteDarkKaiser)** — Resurrected Remix NX809J maintenance, native RR SM8850 V5 integration, build and update tooling, and RedMagic Trigger Bridge development.
- **IronShing** — original NX809J device bring-up, Android 17 porting, device-specific fixes and prebuilt kernel integration.
- **EvoX12 Spike**, **petalFTW**, the **LineageOS** and Qualcomm display contributors — original display/UAPI compatibility work and upstream code. Original Git authorship, licenses and patch history are retained.
- **ResurrectedRemixOS** contributors — RR Android 17 platform.
- **ZTE/Nubia/REDMAGIC** — original firmware and vendor components; **Coding-BR/WildKernels** — prebuilt kernel work.

The shoulder-trigger merged-touch engine includes work from [RedMagic Trigger Bridge](https://github.com/austineyoung2000/Redmagic-Trigger-Bridge) (GPL-3.0). Historical A16/LOS and Evolution X material remains in Git history and in explicitly marked legacy patch documentation; do not use those manifests or instructions for this branch.
