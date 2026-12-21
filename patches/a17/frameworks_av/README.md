# EXPERIMENTAL — NX809J UDC JPEG selfie enhancement

**Not production-ready. Disabled by default. No vendor blobs or stable branch changes.**

## Evidence

On Evolution X 12.5, the stock-derived NubiaCamera (Android camera ID 3; vendor logical ID 1)
requests the INT32 vendor tag `com.zte.chi.UDCEnhance.mode = 1` on a non-repeating
`STILL_CAPTURE` targeting a 2304×1728 JPEG BLOB, with a separate PRIVATE preview output.
Its result echoes 1; the capture logs show the existing vendor UDC/NPU pipeline running.
The comparison BSG GCam capture requests RAW10 and YUV, uses CUSTOM capture intent and
deliberately disables Camera2 noise reduction. GCam is not a target of this experiment.

## Scope

The framework patch is applied on top of IronShing/frameworks_av
`nx809j-evo125` (checked against commit `4fa21231074de771673da713c626533be1bd8c59`).
It injects the observed INT32 value only for one explicitly selected nonprivileged
package on NX809J camera ID 3 (also verified front-facing), one still request, a
2304×1728 SDR JPEG target and exactly one additional PRIVATE preview output.
It excludes reprocessing, repeating requests, bursts, RAW/YUV sessions, shared mode,
known GCam packages, NubiaCamera and Face Unlock. It resolves the vendor tag by name
and type, and never overrides a client's existing tag or modifies advertised hardware
capabilities, noise reduction modes, vendor configuration, display mask, or sensor IDs.
It fails closed on an absent tag, unexpected session shape or metadata error.

## Build and test

1. Only use the `experimental/nx809j-udc-quality` device-tree branch. Its local manifest
   selects that branch while retaining IronShing's other project revisions.
2. After source sync, run `bash device/nubia/NX809J/patches/a17/apply-a17-patches.sh`.
   The script explicitly checks that the experimental framework commit was applied.
3. Build the complete regular EvoX test ROM. This is a frameworks/av change, not a
   flashable KSU module. Do not apply standalone mismatched framework binaries.
4. Flash the experimental ROM via your established test process. Start with the property
   unset and verify NubiaCamera, BSG GCam, rear photo/video, Face Unlock and third-party JPEG.
5. On a rooted test phone only, select one known JPEG-only Camera2 test app:
   ```sh
   su -c 'setprop debug.nx809j.udc_experimental net.sourceforge.opencamera'
   ```
   Replace the example package with the actual installed JPEG test package. The app must
   request exactly the supported still/session shape; the example has not been verified to
   do so. Use its Camera2 API, standard SDR, ~4 MP (2304×1728) front JPEG, no RAW, no burst.
6. Capture matching off/on selfies at fixed lighting and exposure. Look for
   `EXPERIMENTAL NX809J UDC: enabled for JPEG still`, the vendor request/result
   `com.zte.chi.UDCEnhance.mode: [1]` and successful `yuv_udc` inference. If the
   tag does not apply, do not broaden the guard until the actual session is understood.
   If the tag is present but vendor inference is missing, HAL use-case selection may
   require other stock-specific settings. Do not spoof an app identity or force RAW.
7. Turn the experiment off immediately if capture fails, preview stalls, or quality
   degrades:
   ```sh
   su -c 'setprop debug.nx809j.udc_experimental ""'
   ```
   The nonpersistent debug property is empty by default and is not automatically
   restored on reboot. Untouched stable ROM remains the fallback.

## Validation status

Patch application and whitespace checks passed against the exact fetched framework file.
30 mocked C++ request-policy cases passed (positive path, opt-in, incompatible device,
camera direction, session/intent/format, explicit settings, unavailable vendor tag,
update failure, stock/GCam/Face Unlock exclusion). This is a host-side logic test, NOT
a full Android build or device validation. No physical image-quality improvement is
claimed. Keep this branch out of production until build and comparative hardware tests pass.
