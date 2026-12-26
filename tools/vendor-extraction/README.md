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

The USB source-ownership fix passed the next Soong partition check. The next error was duplicate `libtensorflowlite_gpu_jni` in the device and generated vendor namespaces. The production device's `tflite_gpu/Android.bp` documents the stock Nubia dependency used by libai_tflite, libimage_segment and libmfnr_network; this is not a Pixel-only library. The experimental device branch removes the redundant device-owned prebuilt definition and binary because the same stock pathname is already part of the verified 11.5.6 extract-utils list. The candidate remains the sole module provider; no stock input is removed. The probe masks the exact known legacy device provider using an empty read-only bind mount inside its private namespace, and prints old/extracted file hashes for comparison. This allows the existing verified candidate to be probed again without regenerating or changing the production checkout. When updating an archived device snapshot, extract into a fresh directory so files deleted by the new revision cannot linger.

The GPU JNI ownership probe confirmed that the former device binary and the new extracted stock binary have identical SHA-256 (`763396bc25669aef665ec5e560c9fb4022ae0841188f250dbe33cad73a80df44`), and Soong successfully generated its Ninja graph. Kati then found a duplicate install destination for `vendor/etc/qspa_application_packages.xml`. The pinned RR `core-utils-vendor` revision `414fa42592568a6d9537f804c3d7dd4a95fcfd86` already defines a vendor prebuilt_etc module of that name. The production generated makefiles omitted the redundant copy; only this XML and the GPU JNI file were still listed in the old extraction declarations but absent from old vendor build rules and manual copy references. The new list explicitly leaves QSPA ownership to the existing QCOM module, retains the stock input SHA-256 separately, and reports the RR provider digest at probe time. If the stock and RR XML differ, review the application/subsystem configuration before runtime testing. Updated accounting: 2,872 extract-utils files, 114 manual stock files, one source-owned USB interface and one source-owned QSPA config (2,988 total inputs accounted for).

The maintainer's QSPA comparison was byte-identical (`be5194b5b7ce1c274cac439406ee983b03f7342979e9a20d8c0f955e4f3fc8f4`) and the complete `m nothing` graph passed both Soong and Kati. Reuse that verified candidate for the first isolated image build:

```bash
bash device/nubia/NX809J/tools/vendor-extraction/probe-source-build.sh /path/to/completed-extraction --vendor-image
```

The optional image mode runs `m vendorimage` under the same private, read-only mount with the same isolated output; it does not disable ELF checks, invoke the normal hybrid OTA builder, sign a release OTA or flash a device. After a successful image build, it reports the image digest, eight installed V5 contract hashes, selected hardware files, and stock-vs-installed path and symlink differences in `WORK/installed-audit`. These are staging-tree checks, not final filesystem metadata or SELinux/VINTF verification. The known prebuilt kernel remains unchanged. Do not flash the image or merge this branch until the final image and runtime have been validated.

The first image build reached Ninja and failed in `generated_kernel_includes`: the prebuilt NX809J kernel shim copies three Bionic UAPI headers, but RR's custom generator failed to declare them as sandbox inputs. Declaring the inputs resolved the missing-header error. The second attempt showed that relative `O=` under `make -C device/nubia/NX809J-kernel` wrote the headers under the kernel directory, not the sandbox output directory. In addition, the custom generator declares only a dummy output marker. The production header comparison showed whitespace-only changes from RR's Bionic cleaner.

The revised probe verifies the exact kernel shim blob SHA, stages fresh copies of its three inputs in an external work directory, and runs the original RR header cleaner in the normal source context (with Python bytecode writes disabled). It requires byte-for-byte parity with existing production generated headers when available. It then replaces only `generated_kernel_includes` with a standard Soong genrule declaring all three real input and output files; the original exported include directory list is retained. The copied RR Soong directory is read-only bind-mounted in the private build namespace. After a successful image build the actual generated headers must match the freshly cleaned inputs. The normal kernel, RR generator and production source remain untouched. Full graph/image and runtime testing remain required.

The maintainer's third image build confirmed all three production header hashes and successfully generated the standard kernel header outputs. Ninja then progressed to 86% before the host init verifier rejected the stock Wi-Fi learner RC's `vendor.qti.hardware.wifi.wifilearner@1.0::IWifiStats` declaration. The proprietary Wi-Fi learner interface library was installed and contains the exact descriptor. The two extracted HIDL init declarations are Wi-Fi learner and WiGig `INetPerfTuner`; RR's LineageOS hardware/qcom-caf/common already declares the latter using `prebuilt_hidl_interfaces`.

The experimental device Android.bp now uses the standard Android `prebuilt_hidl_interfaces` metadata-only module for Wi-Fi learner. This declares the real interface name without creating substitute implementations or changing proprietary HALs, init files, or VINTF manifests. The isolated probe verifies both RC declarations, the extracted library descriptors, the matching stock bytes and extraction receipts, and the existing RR common WiGig metadata before bind-mounting the exact updated device Android.bp. All other init validation remains active. Metadata-only declarations validate names; they do not establish HIDL method ABI or inheritance compatibility, service registration, or runtime Wi-Fi/WiGig functionality.

