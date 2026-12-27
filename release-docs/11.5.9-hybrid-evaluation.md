# NX809J 11.5.9 Global hybrid evaluation — experimental

## Preserved 11.5.6 baseline

On 2026-12-27 the maintainer reported that the signed 11.5.6 hybrid UPDATE booted on NX809J (canoe), active slot A, Android boot_completed=1, RR 20261227, SELinux Enforcing, battery level 100% and all eight physical display modes advertised (1216x2688 and 1064x2352 at 60/90/120/144 Hz). Keep/revert, charging accuracy, full hardware soak and the live vendor readback are still pending for this particular build.

The generated OTA partition contract records vendor size 1369305088 bytes, SHA-256 cbffe84c5e349c48dcec5d2ccb2c93de217bf368fbb722f0fd5b9ce8afcd3016. This is the expected runtime image, not yet a verified readback. The stock 11.5.6 input is cfa2b38c8a330f2b2fd06ad550d6eb61191c13c55503e825c89287bc09eab5fa. Keep the 11.5.6 stock input, RR donor, delta, hybrid output and signed OTA independently.

Exact build source pins:
- Device: ab21fb1570ab124ac77f7d094f237aa89a75937a
- Vendor: 2bfeeb3fa255730175ec9f1276148b6cda187cc1
- Frameworks: 06d81008de76e55d50bc4a76416d384b45f7d0c1
- Settings: 379d714d2be631cdbdb755b85d2f83481559dcf5
- SM8850 display core: cd41ca0ccf7e562901193bcd2adaadfa43fb8e50
- SM8850 display HAL: 5d4394810ea68c75cbe29b29f8f79b80f036e87a
- SM8850 display interface: 70a4f1221f36758cb22595470571fcee5b976561
- Kernel: 95442962661f862822e0053b7c7d277db9b5431f

## 11.5.9 admission gate

No 11.5.9 hash, UUID, AVB or file inventory is assumed. Extract a fresh vendor_a from the maintainer's Global firmware image, verify its filesystem and AVB metadata, compare binary ABI/dependency closures, VINTF and SELinux/labels, init services, firmware mount contracts and the eight V5 replacement prerequisites against the working baseline. Preserve the guarded resolution configuration and verify actual modes on hardware. Create a separate pinned delta and recipe only after these checks. Keep the original donor boot, ODM and DLKM unless evidence calls for a separately reviewed change. No forced permissive policy, no Pixel or V5 source changes, no automatic rollout.

Store 11.5.9 stock, delta and hybrid in version-specific directories under Vendor; finished RR packages remain under RR/Experimental. 11.5.6 remains the default; this branch is not yet an 11.5.9 build target. No flash is authorized by this document.
