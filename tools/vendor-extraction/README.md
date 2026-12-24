# NX809J RR17 experimental self-extraction

The first phase of the Muppets-style source vendor experiment. The production device and vendor trees, V5, recovery and normal hybrid OTA packaging remain untouched. This branch deliberately does not generate an installable OTA.

## Run on your Linux build machine

Prefer a dedicated RR source checkout. Do not replace the primary local manifest in a source tree containing uncommitted changes. Install only one NX809J manifest: [manifest/nx809j-source-vendor-exp.xml](../../manifest/nx809j-source-vendor-exp.xml). It retains the exact native V5 hardware pins and uses the experimental device/vendor refs.

From the RR root, with host `lpunpack`, `fsck.erofs`, `avbtool` built (and the existing RR extract-utils/prebuilts synced):

```bash
python3 device/nubia/NX809J/tools/vendor-extraction/extract-stock.py \
  --vendor-image "$HOME/nx809j-11.5.6-vendor-audit/images/vendor_a.img" \
  --work "$HOME/nx809j-source-vendor-audit-$(date +%Y%m%d-%H%M%S)"
```

Alternatively use `--super "$HOME/Downloads/11sPro_11.5.6MR1GB/super.img"` in place of `--vendor-image`. Do not run as root. Neither option writes input images, device partitions or source files.

Start with the inventory; inspect `missing.txt`, `stock-unlisted.txt` and `inventory.json`. The list is based on 2,841 previous declared entries: six listed V5 targets are removed from extraction (all eight are guarded, two were already absent); two retired ZTE AIDL blobs are removed, and 50 new July paths added (one was already declared). The initial list had 2,883 unique targets. The verified 11.5.6 vendor dump is missing only two legacy burst super-resolution models (`burstsr_x1_5_f4_608_608_4Binary.bin`, `burstsr_x2_f4_528_528_4Binary.bin`); the maintainer also searched the original ODM, product, system_ext and system images and found neither. Remove those two stale declarations, retain `burstsr_x1_5_f4_192_192_4Binary.bin`, and add the present `burstsr_x1_5_f4_192_192_4_cam30Binary.bin`. The 2,882-entry stock inventory subsequently passed with zero missing files on the maintainer PC. Eight newly added color/shape APK overlays under vendor/overlay target com.zte.aimemory, com.zte.beautifyadapter, com.zte.personalagent, and com.zte.dfs. Their manifests were read with aapt2 and all four target packages were confirmed absent on the boot-tested RR hybrid. Exclude those eight application-only overlays (not HALs or camera libraries); keep them in the raw dump for review. The revised 2,874 unique targets preserve prior flags, module names and renames. Generation of all 2,874 entries succeeded on the maintainer PC. Do not assume the 192-pixel models are equivalent to the retired models; validate camera behavior on the eventual source-built vendor. Only the eight verified-unused target-app overlays are removed at this stage. The subsequent direct-copy inventory found 114 real stock files (15 in device.mk, 99 in firmware_pcf.mk); the only reported missing item was a commented directory reference. The extractor now discovers the existing literal PRODUCT_COPY_FILES pairs, ignores comments, checks for overlap with extract-utils and the eight V5 targets, and copies those 114 inputs byte-identically into proprietary without adding install rules. The device makefiles continue to own their destinations. The current scope is 2,874 generated entries plus 114 manual stock files. No additional target-app overlays or hardware files are removed.

After the missing paths are reviewed and resolved, repeat with a **different new work directory** and `--generate`:

```bash
python3 device/nubia/NX809J/tools/vendor-extraction/extract-stock.py \
  --vendor-image "$HOME/nx809j-11.5.6-vendor-audit/images/vendor_a.img" \
  --work "$HOME/nx809j-source-vendor-candidate-$(date +%Y%m%d-%H%M%S)" \
  --generate
```

To resume a failed generation without unpacking stock firmware again, add `--reuse-work /path/to/earlier/extraction-directory` and choose a new `--work`. The script verifies the original image and checks every currently selected source against its earlier raw-dump SHA-256 receipt. It uses a fresh generation root, never the previous partial output. If any selected source changed or was not inventoried, a fresh extraction is required. Older inventories do not contain the manual-copy SHA-256 receipts, so perform one fresh extraction before attempting to reuse a dump with this version.

The extractor uses the current LineageOS-style `extract-files.py` and its fixups with a fresh, isolated source root. It emits staged blobs and generated makefiles in `WORK/source-root/vendor/nubia/NX809J`. It checks all destinations and requires the four generated build files; the separate manual-copy inventory and generated hashes must agree, with zero unresolved direct-copy paths. It appends the V5 source module include and copies the versioned V5 and firmware metadata. It never uploads proprietary bytes or substitutes old blobs. Any failures require review; do not bypass them.

