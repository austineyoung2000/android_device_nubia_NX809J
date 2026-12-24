# Resurrected Remix 17 — NX809J build and CI

The working RR-native SM8850 V5 release path is the maintainer's `nx809j` / `nx809j-ota` host pipeline, described in the [main README](../README.md) and [display integration notes](../patches/rr-sm8850-experimental/README.md).

The inherited self-hosted `build.yml` workflow was written for the original LineageOS 23.2 Android 16 image assembly. It targets a different source checkout, release configuration, signing path and stock-vendor packaging policy. It does not construct or verify the V5 display overlay. The inherited workflow has a guard that rejects this RR display branch or an existing V5 checkout before patching, building, signing or publishing. **Do not dispatch it for RR V5 or publish its artifacts as RR releases.** Its historical implementation is preserved for the original port.

The supported RR packaging requires the matching private maintainer host scripts, donor images, release signing keys, native SM8850 pins, and binary/metadata/VINTF/payload verification. Until an RR-specific CI runner is validated end-to-end, use the normal maintainer build:

```bash
cd ~/android/ressurected
bash device/nubia/NX809J/patches/rr-sm8850-experimental/check-native-build.sh
nx809j
```

A generic `m dist` or the legacy EDL super assembler does not produce a verified V5 UPDATE. No automatic GitHub release publishing is part of this documented RR workflow.

Historical CI design: [previous README-CI](https://github.com/austineyoung2000/android_device_nubia_NX809J/blob/68da55f1bf7ce1c0efd16fedd729542d0395bb26/.github/README-CI.md).
