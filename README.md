# Resurrected Remix 17 — RedMagic 11 Pro (NX809J)

Device tree for **Resurrected Remix (RR) 17 / Android 17** on the REDMAGIC 11 Pro, maintained by **Austin Young (EliteDarkKaiser)**.

This branch, `nx809j-rr17`, integrates the **native SM8850 V5 display stack** into RR. It replaces the previous SM8850-at-SM8750 display arrangement with RR-based native SM8850 repositories while preserving compatibility with the stock-derived Android 16 vendor. The promoted charging baseline uses REDMAGIC OS 11.5.9 GB vendor with the same eight source-built V5 binaries. It retains V2 battery telemetry, the original RedMagicControl and the V3 ODM ownership correction. The earlier 11.5.6 signed build remains a separate reference/rollback artifact.

## Recovery input — V3 (hardware validated)

The NX809J recovery now supports full Volume Up/Down navigation, Power
selection and touchscreen menu selection. The maintainer built, flashed and
confirmed V3 on physical RedMagic 11 Pro hardware on December 24, 2026.
V2's automatic input drivers were tested with SELinux enforcing; V3 retains
that configuration and changes only the recovery UI calibration. No change
to ADB defaults, donor boot chain, Android kernel, vendor or V5 display
stack was required. A fresh full-OTA and fastbootd regression test was not
separately reported for V3.

The standalone recovery ramdisk includes `/lib/modules/modules.load.recovery`
from [recovery/modules.load.recovery](recovery/modules.load.recovery).
All 149 entries of the audited donor list are preserved, with four new
entries (reboot-mode, Qualcomm PON, PMIC pwrkey and Qualcomm SPI) before
zte_tpd. Android's first-stage recovery loader loads the existing donor
modules before SELinux restricts second-stage init. The init script allows a
bounded wait for input registration. The failed second-stage insmod approach
is not used. No touchscreen firmware file or kernel module binary is changed.

The Synaptics controller advertises a 12159 x 26879 range while the hardware
reports physical pixel coordinates. The recovery UI correction uses
1215 x 2687 only on NX809J, only for synaptics_tcm_touch, and only when the
advertised axes match that exact faulty range. Other devices and normal
Android touch processing are unaffected. The [calibration patch](patches/a17/bootable_recovery/nx809j-touch-calibration.patch)
is installed by the standard A17 patch setup. To apply only that patch:

```bash
bash device/nubia/NX809J/patches/a17/apply-recovery-touch.sh
```

For development, `m recoveryimage` builds the standalone image and
`nx809j-ota --recovery-only` verifies the packed recovery. Retain an original
known-working recovery backup. The tested source history is retained on
`nx809j-rr17-recovery-input-exp`.

## Device and build information

| | |
|---|---|
| Device | REDMAGIC 11 Pro (ZTE Nubia NX809J) |
| Board platform | `canoe` |
| SoC | Qualcomm Snapdragon 8 Elite Gen 5 (SM8850) |
| Display | 1216 × 2688; 60/90/120/144 Hz physical modes reported by the working RR baseline |
| ROM | Resurrected Remix 17 (Android 17) |
| Vendor baseline | REDMAGIC OS 11.5.9 GB (Android 16) |
| RR manifest branch | `rr-17.0` |
| Device product / release / variant | `lineage_NX809J` / `cp2a` / `userdebug` |
| Device tree branch | `nx809j-rr17` |
| Maintainer | EliteDarkKaiser |

## Native SM8850 display V5

The previous display arrangement placed older SM8850 trees under SM8750 paths. This branch uses RR's native SM8850 layout instead, retaining RR's genuine SM8750 projects for other devices.