The fourth image build verified both stock HIDL declarations and their extraction receipts. Its next reported failure was the single unsupported ZTE-specific init builtin `concat_props_zte` in `vendor/etc/init/hw/init.vendor.rc`. The existing production vendor baseline (2bfeeb3fa255730175ec9f1276148b6cda187cc1) already comments out that standalone command because RR/LineageOS init does not implement it. Adopt exactly that established policy in extract-utils, preserving all other RC bytes, including line endings. The extractor requires exactly one standalone command and records the original and fixed SHA-256 in `stock_init_fixups`. The probe verifies the raw and generated receipts, accepts only the original or exact fixed candidate, and bind-mounts the corrected file read-only inside the namespace. It verifies the installed corrected file after a successful image build. There is no verifier bypass or mutation of the original stock dump. This does not implement ZTE's OEM property concatenation; validate ADB/USB and relevant properties such as `ro.vendor.product.ztename` against the running production ROM before release.

Known limitation: the full source-built vendor build and runtime validation remain outstanding.

The first complete isolated vendor image build succeeded with the cleaned UAPI headers and corrected init RC verified. Staging audit still failed the exact V5 contract: six of eight binaries matched, while composer and GPU tonemapper had different hashes and ELF build IDs despite matching dependency names. Allocator, demura and SnapAlloc also differed from stock; mapper XML and QSPA XML were missing from staging. The QSPA provider itself was byte-identical to stock, so extraction now explicitly selects its existing RR module, and the probe can select it via a private, read-only makefile overlay for older candidates without modifying their receipts. Image mode checks the installed QSPA hash against the original stock input. The other differences are not accepted or waived; review the ELF and stock-path inventory, final filesystem, SELinux and VINTF before any signed test OTA.

### Source image installed parity audit (2026-12-24)

The first image missed 616 stock paths, including 97 symlinks (all absent, zero changed targets) and 231 overlay APKs. The explicit `runtime-retention.json` records all 616 paths. This iteration restores 87 stock configuration files (display calibration/alignment, mapper native declaration, audio/codec/NFC/WLAN/MPAM/haptics/camera and other configs), 97 exact symlink targets (84 Qualcomm RFS links, plus WLAN, GPU, CNE and toybox OEM aliases), and two CNE JNI libraries via normal extract-utils ELF rules. Generated files are byte-checked against the verified input dump; symlinks use RR's Soong `install_symlink` module, never copying the target or accessing persist. The source-built V5 contract and existing provider choices stay unchanged. The probe requires a fresh extraction for this new policy and verifies all retained paths after building, with no ELF or VINTF checks disabled. 430 paths remain classified for provider/ABI, permissions, manifest, overlay, preopt or other review, including the QSPA source provider selected in the preceding patch. Stock overlay files are not categorically assumed safe to remove; verify hardware-targeted resources before release. No production change, executable flashing or final metadata guarantee is implied.

The first retention build stopped in Soong before any image was generated: `libvndfwk_detect_jni.qti` is already a source module in RR's `hardware/qcom-caf/common/fwk-detect`, marked `system_ext_specific: true` and `vendor_available: true`. The extracted stock vendor-only prebuilt shared its module name, causing a partition mismatch. Give the stock vendor prebuilt a unique `MODULE=libvndfwk_detect_jni_qti_nubia_vendor` while preserving its original install stem and bytes, and translate only vendor consumers' build-time dependencies with extract-utils lib fixups. Do not override the system_ext source module, change SONAME, or disable ELF checks. The companion stock `libvndfwk_detect_jni.qti_vendor.so` remains extracted normally. The wrapper verifies the generated alias, stock filename and both library hashes. The previously verified raw dump can be reused because the path/byte retention policy is unchanged; regenerate the candidate makefiles instead of editing its inventory. Soong/Kati and installed-path validation still need to pass.

The second retention probe passed Soong after the CNE module alias, then Kati correctly rejected the raw mapper VINTF XML in PRODUCT_COPY_FILES. The mapper input is now installed with RR Soong's native `vintf_fragment` module (source `android/vintf_fragment.go`), which runs assemble_vintf and installs the processed file under the exact `vendor/etc/vintf/manifest/mapper.qti.xml` path. Its raw input remains SHA-256 verified; the installed audit records both hashes and requires the same single native mapper `@5.0/qti` declaration, allowing XML normalization and schema version updates by assemble_vintf. All other retained config files require identical bytes. No VINTF or ELF verifier is disabled; full hybrid and final-image compatibility tests remain required.

Repeat probes can now reuse a work directory that itself reused an earlier dump: the wrapper follows its recorded canonical external `raw_dump_path`, verifies the originating inventory against the exact pinned vendor image, and continues rehashing every selected config/blob/direct-copy source and verifying the audited symlink targets. It never follows a generated vendor tree as a source or re-extracts missing blobs from previous build artifacts. If the original raw dump was deleted, start a fresh extraction without `--reuse-work`.

The next Kati pass accepted the generated mapper VINTF module but rejected two owners of the actual `vendor/lib64/libvndfwk_detect_jni.qti.so` install path. A unique build alias is insufficient when RR's source vendor variant is itself pulled into the product. Keep RR's existing system_ext and vendor variants, explicitly select `libvndfwk_detect_jni.qti.vendor`, remove the redundant stock prebuilt and the prior alias/fixup, and retain the original stock SHA as a source-provider comparison receipt. Continue extracting the distinct `libvndfwk_detect_jni.qti_vendor.so` and its exact CneApp symlink. The runtime audit records the source library's SONAME and dynamic export differences versus stock. This is an ABI review, not proof of compatibility. The retention policy now accounts for 185 retained paths plus one RR source-owned path; a fresh extraction is required for the changed policy receipt. No production branches or V5 hashes changed.

