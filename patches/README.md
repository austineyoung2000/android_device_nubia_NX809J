# Resurrected Remix 17 — NX809J patch sets

## Active on this branch

- [`a17/`](a17/): shared Android 17 compatibility fixes for RR. Run `bash device/nubia/NX809J/patches/a17/apply-a17-patches.sh` after syncing; inspect all failures before building. Six patch commits target device/qcom/sepolicy, Glimpse, FaceUnlock, SecureElement and NFC, followed by the OTA guard and the NX809J-only, hardware-validated recovery touch calibration. `a17/apply-recovery-touch.sh` can be run independently; the normal A17 patcher invokes it and stops on failure. The old SM8750 alias and platform-family fixes are deliberately skipped because RR already supports canoe / SM8850 in its native namespace.
- [`rr-sm8850-experimental/`](rr-sm8850-experimental/README.md): the native SM8850 V5 display integration. The manifest already pins the reviewed RR-based core/HAL and RR interface revisions. The preflight, vendor module contract and OTA overlay are the supported V5 path; the original publication helper and initial patch series are retained for provenance only.

From the RR source root:

```bash
bash device/nubia/NX809J/patches/rr-sm8850-experimental/check-native-build.sh
bash device/nubia/NX809J/patches/a17/apply-a17-patches.sh
```

Do not reapply already-integrated hardware patches or replace RR frameworks wholesale with historical Evolution X forks. The RR local manifest is [here](../manifest/nx809j-rr17.xml).

## Historical material — not for this RR build

The older LineageOS 23.2 / Android 16 patch sets and early source-display experiments remain as port history. In particular, `apply-patches.sh`, `frameworks_base/`, `vendor_lineage/`, `packages_apps_CarrierConfig/`, `display_sm8850/`, and `display-source-build/` are not the current RR V5 integration procedure. Do not apply them to this branch to build or package an update. The [original historical patch guide](https://github.com/austineyoung2000/android_device_nubia_NX809J/blob/68da55f1bf7ce1c0efd16fedd729542d0395bb26/patches/README.md) is retained in Git history.