| Component | Source | Pinned revision |
|---|---|---|
| Device tree | [Austin's NX809J tree](https://github.com/austineyoung2000/android_device_nubia_NX809J/tree/nx809j-rr17) | `nx809j-rr17` |
| Vendor tree | [Austin's NX809J vendor](https://github.com/austineyoung2000/android_vendor_nubia_NX809J/tree/nx809j-rr17) | `2e46a4632b31430f2763c354c982cdb55b56655e` |
| Prebuilt kernel and UAPI | [IronShing NX809J kernel](https://github.com/IronShing/android_kernel_nubia_NX809J/tree/lineage-23) | `lineage-23` |
| Display core | [RR-based SM8850 core](https://github.com/austineyoung2000/hardware_qcom-caf_sm8850_display_core/tree/rr-17.0-nx809j-zte-exp) | `cd41ca0ccf7e562901193bcd2adaadfa43fb8e50` |
| Display HAL | [RR-based SM8850 HAL](https://github.com/austineyoung2000/hardware_qcom-caf_sm8850_display_hal/tree/rr-17.0-nx809j-zte-exp) | `5d4394810ea68c75cbe29b29f8f79b80f036e87a` |
| Settings (NX809J refresh picker) | [RR-based Settings](https://github.com/austineyoung2000/packages_apps_Settings/tree/nx809j-rr17) | `379d714d2be631cdbdb755b85d2f83481559dcf5` |
| Frameworks (NX809J telemetry V2 + stability ports) | [RR-based Frameworks](https://github.com/austineyoung2000/frameworks_base/tree/nx809j-rr17) | `d6de00483a5a18602f78e280f54e241f42527fda` |
| Display interface | [LineageOS display-intf](https://github.com/LineageOS/android_vendor_qcom_opensource_display-intf) | `70a4f1221f36758cb22595470571fcee5b976561` |

The display repositories are checked out at `hardware/qcom-caf/sm8850/display/{core,hal,intf}`. The NX809J-only Soong gate selects the compatibility path.

Eight source-built files are integrated into the hybrid vendor during UPDATE packaging:

- `libsdmcore.so`, `libsdmclient.so`, `libsdmdal.so`, `libsdmutils.so`
- `libdrmutils.so`, `libsdedrm.so`, `libgpu_tonemapper.so`
- `vendor.qti.hardware.display.composer-service`

The remaining donor vendor files—including the allocator, mapper, SnapAlloc, ZTE interfaces, demura components and proprietary SDM extension—are retained. The V3 signed UPDATE replaces only the audited legacy charging-ownership RC in donor ODM; DLKM and the donor boot chain remain preserved. This is **not** a full source-built vendor or kernel conversion.

**Validation (December 24, 2026):** The 11.5.6 V5 signed test UPDATE passed full payload verification and booted on physical NX809J with SELinux enforcing. The maintainer confirmed 60/90/120/144 Hz, Auto configuration, camera and camera audio quality, incoming SMS, and idle thermal readings. Dynamic refresh switching, active calls/data, gaming, and extended soak remain unverified; the initial rollout is not a blanket stability guarantee. See the [V5 integration notes](patches/rr-sm8850-experimental/README.md) and [validation checklist](SOAK_CHECKLIST.md).

## Historical 11.5.6 vendor inputs and rollback

The historical source manifest pinned the vendor recipe, not a distributed vendor image. The build-time proprietary definitions remain V5-compatible; the actual vendor changes at hybrid UPDATE packaging. The local input is either a verified delta derived from the exact old and new stock vendor images, or the exact audited 11.5.6 stock image. The builder will not silently fall back to the older vendor.

```bash
# Generate once, from your own trusted extracted images:
bash vendor/nubia/NX809J/firmware/11.5.6/make-delta.sh OLD_VENDOR.img NEW_VENDOR.img
# Or use the exact verified new stock image directly:
NX809J_VENDOR_1156_IMAGE=/absolute/path/to/vendor_a.img nx809j # historical 11.5.6 checkout/helper only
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

[`manifest/nx809j-rr17.xml`](manifest/nx809j-rr17.xml) is the RR local manifest. [`manifest/nx809j.xml`](manifest/nx809j.xml) is an identical compatibility alias. **Install only one**. These manifests manage the device, kernel, vendor, native display projects and the RR-based NX809J Settings branch. The Settings branch starts from the maintainer's RR test branch and adds a device-only feature-gated refresh-rate selector. The manifest pins the NX809J Frameworks mainline with V2 telemetry and the audio DSP/call routing and EDL stability ports. The previous signed V3 build remains the runtime-tested rollback; these additional framework ports require a fresh build and on-device regression test. Non-NX809J RR branches remain independent.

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
  packages/apps/Settings frameworks/base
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

Use the matching **11.5.9 V3 ODM-aware mainline build helper**, not the older installed vendor-only `nx809j` helper. From the updated helper folder, run `bash run-battery-test.sh --build` (which restores the promoted mainline manifest, validates source pins and enables V3 packaging). A target-files build alone does not remove the legacy writer from the retained donor ODM.

The V5 pipeline verifies the actual native Soong binaries and the installed target-files entries against the vendor contract, verifies the exact audited 11.5.9 hybrid, repacks the donor ODM with the reviewed charging-ownership RC while preserving metadata, runs VINTF checks, and signs/verifies a full A/B UPDATE. Output:

```text
ResurrectedRemix-17-NX809J-*-VENDOR-11.5.9-NATIVE-SM8850-V5-BATTERY-CHARGING-OWNERSHIP-V3-ORIGINAL-CONTROL-EXPERIMENTAL-UPDATE.zip
```

A SHA-256 sidecar, partition report, display reconstruction receipt and ODM ownership receipt accompany the ZIP. The pipeline stops if the display binary hashes or donor baseline change. It verifies each target partition and retains the current and two previous completed generations only after successful signed publication. Use `nx809j-ota --native-v5 --update --vintf-only` for preflight without signing; a normal build signs automatically. Re-audit and test new outputs before changing the contract. The intermediate EDL kit is a donor/recovery staging kit, not a V5 EDL release. The V5 path supports UPDATE only; CLEAN, stock-to-RR migration and a raw source-built vendor image are not validated V5 paths.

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

## Experimental guarded screen resolution (NX809J only)

Use the matching NX809J local manifest from `nx809j-rr17`; it pins the isolated Frameworks and Settings commits. Do not install this manifest in Pixel workspaces. The native resolution integration is promoted for NX809J testing, not claimed as a hardware-validated ROM release.
The donor boot/kernel and V5 eight binary pins remain unchanged; the promoted charging build uses the exact tested 11.5.9 hybrid. The hybrid vendor builder additionally appends one validated canoe
resolution entry to the exact pinned donor XML, verifies its separate receipt and all other
filesystem entries, and leaves the original V5 contract intact.

Settings > Display > Screen resolution: High = 1064 × 2352, Max = 1216 × 2688.
Both use the real advertised refresh-rate floats. The independent system-server trial watchdog
arms a 45-second deadline before changing modes. Keep confirms only an active low mode, for
this boot session. Revert/Max restores native and the saved forced density. Timeout restores
native and requests at most one recovery reboot. Interrupted sessions recover from a durable
journal; Settings process death or user switch reverts unconfirmed trials. Hardware boot-mode
persistence for low modes is blocked. No KernelSU module is required; disable/remove the old
resolution module before booting this experiment. This is not guaranteed recovery from a
kernel hang; retain a known-good EDL/recovery path.

Before release: compile the full target, boot and verify all four rates on both resolutions,
Keep/Revert/expiry, process death, forced-density variations, user switch, restart, UDC and
fingerprint. Do not merge upstream until device tests and Pixel regression checks pass.


## NX809J charging ownership V3 — mainline baseline

The tested V3 device/runtime sources were promoted into `nx809j-rr17` following the stable December 28 charging session with the 11.5.9 vendor and V5. The original RedMagicControl remains; native Toolbox and root companion are absent. See [battery implementation and remaining validation](battery/README.md) and [11.5.9 evaluation](release-docs/11.5.9-hybrid-evaluation.md). Keep the signed V3 rollback and V2 reference. V4A driver changes and low-level firmware migration stay outside the mainline. No claim of full 80 W or complete hardware qualification.