The subsequent Kati pass cleared the CNE library conflict and stopped on a duplicate RFS install target at `rfs/mdm/tn/shared`. The LineageOS common Android.bp already has exactly matching literal/default symlink targets for all 84 stock RFS paths (including GNSS, modem, ADSP, CDSP, OIS, SLPI, TN and WPSS). Reuse these existing `rfs_*_symlink` modules via PRODUCT_PACKAGES rather than generating duplicate install_symlink modules. The generated policy and raw stock symlink receipts are unchanged; the probe validates actual checked-out common module names, vendor partition and exact literal/default targets, and still verifies all 97 installed links exactly as link strings. Any configured alternate RFS target is flagged by installed parity. The other 13 stock links remain explicit pending graph review. Added a read-only install-rule duplicate audit for the failed Kati file to identify other target collisions before another build. No stock RFS or persist contents are modified and no production changes are made.

The full previous Kati install-rule audit confirmed 84 RFS duplicate destinations and one additional CneApp JNI symlink destination. The pinned RR core-utils-vendor fwk-detect definition provides the exact stock CNE path and target. Stop generating the extra CNE install_symlink while preserving the graph's already selected provider and the retained stock companion JNI library. The old-graph audit requires that both CNE recipes contain the exact stock link target before rebuilding; the probe also verifies the source definition and checks all 97 installed symlinks plus the stock companion's SHA-256. 84 RFS links and one CNE link are thus retained using existing providers, with 12 explicitly generated links. No V5 or production changes.

The following Kati pass cleared the RFS and CNE failures and reported a duplicate `etc/vintf/manifest/mapper.qti.xml` destination. The exact pinned V5 SM8850 HAL gralloc/Android.bp declares `mapper.qti` with its own `vintf_fragments: ["mapper.qti.xml"]`. Its source native declaration (version 5.0 plus interface instance qti) is equivalent to the assembled stock native fqname @5.0/qti. Keep the stock XML hash and comparison copy but remove the redundant generated standalone VINTF module. The probe checks the actual pinned source module and semantic declaration, then checks the installed fragment and records the mapper library hash for runtime review. No HAL source, mapper library selection, V5 contract, production tree, or validation bypass is changed. The old graph must have only the known mapper duplicate before a repeat build.

The actual Kati rules showed that the generated stock fragment had an explicit install recipe at line 460834, while the pinned SM8850 mapper fragment was installed by a `copy-vintf-manifest-checked` Make macro at line 505623. The diagnostic now expands ownership conceptually for that specific macro (without executing Make), reports both kinds of rules, and only accepts the previous mapper failure if the two exact reviewed providers are present and no other detected destination is duplicated. Added a regression test for the actual rule forms. This is a static scan of explicit rules and checked VINTF copies, not a replacement for Kati or validation of the final image.

The next Kati failure was a Make PRODUCT_COPY_FILES versus Soong provider overlap. A complete literal-copy cross-check of the failed graph confirmed exactly five conflicts, all from the pinned hardware/interfaces Bluetooth audio utils. HFP XML matches stock bytes; LE Audio JSON configuration and scenario data do not (stock has 198 configurations, RR 209; stock has no latency_settings, RR four). Keep the stock HFP receipt and existing source provider, use the exact stock JSON pair as private read-only source-input overlays while retaining RR's existing prebuilt_etc module names, and use RR-generated binary schemas matching its compiled parser. The pinned parser explicitly tolerates absent latency settings. Both schemas retain original stock comparison receipts; their installed hashes may differ only after verification against the source module intermediary and successful strict compilation of the stock JSON with the source FBS, installed BFBS and stock BFBS using the actual built RR flatc. The probe builds flatc explicitly with vendorimage, audits all five files, and rejects validation failures. The production source and output are untouched. Added an audit of literal vendor copy destinations against Soong explicit/VINTF recipe owners, including a strict expected-five mode for the preceding failed graph and zero-overlap mode for the regenerated candidate. This checks build inputs, not Bluetooth pairing, LE Audio calls, or offload runtime stability.

The subsequent vendor image built successfully, but the stage audit confirmed that all five Bluetooth config modules, the native mapper declaration, and the CneApp companion symlink were absent. Recipe existence in Soong is not evidence that a module is selected for the product. Explicitly select the five existing Bluetooth prebuilt_etc modules and the existing CNE symlink in generated PRODUCT_PACKAGES; preserve the stock companion digest check. The mapper library was already byte-identical to stock. Attach the exact stock mapper VINTF fragment to the generated preferred mapper prebuilt, keeping the existing source declaration as a semantic comparison, and remove only that one inactive source fragment property in the private probe namespace to prevent another competing Kati recipe. Require the mapper binary to remain byte-identical. The fresh m nothing graph must have exactly one reviewed recipe for all seven formerly missing paths, no duplicate Soong recipes and no literal-copy collisions before compiling vendorimage and flatc. Installed Bluetooth schema/JSON, symlink and mapper semantic checks remain mandatory; no runtime or V5 parity gate is waived. The checked-out production device, hardware and vendor trees remain untouched. These are experimental source-build rules, not a flash-ready vendor.

