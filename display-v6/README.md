# NX809J native SM8850 V6 source candidate

Experimental only. Do not merge into `nx809j-rr17` without a booted, signed
candidate and runtime validation. Device baseline:
`606d724ab810a5eb6620a2f2cb1e9217f869d412`.
Native V5 core baseline: `48f18d2b79bcc2f38bdd3a8043169691854e7d5d`.
V6 core pin: `a9e4d87cd1fe250262bdb931e411061fa9b67c87`.

## Changes

- Native display: NX809J_NATIVE_DISPLAY, primary panel, 1064x2352 framebuffer,
  1216x2688 mixer only. If the existing proprietary RC preparation fails and
  post-prepare succeeds with no handled/dirty mask, keep normal GPU/SDE drawing
  of all mask layers. After three consecutive failures, retry at most once per
  two seconds of continuous unchanged geometry/layer set. A changed framebuffer
  or mask layer set allows the original stock path again immediately. A
  successful, dirty or handled RC result always stays on the original path.
- This mitigates a failed proprietary hardware mask path; it does **not**
  manufacture missing mask data or prove that High-mode hardware RC acceleration
  is repaired. Keep testing the original plugin's behavior. If its return values
  do not correspond to the warning, the new retry guard will not activate.
- RedMagic Control UDC: retain camera callbacks, self-masking exclusions,
  overlay permissions, original rotation transformation and V5 physical mask
  size tolerance. Scale only the internal High display layout by 7/8.
  Max retains (608,70), r48; High uses (532,61.25), r42 in portrait.
  Landscape and inverted rotations use the same native transform.
- No stock mask or calibration library, DSI clock, color/dithering ABI,
  HDR, refresh rate, brightness, screen mode, kernel, ODM, SELinux,
  Toolbox, Trigger Bridge, Settings or framework change.

## Manifest and build safety

`manifest/nx809j-display-v6.xml` is the separate source overlay.
The existing `manifest/nx809j-rr17.xml` and `manifest/nx809j.xml` are
unchanged. V5 production tools deliberately pin the previous core and device
commits; do not relax those checks or distribute a raw locally built vendor
partition. Use a separately reviewed experimental packager with exact V6 source
pins, the existing verified 11.5.9 stock hybrid and ODM V3, eight-module
whitelist, all current QAPE, pump, parity and recovery validations, and
matching AVB/OTA signing before device installation. No build/flash has been
performed here.

## Host-only tests

From the source root, use these when both experimental projects are synced:

```sh
core=hardware/qcom-caf/sm8850/display/core
tmp=$(mktemp -d)
g++ -std=c++17 -Wall -Wextra -Werror -pedantic -fsanitize=undefined \
  "$core/sdm/libs/core/tests/nx809j_rc_retry_test.cpp" -o "$tmp/rc-test"
"$tmp/rc-test"
app=device/nubia/NX809J/RedMagicControl
javac -d "$tmp" "$app/src/com/nubia/rmcontrol/UdcMaskGeometry.java" \
  "$app/tests/UdcMaskGeometryTest.java"
java -cp "$tmp" com.nubia.rmcontrol.UdcMaskGeometryTest
rm -rf -- "$tmp"
```

The retry-policy test and Java geometry test passed on the host. These
are not Android/Soong compilation results or device runtime certifications.

## On-device acceptance checklist (after reviewed packaging)

1. Verify device NX809J, SELinux enforcing, approved vendor/ODM receipts,
   unchanged HAL/interface/kernel, stock calibration and existing color ABI.
2. Test Max/High at 60/90/120/144 Hz and Auto. Switch Max -> High -> Max
   repeatedly while scrolling and idle; check HDR, color, dithering, HBM,
   lock/wake, AOD, screen recording and external display.
3. Capture `adb logcat -d -s SDM:I` and `adb shell dumpsys SurfaceFlinger`;
   inspect `RCJsonParser`, `RCParserIntfImpl` and
   `NX809J V6: stock RC unavailable`. Verify hardware RC where it succeeds,
   no mask disappearance or clipping, no sustained warning storm, and normal
   composition of mask layers if the plugin does not support High.
4. In a third-party selfie-camera app, check front camera open/close at
   both resolutions and all rotations; use bright background and physical
   observation (secure overlay may not appear in screenshots). Confirm
   the actual mask centers above the sensor and no flare regression.
5. Preserve both RedMagic Control/Toolbox entries and all existing hardware
   functions. Retain rollback to the exact previously tested V5 package.

If any display behavior regresses, restore V5; do not mix mismatched signed
partitions or force panel clock or calibration changes.
