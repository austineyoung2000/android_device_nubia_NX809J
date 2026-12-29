# NX809J software-only battery regression V4 (experimental)

Base: device df52a7f640639dcc6b36db46830afa4e3e27f907; frameworks/base
e09844952225001df7891985f57528280722ebce. Keep the exact V5 display and vendor
pins, IronShing prebuilt kernel, ODM V3 ownership correction, firmware,
thermal/BCL policy, charging limits and shared Pixel branches unchanged.

## December 29 findings and scope

- Kernel `power_now`: both ten-sample captures contain an incorrect scale and
  sign, consistent with nW-scale multiplication/32-bit overflow and asynchronous
  reads. E.g. 4.300 V × -0.390 A yields -1.677 W while the kernel reported
  -1682082000; positive 3.676 A at 4.453 V yields +16.369228 W while the kernel
  reported -1624880000. This is not proof of the precise kernel source expression.
  Do not use the node in Android; V2 already avoided it for charging wattage.
  V4 adds a signed, 64-bit, read-only battery estimate to live dumpsys, with no
  assumed dual-cell factor. Third-party apps reading raw kernel sysfs directly
  are outside the userspace fix.
- Freshness: the live USB read was recent but the associated HAL callback was
  tens of seconds old. On privileged demand only, read each battery electrical
  node once outside BatteryService's main lock. Use a fresh valid battery pair
  for USB sanity checking; fall back to a recent HAL proxy (<= 5 s) if denied.
  Preserve callback and sample ages and the existing 2 s cache and 5 s UI
  polling cadence. The kernel/stock HAL's own event cadence is unchanged; no
  fabricated callback, new background poller, or forced broadcasts.
- Health: full charge 6,589,000 uAh / design 7,500,000 uAh = 87.85% retention.
  OEM raw SOH 9200 is a separate value; stock ZTE battery-life config uses
  8000 for its explicit 80% cycle-life parameter, a clue but not certification
  that this sysfs SOH has identical semantics. Expose independent retention in
  basis points and raw SOH on unplugged diagnostics when readable. Keep Android
  HAL-reported valid 1–100% SOH only; do not substitute capacity retention or
  infer 92% as authoritative. Compare with original stock UI and matching gauge
  inputs before interpreting OEM SOH.
- CAS: both captures lack /sys/class/power_supply/cas, and the kernel records
  `charger_policy_disable_cas(): Failed to disable cas rc=-22` after control
  logs showing charging_enabled=1 and battery_charging_enabled=1. These are
  kernel policy messages, not evidence that the NX809J Lineage service calls
  CAS. The existing software-only, verified charger-only backend already uses
  /sys/class/qcom-battery/battery_charging_enabled, distinguishes ownership, and
  never writes CAS. Preserve that backend. Added read-only CAS capability and
  policy audit; do not emulate a power supply, suppress errors, write USB
  suspend, or change safety/charging constraints. Cannot register a missing
  kernel power_supply in userspace; compare the same stock kernel/firmware to
  determine whether this is expected. CAS itself is not fixed.
- Recovery: existing RR recovery screen monitor explicitly substitutes 100
  on failed getProperty and only retries initialization at first call. Device
  tree already includes recovery Health HAL and battery modules. NX809J-only
  recovery UI patch instead reads the existing stock battery capacity/status
  every 5 seconds (outside UI lock), accepts 0..100, and displays --% on failed
  or invalid reads rather than false 100. It never writes a charger control.
  This is a UI reporting correction, not a repair of missing kernel sensors.
  Existing OTA installation battery guard, recovery touch, slots and USB remain
  unchanged. The separate OTA library still has its upstream default; do not
  consider this change a certification of that guard.
  For a source build apply via patches/a17/apply-a17-patches.sh (or
  apply-recovery-battery.sh after other recovery patches). Do not use on a
  non-NX809J workspace.

## Acceptance

Host JVM regression fixtures exercise signed power, overflow, freshness,
unplugged/denied reads, separate SOH/retention and existing USB heuristics.
Existing charge-ownership tests remain unchanged. Recovery diff must apply
cleanly to RR recovery alongside existing touch/OTA guard patches; full
Android compilation, signing, boot and physical measurements remain pending.

Run battery/tests/runtime-audit.sh once unplugged and once plugged in at a
naturally lower SOC when convenient. Compare liveBatterySignedUw,
capacityRetentionBp, sohRaw, USB input and sample/hal ages; unknown values are
not passes. Confirm normal charging and V5 resolution/color behavior.
No forced charging or deliberate heating. In recovery use adb shell to read
/sys/class/power_supply/battery/{capacity,status}, wait for the normal update
interval, and compare UI with raw capacity. If missing, expect --%, collect the
recovery readiness report and retain the known-good signed recovery. Compare
with actual stock behavior; no kernel replacement required for this candidate.