The next image succeeded with all seven previously missing destinations installed, all 296 stock symlinks present with identical targets, and the mapper declaration semantically equivalent while its binary remains stock-identical. The pinned original stock configuration BFBS (3fb8ca6d...) and original default JSON (c0c7d684...) fail strict compilation under RR flatc 25.1.24 specifically because codec_specific_metadata is required by the original stock BFBS. The RR source FBS and installed matching BFBS both compile the same unchanged stock JSON successfully to identical binary output (ad89f14c...). Record only that exact pinned stock-baseline failure as a diagnostic; candidate/source schema errors, differing compiled bytes, unknown baseline failures, and altered source or stock hashes remain fatal. Each schema audit uses fresh output directories. The stock scenario schema compiled successfully and is byte-identical to RR's. Extract the stage audit into audit-installed.py so an existing pinned vendor image can be rechecked without building again. An optional independently extracted final image provides a full regular-file content and symlink comparison (not metadata/SELinux, AVB or VINTF validation). audit-v5-reference.py compares nonidentical V5 outputs only against actual contract-hash-matching reference bytes, using loaded ELF segments with only the GNU build ID descriptor normalized, allocated sections, DT_NEEDED and dynamic exported symbols. A comparison to an unverified normal build alone does not establish V5 parity. No production checkout, firmware or device changes, and no authorization to flash.

### July vendor ELF dependency closure (experimental)

The first final-image review found twelve omitted stock library paths with direct ELF consumers. The actual RR install graph confirms ten source-owned vendor variants (boot V1, graphics allocator V1, KeyMint V4, shared secret V2, thermal V3, Weaver V2, keymaster messages, Wi-Fi keystore HIDL, QTI offline camera V2 and QTI display config V2). Select the existing vendor modules explicitly; retain SHA-256 receipts for all stock comparison inputs. Retain the exact stock full AArch64 `libcamera_metadata.so` and `libskia.so` with explicit local copy rules, because no vendor install recipe existed for either (the metadata LLNDK link stub is not an installed runtime library). Do not remove DT_NEEDED entries, change V5, alter private signing material, or add proprietary binaries to Git. Fresh extraction is required. The graph checks for a single expected source owner and no copy collision. The stage check verifies actual installed paths, stock-only SHA-256, SONAME and stock exports used by direct consumers; this is not a complete ABI/linker namespace or runtime proof.

The isolated probe also tests RR's supported `BOARD_API_LEVEL_PROP_OVERRIDE := 202504` to retain the actual July stock board API property. `BOARD_API_LEVEL`, system SDK 37, generated partition release metadata and existing vendor security patch are not rewritten. The stock donor is Android 16 SDK 36, with June 2026 vendor security patch provenance; the hybrid source-built vendor continues to report its actual RR build metadata and the existing conservative patch setting until the mixed provenance is reviewed. The override is private to the probe; production BoardConfig and manifests are untouched. A successful image must still pass final filesystem, V5, VINTF and signed OTA runtime gates.


### Boot-contract bridge after the first source-vendor boot failure

The independently rebuilt vendor passed static VINTF and split-policy compilation but
stalled at the splash screen without ADB. The mounted-image comparison found 46
SELinux-label changes, five UID/GID changes, and omitted ZTE/QTI executables,
init scripts and configuration. The candidate's generated SELinux/genfs mapping
was 202604 instead of the Android 16 donor's 202504. These differences are concrete
regressions, not a proven single cause of the boot failure.

`reconcile-boot-contract.py` is a deliberately bounded intermediate experiment,
not the final standalone vendor implementation. It takes the exact audited stock
11.5.6 vendor and exact failed independently compiled vendor image as read-only
inputs. All paths, stock SELinux files/labels, UID/GID, permissions, hardlinks,
symlinks, xattrs, init/USB configuration, VINTF, properties and stock companion
display binaries are retained. The eight native V5 binaries must match the
phone-tested hashes exactly. Only a bounded set (1–12) of changed top-level
media/camera/audio shared libraries with an ordinary stock vendor label can be
replayed from the source-built candidate, after matching ELF architecture, SONAME,
ordered DT_NEEDED, runtime path/flags and the dynamic symbol signature. Protected
graphics, boot, interface and security libraries remain stock; candidate-only
paths are not introduced. This screen does not prove ABI behavior, dlopen closure
or runtime correctness. If no eligible candidate library is found, write a report
and stop without an image; do not substitute an unmodified stock+V5 image as a
successful experiment.

The helper rebuilds EROFS with the same stock UUID and partition extent, checks
filesystem integrity, remounts and verifies the entire stock inventory with only
the explicitly recorded replacements (and the existing Symlink mode normalization
exception). The output retains the existing hybrid deployment's no-footer image
format; it is not a signed or flash-ready OTA, and does not alter production or
write to a device. No binary blobs or signing material belong in Git. Run
`python3 tools/vendor-extraction/test-reconcile-boot-contract.py` for host-only
scope and dynamic-symbol tests. Next gates are actual target VINTF, split-policy
and partition/signing review, then a separately approved physical boot test with
the working build retained. A successful bridge only permits incremental expansion
of replay and migration into source-generated rules; it does not establish full
source-vendor compatibility.

