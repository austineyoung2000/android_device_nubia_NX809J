# NX809J experimental battery parity (source only)

Branch: `experimental/nx809j-battery-parity`. Device baseline `ab21fb1570ab124ac77f7d094f237aa89a75937a`;
frameworks/base baseline `06d81008de76e55d50bc4a76416d384b45f7d0c1`,
battery framework commit `54d472578f845a328a11ee73d1d914fb7cdeeb66`. Keep both manifest aliases identical.
This overlay is NX809J-only. Replace the existing NX809J local-manifest copy
(do not install a second overlay). Do not install this branch in a Pixel workspace.

## Scope
- Stock Qualcomm/ZTE IHealth/default stays on vendor. No kernel, ADSP,
  charger policy, thermal curve, PD/PPS, power limit or V5 source changes.
- Framework preserves HAL maximum µA/µV and labels their product as a negotiated
  maximum. Keyguard detailed values use the separate validated USB input estimate
  or omit the value when unavailable. It never substitutes the battery-side
  proxy for input; no automatic 2S factor, no 80 W label from OEM code 7.
- 64-bit products replace use of overflowed power_now in the NX809J path.
  Battery proxy uses mV * µA / 1000, USB estimate uses µV * µA / 1000000.
  Zero/implausibly small high-voltage USB input is rejected against the positive
  battery proxy. This is a conservative heuristic, not a calibrated measurement.
  No periodic framework polling; values are taken on existing battery broadcasts.
  Raw OEM charger type and SOH are exposed in last-broadcast dumpsys battery and
  hidden intent extras when readable; unknown remains -1. Do not interpret raw
  9200 as a certified 92% without stock confirmation. No broad sysfs read policy.
- A device-local system_ext Lineage AIDL v2 service replaces the discarded
  vendor package and declares org.lineageos.health. It advertises only the
  verified charger-only toggle/bypass, never exposes an invented fast-charge
  switch or ignored threshold nodes. Fresh-install charging control is disabled
  by default (80% remains an opt-in limit); existing explicit user settings are
  preserved. The volatile bypass and limit requests are arbitrated independently;
  a limit wins during grace, and RR only releases a hold it acquired. The old
  ODM property direct writer is removed. No USB suspend or charge tuning writes.
- Recovery-only AOSP Health AIDL service uses the existing stock kernel modules;
  eight omitted battery modules are restored to the recovery-only list. Normal
  ramdisk/boot module list remains unchanged.

## Static and small host checks
- Recovery modules are present in the donor vendor ramdisk and all declared
  dependencies precede their consumers in the recovery list.
- `tests/ChargePolicyTest.cpp`: no stock-owned hold release; limit/bypass
  combination; grace/replug ownership.
- `tests/Nx809jBatteryTelemetryTest.java`: sanitized observed examples,
  zero/3mA input, positive live 9V input, overflow-safe products, unplugged,
  denied/unavailable data. Host checks only; no Android build or flash performed.
- Verify V5 vendor, core, HAL, interface, Settings and kernel revisions remain
  identical to the baseline manifest. The only changed project selections are
  the NX809J device branch and framework pin.

## Runtime acceptance (not yet tested)
1. Confirm SELinux enforcing, normal boot, V5 display and device UI unchanged.
2. Check `service list | grep -E "lineagehealth|vendor.lineage.health|android.hardware.health"`;
   `dumpsys lineagehealth`; `dumpsys vendor.lineage.health.IChargingControl/default`.
   Confirm system_ext binary, VINTF declaration and successful node relabel,
   no new AVC denials. Check Settings charge control off for clean installs.
3. With the stock adapter, check `dumpsys battery` and raw power_supply; keyguard
   max label separate from input. If OEM sysfs reads are denied, leave unknown;
   do not add broad read rules. Compare actual input with a compatible USB meter
   and stock firmware before claiming 80 W or a 2S/current mapping.
4. Test manual bypass, replug, charge limit hold/release, both on together,
   firmware re-enable, low-battery auto-off, screen-off timer and service
   restart. Verify no new input-suspend writes and no changes to thermal safety.
   Opt-in limit must never release a pre-existing stock-owned disable.
5. Boot recovery, verify battery value against Android and
   `/sys/class/power_supply/battery/capacity`, verify recovery touch, USB and
   fastbootd. Generic AIDL service must start with stock battery sysfs available.
   If recovery fails, restore the previously validated recovery/boot chain.
6. Validate real charging power at naturally lower battery levels during
   ordinary use, plus wireless charging and reverse charging; no forced limits.
   No runtime result has been claimed by these source-only changes.

Rollback: use the unchanged original NX809J manifest/branch, matching original
recovery image and signed working build. No force push or production promotion.
