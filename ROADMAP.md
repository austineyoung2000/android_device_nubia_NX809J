# Resurrected Remix 17 — NX809J development roadmap

The native SM8850 V5 display baseline has been built and tested on physical RedMagic 11 Pro hardware. Its device/vendor and host-build integration is now committed on the RR display branch. Further items below describe validation or possible future work, not confirmed release features.

## Next validation gates

- Build RR from the current committed device/vendor and pinned V5 hardware revisions; confirm the standard UPDATE builder selects all eight native display files.
- Verify the signed hybrid payload and test an update from an existing compatible RR installation, including warm reboot, lock/unlock, idle and display wake.
- Exercise 60/90/120/144 Hz switching, brightness/HBM, AOD, HDR, GPU composition and the under-display fingerprint interaction.
- Test telephony, camera (especially under-display front camera), power/audio, sensors and RedMagic gaming hardware against the existing RR baseline.
- Record real SELinux state and any new persistent denials; do not treat a previous policy experiment as proof for this build.

See the [soak checklist](SOAK_CHECKLIST.md) for release evidence.

## Future investigation

- Review newer RR display source revisions through a fresh ABI and device audit before moving the V5 pins.
- Investigate additional device-specific hardware compatibility and regressions based on logs and on-device testing.
- Evaluate a more complete source-built vendor/kernel path separately; the validated UPDATE intentionally keeps the stock-derived A16 vendor and donor boot chain.
- Clean installation, stock-to-RR migration and V5 EDL packaging require separate end-to-end validation.

Original bring-up and historical kernel/SELinux plans remain in the [previous roadmap](https://github.com/austineyoung2000/android_device_nubia_NX809J/blob/68da55f1bf7ce1c0efd16fedd729542d0395bb26/ROADMAP.md). They are not current RR release commitments.