### Consolidated boot-contract correction (experimental only)

The read-only follow-up confirmed all five firmware mount roots were missing in
the failed final EROFS image, although the mount rules already existed. Create
the real vendor filesystem directories through the isolated Soong fsgen overlay
(`DeviceName() == "NX809J"`, vendor branch only), not by creating empty staging
directories. Retain the four missing QSPA runtime files from the pinned donor:
the service, its init RC, qspa_vendor.rc and its native VINTF fragment; retain
the already verified QSPA packages configuration. New extraction receipts cover
each file, reject symlinks and check the service/manifest. A fresh extraction
is required once; previous receipts did not cover these paths. No binary is
committed. The graph ownership audit still runs before image compilation.

The failed source image used policy/genfs 202604 with a stock board API property
of 202504. The RR platform derives its compile-time SELinux mapping from the
release board API; a property override cannot make the policy compatible.
Do not force the version files, disable SELinux, rewrite RPMB rules or alter
the stock boot, ODM, firmware or V5 components. The source probe now mounts
the actual image read-only and reports firmware/QSPA, stock policy, metadata
(UID/GID, SELinux labels, capabilities), fstab/RPMB/secure-service init and the
eight pinned V5 hashes. A source image with differences is blocked, not
described as boot-ready. Even a clean static report needs actual cross-partition
VINTF, signing and physical boot validation before release.

For a single consolidated offline compatibility experiment, use the already
audited stock and failed source vendor (same exact image digests as above).
The bridge understands `--all-eligible`, which removes the 12-library count cap
but NOT the scope, protected-library, stock-label, hardlink or ELF ABI gates.
It retains all stock paths/labels/ownership/policy/firmware/QSPA and merges
only screened source media libraries and the eight exact V5 files. It remounts
and checks the resulting filesystem; no eligible libraries means no image.
No repeated single-library rebuilds are required for this experiment. This
is explicitly a stock-contract hybrid, NOT a finished independently generated
vendor. VINTF/runtime/signing are not established by an ELF ABI comparison.

From the RR root, **host-only tests** (no device or build):

```bash
python3 device/nubia/NX809J/tools/vendor-extraction/test-boot-contract-policy.py
python3 device/nubia/NX809J/tools/vendor-extraction/test-reconcile-boot-contract.py
bash -n device/nubia/NX809J/tools/vendor-extraction/probe-source-build.sh
```

Read-only mounts and local image generation require Linux and the existing
audited inputs, not Termux. Run after the host toolchain is available, using
new output filenames and preserving the original failed image. First add
`--plan-only` and choose a separate report filename: this verifies the stock
contract, exact V5 references and the entire eligible ABI cohort without copying
the vendor tree or creating a new image. Review the small report before removing
that option. The command below generates the candidate only after that review:

```bash
sudo python3 device/nubia/NX809J/tools/vendor-extraction/reconcile-boot-contract.py \
  --stock "$HOME/nx809j-11.5.6-vendor-audit/images/vendor_a.img" \
  --candidate "$PWD/out/nx809j-source-vendor-probe/target/product/NX809J/vendor.img" \
  --bin "$PWD/out/host/linux-x86/bin" \
  --all-eligible \
  --output "$HOME/nx809j-vendor-boot-contract-candidate.img" \
  --report "$HOME/nx809j-vendor-boot-contract-candidate.json"
```

If either V5 library in the failed source differs, supply the same verified V5
archive using `--archive /path/to/native-display-v5-archive` or a read-only
reference tree with `--v5-root /path/to/mounted/working/vendor`. If no exact
V5 hash can be recovered, the tool refuses to produce an image. The output
does not supersede the current V5 build or authorize a flash. The normal
production vendor and Pixel repositories are not changed.

### Full offline dependency evidence audit

`audit-offline-closure.py` reads the two pinned stock/failed EROFS images through
read-only mounts. It enumerates every regular vendor ELF object, checks
architecture, DT_NEEDED, SONAME, runpath, strong undefined dynamic symbols,
and exported symbols. It classifies direct candidate consumers of absent
stock vendor providers, alternative names, dependencies that might resolve
outside vendor, and stock exports imported by consumers but absent from the
candidate providers. It traces the donor closure of missing init services
(including QSPA), reports init/VINTF differences, labels and IDs/modes,
firmware mount roots, source module-info hints, and available linker configuration.
It examines the normal NX809J staging partitions as external provider hints.
The eight V5 exact references are checked individually and traced in a virtual
dependency graph only; not one actual file is replaced.

Host-only regression check:
```bash
python3 device/nubia/NX809J/tools/vendor-extraction/test-audit-offline-closure.py
```

Run from the normal Linux build account using sudo with existing verified inputs:
```bash
sudo python3 device/nubia/NX809J/tools/vendor-extraction/audit-offline-closure.py \
  --stock "$HOME/nx809j-11.5.6-vendor-audit/images/vendor_a.img" \
  --candidate "$PWD/out/nx809j-source-vendor-probe/target/product/NX809J/vendor.img" \
  --product "$PWD/out/target/product/NX809J" \
  --probe-product "$PWD/out/nx809j-source-vendor-probe/target/product/NX809J" \
  --report "$HOME/nx809j-offline-closure-report.json"
```

