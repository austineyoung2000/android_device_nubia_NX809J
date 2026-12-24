# NX809J native RR SM8850 compatibility experiment

**Experimental, not yet compiled or boot-tested.** NX809J runs Android 17 RR atop a stock-derived Android 16 vendor/ODM/DLKM set. This branch activates reviewed ZTE-specific source fixes on RR's own SM8850 generation without changing stock proprietary files. It must not be flashed just because the source checks pass.

## Active source revisions

| Project | Official RR base | Pinned test commit |
|---|---|---|
| display_core | 6722f487e0556a646f8609a1c528fd7605bc8144 | ce3014087166cd1ed53d34e4dfcd9a723ba4ee9c |
| display_hal | eefc5bc45bd1c1c7719451db359f99e611b1ea54 | ed633c0f2284ae858b8cde5f880faab419711b9b |
| display_intf | RR's LineageOS pin (unchanged by this branch) | RR manifest |

Both forks contain exactly two port commits on top of RR, with IronShing and EvoX12 Spike as the original Git authors. The ported files match the locally verified patch outputs. The original IronShing trees and personal RR stable branches are not changed. The SM8750 projects remain RR's native ones. The device-specific `qtidisplay.nx809j_native=true` Soong gate enables the matching stock kernel UAPI and timing fixes in the source modules. Sanitizers and normal extension composition are retained.

## First build

1. In a separate RR test checkout if possible, back up the current NX809J-only local manifest. Replace it with `manifest/nx809j-rr17.xml`; never load both. Preserve unrelated local manifests and personal RR patches.
2. Run a normal repo sync; do not use forced sync to replace an existing project containing local work.
3. Run `bash device/nubia/NX809J/patches/rr-sm8850-experimental/check-native-build.sh`. This verifies both pinned commits, file hashes, the native namespace, and the device UAPI header module.
4. Use the same lunch target as your working RR build and run `m nothing`. Then attempt the display source module directories with `mmm hardware/qcom-caf/sm8850/display/core/sdm/libs/dal hardware/qcom-caf/sm8850/display/hal/composer`. Capture failures and confirm actual source-built output in Soong intermediates; a prebuilt selected in place of a source module is not a successful source compile.
5. Build the usual RR system images only after the graph and source checks pass. Save build logs and the known-good vendor/ODM/DLKM hashes.

## Important runtime and OTA distinction

The current super packaging script deliberately uses existing stock-derived vendor, ODM and DLKM inputs, not the newly compiled vendor.img. Therefore a system-only build cannot exercise the new source composer and SDM code if it keeps the existing vendor display files. Actual runtime testing requires an explicitly verified, coherent display replacement on a copy of that vendor baseline; first inspect compiled binaries, their dynamic dependencies, exported/undefined symbols, interface versions, and VINTF. Do not switch isolated SDM libraries or run the disabled legacy source-display conversion. Do not flash a generic source-built OTA or build vendor.img: neither is the validated stock-derived package. A flashable update ZIP needs a separately verified target partition set, compatible signing/recovery and slot/snapshot handling. Preserve the working ROM as a fallback.

The original authored patch series and publication helper are kept for reproducibility; the patched revisions are now published, so the helper need not be rerun. No build or device test has been performed yet.
