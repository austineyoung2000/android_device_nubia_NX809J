# Resurrected Remix 17 — NX809J installation scope

This branch is the native SM8850 V5 display integration for RR on the RedMagic 11 Pro (NX809J / canoe), paired with the stock-derived Android 16 vendor.

## Before installation

- The supported initial RR installation requires the correct REDMAGIC OS 11.0.18 GB baseline and the appropriate unlocked/Orange State setup. Follow the **current RR release-specific installation guide** from the maintainer; this branch does not supply a fresh-install kit.
- Back up important data and have the known-good RR/stock recovery kit available.
- Use only packages for NX809J from the matching RR release. Do not substitute boot, vendor, firmware or recovery images from other branches.
- Do not relock the bootloader on the modified hybrid build. The existing donor vbmeta policy is retained.

## V5 UPDATE

The native V5 display build was tested on a physical NX809J; automatic integration into the full RR build and UPDATE is the next validation step. The maintainer's build helper produces:

```text
ResurrectedRemix-17-NX809J-*-VENDOR-11.5.6-NATIVE-SM8850-V5-UPDATE.zip
```

Use the matching RR updater/recovery procedure for an existing compatible RR installation, after checking the companion SHA-256, partition report and V5 display receipt. Wait for any active A/B snapshot merge to finish before attempting another update. Do not interrupt installation, manually format metadata or change slots during an active update.

This is a boot-tested 11.5.6 vendor-only UPDATE with native V5, not a clean installer or stock migration package. The initial RR firmware prerequisite remains 11.0.18 GB; no new clean EDL route is validated. The separate EDL staging folder does not contain the V5 display replacement. There is no validated V5 EDL or CLEAN installation procedure in this branch. If you encounter a boot or display problem, use your known-good recovery path and contact the maintainer with the build ID and logs.

## Historical installation material

The [original LineageOS Android 16 installation guide](https://github.com/austineyoung2000/android_device_nubia_NX809J/blob/68da55f1bf7ce1c0efd16fedd729542d0395bb26/release-docs/INSTALL.md) remains available in Git history for port research. Its boot-chain, fastbootd, EDL, root and wipe instructions do **not** apply to this RR V5 branch.

See the [main README](../README.md) and [V5 integration notes](../patches/rr-sm8850-experimental/README.md).