Use new report filenames. Optional `--linker-config` and `--apex-paths` point to
read-only diagnostic captures from the known-working NX809J ROM; these are
external hints, not evidence of candidate namespace access. No device is
required. The audit does not open compressed APEX payloads or emulate Bionic
namespaces, and reports any incomplete readelf/XML/init parsing. Missing
DT_NEEDED consumers do not prove a stock library unnecessary: it may be
dlopen-loaded or used by a service missing from the failed image. Module-info
is only an ownership hint, including source directories, not proof of a
compatible installed vendor variant. Review the resulting evidence before
choosing or adding any providers. No Android build, image generation, signing,
flashing, kernel change, or V5 source change is performed.

### Dependency audit follow-up

The completed read-only audit of the two pinned images examined 1,894 stock
and 1,804 failed-candidate ELF objects plus 1,460 external stage objects.
No missing stock-vendor provider or missing imported stock export was reported
for existing candidate ELF consumers. This does not cover absent consumers,
dlopen, external linker namespaces or runtime interfaces. The omitted stock
QSPA service has a confirmed DT_NEEDED edge to
`vendor.qti.hardware.qspa-V1-ndk.so`, which is also absent in the failed image.
The existing NX809J-only QSPA extraction now retains this exact stock ELF,
checks its audited SHA-256 and AArch64 shared-object header, includes it in the
generation receipt and final filesystem gate, and checks for duplicate owners.
Fresh receipt generation is required. No V5 source or pins are changed.

The omitted secure-element service and IPA connection manager have additional
donor dependency gaps (Thales secure-element library and netfilter/nfnetlink
libraries respectively). Review actual runtime service usage and HAL ownership
before adding those packages. Stock-only init/VINTF declarations are not
automatically reinstated: avoid duplicate source HALs and unneeded OEM services.
The other major confirmed differences remain firmware mount roots, policy
version, 46 SELinux label differences and 5 ownership differences. These
require coherent policy/metadata migration, not a permissive policy or copied
labels with undefined types. The audit remains static, not proof of boot.

### Live NX809J service contract follow-up

The live RR 11.5.6-derived vendor reports SELinux enforcing, board API and
policy/genfs 202504, and all of QSPA, secure-element, IPA connection manager,
Audio DSP RPC and ClearKey running. Secure Element SIM1/SIM2/eSE1 and
ClearKey are actually registered. Restore the four remaining service ELF/RC
closures from the exact donor: Thales library with its original secure
element service; libnetfilter_conntrack and libnfnetlink with IPA; stock
Audio DSP RPC; stock ClearKey service and its native VINTF fragment. QSPA
already has its exact AIDL ELF and manifest. Secure Element's VINTF declaration
was retained by the existing extractor; do not add a duplicate. Verify all
seven service/library ELF SHA-256 pins, AArch64 headers, actual service command,
and exact donor receipts. The runtime file set is included in the mounted
contract gate. The extractor rejects duplicate local providers and the normal
probe still checks install ownership; a fresh extraction is required.

Do not infer that the qti-media disabled/oneshot service is unnecessary because
it is stopped after boot. Its startup semantics remain to be verified.
The working device also registers the ten stock-only HAL names and the other
audio core instances. Resolve VINTF ownership (including already declared
AGM/PAL fragments) against actual RR source installs before restoring any
remaining manifest. Do not overwrite RR's deliberate health/Wi-Fi version
changes, duplicate HAL instances, or modify the V5 display declarations.

Four firmware partitions were positively observed mounted in the live dump;
the fifth directory vm-system was observed but not mounted in the displayed
mount list. Do not claim all five mounted. SELinux 202504 plus correct labels
and ownership remain required; this commit does not migrate compiled source
policy or prove the new image boots. No normal build, production V5, Pixel,
or kernel repo change.

### Direct boot-control/thermal declaration and filesystem owner correction

The live RR contract registers `IBootControl/default` and `IThermal/default`.
The failed source image lacks both VINTF declarations, while this experimental
device.mk already explicitly installs both donor executables and init RCs.
Restore only the two original donor fragments as native `vintf_fragment`
modules; do not duplicate the existing binary/RC copy rules. The extractor
validates exact AIDL name/version/instance, donor ELF architecture, init
executable, and direct-copy presence. The probe verifies one native fragment
owner and rejects competing Soong binary/RC owners, and the final mounted
audit checks the actual installed donor files. This is a source correction,
not verified on a newly built image yet.

The mounted dependency audit also identified five UID/GID mismatches: cnd,
pd-mapper and pm-service are system:system, imsdaemon and ims_rtp_daemon are
radio:radio on stock. The experimental device config.fs now declares those
owners at mode 0755, without changing service identities. Before graph or
image work the probe mounts the verified donor read-only and requires all
five donor paths to match those owners/modes and have no file-capability
xattr (otherwise stop). The final mounted audit still compares actual
ownership and capabilities. SELinux labels and compiled policy are not
altered by this correction.

