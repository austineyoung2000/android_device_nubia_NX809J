# NX809J dual-vendor hybrid support

Both 11.5.6 MR1 GB and 11.5.9 GB signed hybrid UPDATEs have booted on NX809J with SELinux enforcing and all eight native V5 display modes advertised. The 11.5.9 live vendor readback matches the expected 1387360256-byte hybrid image. The previous 11.5.6 variant remains supported; keep its original donor, delta, verified hybrid and signed OTA separately.

The separate version-specific build helper must validate the pinned stock/delta or exact reconstructed hybrid, eight V5 binary hashes, guarded resolution config and full signed OTA payload. The 11.5.9 matrix extends only the existing ZTE camera and modem AIDL ranges. Old ODM, DLKM and normal boot images are retained. No raw-stock vendor flashing, automatic release promotion, or Pixel source changes.

Boot verification is not full hardware qualification: charging accuracy, recovery battery reporting and hardware soak remain separate tests. Battery parity changes belong on the experimental device and framework branches until independently validated.
