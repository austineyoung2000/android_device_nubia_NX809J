# Resurrected Remix 17 — NX809J native SM8850 V5 integration

**The V5 display baseline was built and successfully tested on the physical RedMagic 11 Pro.** The signed 11.5.6 vendor-only V5 UPDATE booted on the maintainer's physical device. The promoted normal helper must be revalidated on the next build. This is not an all-source vendor conversion.

| Project | Pinned revision |
|---|---|
| RR-based display_core | cd41ca0ccf7e562901193bcd2adaadfa43fb8e50 |
| RR-based display_hal | 5d4394810ea68c75cbe29b29f8f79b80f036e87a |
| RR native display_intf (LineageOS) | 70a4f1221f36758cb22595470571fcee5b976561 |

Preserve the original authorship and the ZTE compatibility patches in the hardware forks, including the source/stock ABI fixes. No SM8750 display project is replaced. The device-specific Soong configuration selects the SM8850 family, matching kernel UAPI and ZTE compatibility path.

## Build and UPDATE

1. Sync this device branch and update the existing RR NX809J local manifest using [the canonical manifest](../../manifest/nx809j-rr17.xml) (the `manifest/nx809j.xml` compatibility alias is identical), or run `python3 device/nubia/NX809J/patches/rr-sm8850-experimental/install-v5-manifest.py .repo/local_manifests/zz-nx809j-rr17.xml` from the source root. The helper saves a backup outside the XML glob and preserves unrelated entries. Never load both NX809J manifests.
2. Sync the device, kernel, vendor and both SM8750/SM8850 display project groups; do not force-sync away local work. Run `bash device/nubia/NX809J/patches/rr-sm8850-experimental/check-native-build.sh`.
3. Install the matching updated `nx809j` and `nx809j-ota` from the maintainer's build-script repository. Run `nx809j` normally. The build requests the source modules in vendor's native-display-v5.mk and the OTA host tools. The normal OTA entrypoint now requires the pinned 11.5.6 recipe and V5 UPDATE. Use the local delta or exact verified direct stock input (see the vendor guide).
4. The host builder stages the normal RR system/product/system_ext and original donor vendor/ODM/DLKM. The device's native-display-v5.py verifies the vendor contract, checks the exact SHA256 of all eight compiled SM8850 outputs and the matching installed VENDOR entries from target-files. It verifies and reconstructs the exact 11.5.6 stock vendor from a local delta or direct image, overlays the eight source outputs, and retains the audited donor companions. It preserves Android metadata, compares every filesystem entry (except recorded symlink mode normalization to 0777), and verifies all other files/partition hashes. Only reconstruction uses sudo; signing stays under the normal build account.
5. The OTA builder requires VINTF checks, signs the full A/B UPDATE with the existing RR release key and verifies payload signatures and every target partition. Output: `*-VENDOR-11.5.6-NATIVE-SM8850-V5-UPDATE.zip`, SHA256, partition report, and display reconstruction receipt. No flashing or data wipe is performed by the build. After verified publication, retention keeps the current and two previous completed generations; archive a known-good rollback separately. The EDL staging folder is **not** a V5 EDL package.

The exact V5 binary hashes intentionally stop the build-to-OTA pipeline if an upstream/toolchain change alters the display binaries. Re-audit/retest before updating that contract. A passing preflight or compiled module is not sufficient evidence of a working phone display. Do not replace the entire vendor partition with a raw source-built vendor.img.

Runtime retains the audited 11.5.6 stock allocator, mapper, SnapAlloc, demura, proprietary SDM extension, ZTE interfaces and the rest of the stock-derived A16 vendor. Donor ODM, DLKM, static boot chain, and vbmeta bytes remain unchanged; this does not restore AVB integrity for the modified vendor. CLEAN and EDL V5 packages are not part of this validated UPDATE path.

The initial patch-series publication script is historical. Do not rerun it: the V5 revisions are already pinned and published in the RR-based forks.

## RR display refresh rate control

The local manifest also pins the RR-based NX809J Settings branch. The device feature `com.resurrectedremix.feature.nx809j_refresh_rate` enables one manual/Auto selector in Settings → Display. Existing generic min/peak and Smooth Display rows remain hidden for NX809J. The picker operates on the existing platform display votes, not on new HAL binaries. Sync Settings with the device tree; the fixed modes and Auto configuration were tested, but dynamic Auto switching still needs observation.