Collect remaining VINTF owner and policy evidence from existing local source
and output artifacts with `bash tools/vendor-extraction/collect-owner-policy-evidence.sh
/path/to/RR > ~/Downloads/NX809J-owner-policy-evidence.txt 2>&1`. No build,
checkout change, or image writing occurs. The output records actual source
matches, existing install graph, staged VINTF declarations, mapping/compiled
policy inventory and Android init selection code. The failed probe remains
unqualified for a new flash; the 202504/202604 policy discrepancy and other
stock HAL declarations require further review. Do not change the V5 pins,
Pixel device configs, or normal build branches.

### Existing graph owners versus actual image

The maintainer's owner/policy evidence confirms four legacy checked VINTF
copy recipes (Bluetooth audio, power, AGM, PAL) and a native audio core
fragment recipe exist in the old graph, but are absent from its actual
vendor image. Keep their existing RR source service/library implementations
and original source XML versions; do not restore outdated stock declarations
on those providers. Migrate each of the four exact single-file
`vintf_fragments` properties to a separate native `vintf_fragment` module
in a private read-only Android.bp overlay, explicitly select all four
plus the existing native audio core module, and validate one graph owner
and the installed AIDL instances in the mounted image. No changes to the
checked-out source or V5 are made. The old graph is not proof that the
new packaging works; the fresh graph and image checks remain mandatory.

The donor metadata preflight refused bin/cnd. The diagnostic now prints all
five actual xattr/UID/GID/mode records before refusing any mismatch. Do not
assume the capability masks are zero; review actual donor xattrs before
changing config.fs or building. Suppress root Python bytecode writes in
the probe to avoid cleanup failures in a user-owned working directory.
The normal staged system contains mappings/genfs policy for both 202504
and 202604; the staged vendor version text is 202604 even in the directory
with stock-derived CIL bytes. Do not infer the mounted policy contract
from the mutable staging directory or edit its version text. The mounted
donor and candidate must be compared in conjunction with the real platform
and ODM policy inputs.

### Audited file capability masks and offline policy linking

The exact mounted donor report (stock SHA cfa2b38c... and previous source
image SHA d8cc3066...) proves all five owner-corrected binaries have nonzero
revision-2 effective/permitted file capabilities. cnd has NET_BIND_SERVICE,
NET_ADMIN and BLOCK_SUSPEND; imsdaemon has NET_BIND_SERVICE, WAKE_ALARM and
BLOCK_SUSPEND; ims_rtp_daemon, pd-mapper and pm-service have NET_BIND_SERVICE.
The old image had none. Set exactly these capability names in device config.fs
and require the resulting raw xattrs to match the pinned donor bytes; no
extra capabilities, init identities, or SELinux allows are added. The probe
now also requires the actual device config.fs to encode the correct mask
before generating a graph. The earlier zero-mask draft is superseded.

The staged platform has 202504 and 202604 compatibility mappings and genfs
CIL inputs. New audit-policy-link.py runs the existing host secilc on the
two mounted read-only images with the existing staged RR system, system_ext,
product and ODM CIL (no ROM build). It reports the precompiled cache selection
and platform ID matches, and both a strict compile and a diagnostic reproducing
RR init's fallback arguments. RR init already passes -N in that runtime
fallback; this test does not alter policy enforcement or build checks. A
successful link is only a syntactic/policydb compatibility test, not proof
of runtime permissions, actual on-device cache selection, or boot. Do not
change the platform board API, manually rewrite version strings or ship a
new image from this audit.


### Native Android 17 policy checkpoint (NX809J only)

The isolated policy build at device commit `e42a195355301c3333d831aec6da80b33be7a5bd` passed Android's native neverallow checks, generated vendor CIL and four context files, and emitted an ODM precompiled policy. A separate strict link against the existing RR platform produced the identical binary SHA-256 `302fcb456da59cbea02bc7ed3416769be7199fd58a603abadaedc03e02445721`. The compiled CIL contains all five restored init transitions; the public versioned CIL differs from the prior source probe only in the compiler-generated path comment. This validates source compilation and policy linking, not boot.

The probe now privately mounts that exact audited device sepolicy and config.fs, leaving the checkout untouched. Before vendorimage it compiles the native policy targets and checks all six validated generated files (ignoring full-line comments only), the 202604 policy/genfs versions, the previously empty key/TEE contexts, and the strict-link binary digest against the existing platform. Image audit repeats these checks against the mounted vendor. The legacy stock-only contract remains the default for direct audit calls without native inputs. All other metadata, unreviewed auxiliary policy files, runtime configs, service closure and V5 checks remain mandatory; no release or flash approval is implied. The remaining MAC permissions, seapp/vendor service-manager context differences and unmatched stock executable/library labels must still be reviewed; do not force stock 202504 policy into the 202604 source build or disable neverallows.

### Remaining 36 donor file labels

Twenty exact paths (ten camera/display-adjacent shared libraries and ten
existing Qualcomm/vendor executables) have deliberately narrower native
Android 17 labels than the stock generic vendor_file label. All twenty
were checked against the actual compiled vendor_file_contexts using the
libselinux lookup API and against the earlier mounted-image inventory.
Allow only those exact stock/native label pairs, and only after the native
policy receipt and strict link have passed. File ownership, permissions,
capabilities, and V5 byte hashes remain independently mandatory. No new
access rules are granted by this exception.

