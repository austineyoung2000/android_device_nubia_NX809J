# NX809J dual-vendor hybrid support

Both 11.5.6 MR1 GB and 11.5.9 GB signed hybrid UPDATEs have booted on NX809J with SELinux enforcing and all eight native V5 display modes advertised. The 11.5.9 live vendor readback matches the expected 1387360256-byte hybrid image. The previous 11.5.6 variant remains supported; keep its original donor, delta, verified hybrid and signed OTA separately.

The separate version-specific build helper must validate the pinned stock/delta or exact reconstructed hybrid, eight V5 binary hashes, guarded resolution config and full signed OTA payload. The 11.5.9 matrix extends only the existing ZTE camera and modem AIDL ranges. For the 11.5.9 V3 charging baseline, the existing donor ODM is repacked with exactly the reviewed charging-ownership RC replacement; DLKM and normal boot images are retained. No raw-stock vendor flashing, automatic firmware migration, or Pixel source changes. Old 11.5.6 signed builds remain rollback/reference artifacts; this new charging baseline is validated only with 11.5.9.

Boot verification is not full hardware qualification: charging accuracy, recovery battery reporting and hardware soak remain separate tests. The signed V3 ownership baseline is promoted to the NX809J main source tree following the December 28, 2026 charging regression capture; future builds must use the matching V3 ODM-aware packaging helper. Do not select legacy vendor-only packaging for this source profile. V4A driver substitution remains experimental and is not merged.

## V3 charging validation

The physical-device V3 capture recorded 60/60 online USB and UCSI samples, 65% to 68% in 104 seconds, constant 32°C battery temperature, continuous PD_PPS and no observed detach/reconnect. ZTE ADSP reported 45 W mode; the battery-side reported V×I averaged about 33.5 W. Raw USB current remained near zero and is rejected, so actual adapter wattage and full stock 80 W performance are unverified. The earlier unstable test was at a different state of charge; this is not proof of root cause or full hardware qualification.

Retain the exact previously verified signed V3 UPDATE (SHA-256 `c97c078bca11a8b6f75d63f0942d87ca1fe85745ae257b2a45051f5906a7738f`). The prior V2 and V3 rollback copies, donor boot/recovery path and low-level firmware remain unchanged. Do not migrate firmware or apply the driver experiment as part of this promotion.
