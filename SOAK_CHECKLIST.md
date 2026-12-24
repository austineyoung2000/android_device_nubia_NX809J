## 11.5.6 MR1 GB runtime validation (2026-12-24)

- Confirmed: signed OTA/payload and VINTF, boot, SELinux enforcing, all four fixed physical modes and Auto settings, cameras and camera audio, incoming SMS, idle thermal samples.
- Pending: dynamic Auto switching, active-plan calls/data/VoLTE, gaming/sustained-load, full peripheral and longer-term soak checks. No active cellular plan was available. The new acoustic HAL is declared on demand; actual use has not been tested.
- Keep a known-good 11.0.18 V5 rollback outside automatic build retention. Only the vendor is migrated; existing donor ODM/DLKM/boot are retained.

# Resurrected Remix 17 — NX809J V5 validation checklist

Run on a backed-up RedMagic 11 Pro with a known-good RR installation and the supported stock-derived Android 16 donor baseline. A fresh integrated build and UPDATE must be tested even though the earlier V5 display test reached a working UI. Do not factory-reset a daily-use device merely to run this UPDATE checklist.

## 1. Source and package integrity (required)

- [ ] Effective manifest uses native SM8850 V5 core/HAL/interface pins; RR SM8750 projects remain separate.
- [ ] Native-build preflight passes; shared A17 patches verified without conflicts.
- [ ] RR compile and target-files packaging complete.
- [ ] All eight source outputs and installed VENDOR entries match the validated V5 hashes.
- [ ] Donor reconstruction receipt verifies expected files, metadata, and other partition hashes; VINTF check passes.
- [ ] OTA and payload signatures verified with the matching RR release keys; ZIP SHA-256 and partition report retained.
- [ ] Correct V5 UPDATE filename; no unverified CLEAN or generic source-built vendor package used.

## 2. Boot and display (required)

- [ ] Supported UPDATE applies on existing compatible RR; user data retained.
- [ ] Boot animation and lockscreen/launcher visible; sys.boot_completed=1; warm reboot works.
- [ ] Composer, allocator and SurfaceFlinger stable; no recurring crashes, linker errors or DRM failures.
- [ ] Touch, gestures, rotations and screen on/off work; no black screen or flicker.
- [ ] Settings → Display exposes Auto and 60/90/120/144 Hz once, without duplicate generic controls.
- [ ] Each fixed rate writes the matching minimum/peak settings, reports the expected active display mode under normal conditions, and persists across reboot.
- [ ] Auto restores minimum 0 and peak physical maximum; Android can switch modes under content, app and power policy. Confirm actual switching rather than assuming it from the label.
- [ ] Manual/auto brightness, low brightness and bright conditions/HBM work; no abrupt transitions.
- [ ] HDR/SDR media, color modes, video and GPU-heavy apps/games render correctly.
- [ ] AOD, sleep/wake, double-tap-to-wake and fingerprint illumination/unlock.
- [ ] Screen recording, protected content and external display (where supported).

## 3. Remaining device regression tests

- [ ] Telephony: SIM, incoming/outgoing calls, two-way audio, VoLTE as supported, mobile data, SMS/MMS, airplane mode.
- [ ] Audio: speakers, mic, wired/BT routes, calls, haptics.
- [ ] Camera: all supported rear lenses, under-display front camera, video, third-party camera apps, torch.
- [ ] Connectivity: Wi-Fi/hotspot, Bluetooth, NFC, GPS, USB/ADB.
- [ ] Power: charge rate, charge limit, suspend/idle drain, battery reporting, thermals.
- [ ] RedMagic hardware: fan, RGB, Magic slider, shoulder triggers; Toolbox and Trigger Bridge compatibility.
- [ ] Biometrics: enroll and unlock; separately document any screen-off limitations.
- [ ] System: recovery accessibility, updater/snapshot status, SELinux state and any new persistent AVC denials.
- [ ] RR UI and customization features; no cross-device framework regressions.

## 4. Evidence and sign-off

Record build ID, effective source revisions, update SHA-256, display receipt, donor fingerprint, active slot, boot status, display modes and relevant logs. Record pass/fail/not-tested rather than carrying historical limitations forward as proven facts.

The earlier V5 boot/display success is not a complete regression test of the next integrated full ROM. CLEAN installation, migration from stock and V5 EDL remain separate test tracks. Preserve a known-good recovery path.