The other sixteen executable labels refer to absent OEM init domains.
audit-remaining-oem-policy.py projects their direct stock dependencies
against the audited native CIL in both staged and live-platform profiles.
The projection resolved all sixteen groups in both profiles (484 direct
rule statements summed per profile); strict compilation of these proposed
groups has not yet been performed. No projected permissions are installed.
The vendorimage probe now stops before image compilation if any of these
OEM init transitions is absent. The validated native-policy receipt must
be refreshed after actual reviewed source-policy changes; do not bypass
this guard or replace it with a permissive or generic domain. Auxiliary
policy context differences and final image metadata also remain gates.
This checkpoint is not a boot or AOD/fingerprint validation.

### Strict compiler checkpoint: remaining sixteen (diagnostic, not installable)

Rebuilt an unmodified modern secilc from the LineageOS android_external_selinux
lineage-24.0 source commit `fbd5d3e731d34bc2ad6e5cacc43efa3a14a863c4`,
checking all 161 source blobs against the Git tree. The host flex and m4
were verified against their LineageOS prebuilt Git blobs
`4c9a8561f5390829996c9fb70ba60bf8ad79fdc5` and
`5990d4eeeabc2df8557cba3861e5d7de379f27e0`. The resulting secilc SHA-256
was `5c2ddeb99b546f3bcfce2a703c5a4aa9e0b18492874553bd640bd2edab4191ad`.
No compiler source or binaries are installed on the target or included here.
The strict staged baseline exactly reproduced the previously validated
native binary `302fcb456da59cbea02bc7ed3416769be7199fd58a603abadaedc03e02445721`.
The live-platform strict baseline also passed with SHA-256
`d30331790996a884e1590dafe6223d5b89970596e8d5abe9ff069e0f7a762f77`.

The first combined projection exposed missing HAL attribute/resource
dependencies for IFAA and the ZTE subsystem. Add those explicitly to the
diagnostic groups (498 direct rules combined), then run the strict
compiler with the original policy capabilities and neverallow checks
enabled. Both staged and live profiles rejected exactly the reported
stock direct-DSP rule for vendor_acoustic_default: ioctl/read/open on
vendor_xdsp_device conflicts with the Qualcomm SM8850 domain.te:96
neverallow. Do not relax that rule, assign the OEM daemon an unrelated
privileged domain, or silently drop the permission and claim functional
parity. A reduced acoustic diagnostic with that direct rule omitted links,
but its closed-source daemon must still be shown to work; do not install it.

All **15 non-acoustic domains** (453 direct rule statements) passed
together on both staged and live policy profiles. Results are diagnostic
compiled-policy compatibility, not permission to install or boot proof.

| Strict probe | Projection SHA-256 | Result/output SHA-256 |
| --- | --- | --- |
| All 16, staged and live | e6788f03393b60cce81c6e78a74cf8e6b84bbcd59ae83397a7c60ad04bdac946 | rejected by neverallow |
| Other 15, staged | 2268f9c9ef5caa3c93deb42233d1ace36ec6170abe4bf20e9fb307fb0bdfbcaf | 4652e7b47eb178261a969c743085921b48d40cf006b876376a80f95704d062f4 |
| Other 15, live | 2268f9c9ef5caa3c93deb42233d1ace36ec6170abe4bf20e9fb307fb0bdfbcaf | 2bcf3405fecf971bfb64bd59da8b03e18f4e27c93ed5b4a3de875eb0ddfd5189 |

Separate strict staged links passed for the corrected IFAA and ZTE
subsystem projections. Source candidates for two narrowly scoped
non-display domains (zte_qrtrlookup and zsubdiagcallback) are in
policy-candidates/, with exact donor executable-label fragments. Both TE
statement sets match the projections in both profiles, and both label
selectors match the donor exactly. These files are not in the active
device sepolicy directory; native Android source compilation and a renewed
receipt must precede any installation. No new running policy was granted.

The additional SELinux context inventory identifies 91 donor file
selectors (88 absent exact selectors, 3 conflicts), 46 property selectors,
8 service selectors, 3 hwservice selectors and 51 genfs selectors without
exact native matches. The three file selector conflicts are IFAA's
existing fingerprint executable label and two NFC device nodes. Do not
blindly replace any of them. The genfs audit includes touchscreen AOD
nodes and must not be used to alter V5 or current input/power behavior.
Exact-selector inventory is not proof of regex/prefix disjointness or
runtime access. The remaining resource labels, native source compilation,
acoustic incompatibility and final mounted-image checks are still gates.
Use --profile and --group to limit diagnostic strict tests without
skipping the baseline. The full vendorimage build guard remains unchanged.

### Source-policy and context integration review

See [SOURCE-INTEGRATION.md](policy-candidates/SOURCE-INTEGRATION.md) for
reconstructed host source-compiler results, ten exact executable label
candidates, and acoustic-service evidence. The new `.review` files are
inactive, not a replacement for a native Android policy-only build. The
existing audited policy receipt and vendorimage guard remain unchanged.

### Native policy-only and remaining context evidence

See [NATIVE-PREFLIGHT.md](policy-candidates/NATIVE-PREFLIGHT.md) for the
expanded binary comparison, context ownership evidence and acoustic
blocker. The reconstructed source binary is not equivalent to the strict
projection. `probe-oem-policy-only.sh` prepares a separate NX809J policy-only
compile, not a ROM build. Compiled evidence must be reviewed before
promotion; existing guards and the V5 stack remain unchanged.