## Before integrating or building

Compare generated Soong/makefiles and `unresolved_direct_device_paths` against the original vendor and device rules. Reconcile custom init/VINTF attachments, file paths, source-built overrides, module renames, dependencies, firmware symlinks, policy/metadata, and existing ODM/kernel/DLKM contract. Keep V5 source hashes fixed and verify vendor hardware/performance components including `gameperfd` and `redmagic_hw_arm.rc`. The current production preflight intentionally rejects unvalidated branch revisions; do not loosen it or run the normal hybrid builder to test a source vendor. The next phase is a source-built vendor target-files audit and a separately labeled signed UPDATE only after those gates pass. See the vendor branch's firmware/11.5.6/source-extraction.md for the complete hardware review.

The maintainer's V4 generation passed with 2,874 generated entries, 114 byte-identical manual stock inputs and zero missing/unresolved paths. This confirms extraction, not final vendor install parity.

## Static parity audit

Run `tools/vendor-extraction/audit-generated.py` with the RR checkout, the same experimental device snapshot used by the extractor, the completed extraction work directory, the exact production vendor commit and a new external review directory. It rechecks generated file digests and produces makefile diffs, module/copy/package deltas, literal copy conflict candidates, V5 metadata checks, symlink inventories and unlisted runtime/hardware review lists. It never changes the checkout. It is a heuristic static review, not a complete Soong parser or a build gate. The production BoardConfig still assumes stock vendor SELinux policy; the source-built image needs a separate SELinux, filesystem metadata, VINTF and installed file audit before flashing.

The first static audit found no duplicate named modules, literal copy conflicts or V5 prebuilt conflicts. The previous generated vendor had manual `prefer: false` overrides for libaudioeffecthal.qti, libdisplayconfig.qti and libdisplaydebug and `enabled: false` for Manifest_IAGM.xml and Manifest_IPAL.xml; the extractor now reapplies those exact selections and removes the disabled fragments from generated PRODUCT_PACKAGES. The stock XMLs remain in the extracted files for audit. This preserves the production build's provider selections, not a claim that their source-built runtime equivalents match the previously flashed stock-derived image. The pinned native HAL defines source allocator, mapper and demura modules; its display product lists snapalloc as well. The working hybrid only replaced the eight contract files, so all these other source-vendor providers still require installed-output and ABI verification. The enhanced audit groups changed module properties, tracks ELF check transitions, inventories stock symlinks by directory, and lists unselected display/init/VINTF paths. No automatic symlink, SELinux, or undocumented ELF-check policy changes are made.

The next real audit verified all five selections, zero literal copy conflicts, and the unchanged V5 contract. It also identified 1,366 old `check_elf_files: false` properties absent in regenerated modules, 242 changed target blocks, and the one missing `overrides` property on `libtensorflowlite_jni_nubia_vendor`. The generator now restores the exact production TensorFlow override after verifying its install stem and stock source path. Do not automatically reintroduce the blanket ELF-check exemptions: review concrete dependency/ABI errors first. The regenerated modem-bindgen library is present in the candidate under a changed module name; verify its installed stem before runtime testing.

## Isolated build graph probe

`probe-source-build.sh /path/to/completed-extraction` is run from the normal RR source root as the build user. It verifies the completed inventory, restored selections, and V5 revisions. It uses sudo only to bind-mount the candidate vendor read-only inside a private mount namespace; runs lunch and `m nothing` as the normal build user with `OUT_DIR=out/nx809j-source-vendor-probe`; and the private mount disappears when the process exits. Keep the regular source checkout, vendor checkout, and normal out/ artifacts unchanged. No OTA or vendor image is generated by this probe. A successful graph does not validate the 296 stock links, OEM policy, stock/display configs, VINTF, or actual installed ELF filenames.

The first isolated graph probe reached Soong and failed on the July `android.hardware.usb-V3-ndk` prebuilt competing with the source module (partition system != vendor). RR's LineageOS hardware/interfaces USB AIDL is frozen and vendor-available at version 3. The candidate now declares 2,873 extract-utils blobs, 114 separate direct-copy sources, and one source-owned USB V3 library (stock SHA-256 retained separately; no generated prebuilt). It explicitly requests `android.hardware.usb-V3-ndk.vendor`. Verify the resulting installed filename and interface ABI against the recorded stock input before runtime testing. This is the only newly listed standard android.hardware AIDL library. Other July OEM-specific AIDLs remain intact.

Known limitation: the full source-built vendor build and runtime validation remain outstanding.
