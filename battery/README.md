> Experimental V4 software-only candidate: see [V4-SOFTWARE-AUDIT.md](V4-SOFTWARE-AUDIT.md).
> The following V2/V3 material records the tested baseline, not V4 runtime validation.

# NX809J battery telemetry V2 + charging ownership V3 (source and packaging)

Promoted branch: `nx809j-rr17`. Exact tested source remains on `experimental/nx809j-charging-ownership-v3` at `80049a3e52251ffd5544beab49690a33b3a08028`. The mainline retains that runtime source unchanged; the tested Frameworks and Settings commits have dedicated `nx809j-rr17` refs. Device baseline `ab21fb1570ab124ac77f7d094f237aa89a75937a`;
frameworks/base baseline `06d81008de76e55d50bc4a76416d384b45f7d0c1`,
battery framework commit `24222b068971ceff59145a875d07dfa53c3006b8`. Keep both manifest aliases identical.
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
  High-voltage (>=16 V) 0–3 mA USB input is rejected independently of the
  asynchronous battery proxy; other implausibly small input is rejected against
  a positive battery proxy as before. This is a display-only conservative
  heuristic, not a calibrated measurement. Dumpsys retains raw USB inputs,
  rejection reason, cached HAL inputs and separate sample/HAL receipt ages.
  Neither age makes the reads atomic.
  Existing broadcasts retain their original cadence. While the wired-charging
  lock screen is visible and awake, SystemUI requests a privileged sample at
  five-second intervals (one outstanding request). System server caches for two
  seconds and reads outside its health lock; detach, screen-off, AOD and full
  battery stop UI polling. Dumpsys distinguishes last broadcast from live sample.
  Raw OEM charger type and SOH remain diagnostic. The NX809J health property
  accepts a HAL-supplied 1–100% result only; otherwise it is unavailable. Raw
  9200 is not certified as 92%, and capacity retention is not OEM SOH.
  No broad sysfs read policy or new charging writes.
- A device-local system_ext Lineage AIDL v2 service replaces the discarded
  vendor package and declares org.lineageos.health. It advertises only the
  verified charger-only toggle/bypass, never exposes an invented fast-charge
  switch or ignored threshold nodes. Fresh-install charging control is disabled
  by default (80% remains an opt-in limit); existing explicit user settings are
  preserved. The volatile bypass and limit requests are arbitrated independently;
  a limit wins during grace, and RR only releases a hold it acquired. The corresponding source ODM property direct writer is removed; a retained
  donor ODM may still contain it. Audit actual on-device RC and ownership flags
  before assuming exclusive ownership. No USB suspend or charge tuning writes.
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

## V3 ownership-only packaging correction
- Based on device V2 commit `117d2566d9e883c3ef08e896980e039fe7f55041`; retain
  the exact V2 framework commit. No Android runtime source changes.
- The 120-sample 43–44% trace with the original charger/cable recorded eight
  reported USB voltage collapses (average 11.57 s apart), a full uncommanded
  PD partner detach/re-attach and an ADSP charger identification fault.
  Both hardware charging-enable nodes stayed at 1; the RR service reported
  no limit, bypass, owned hold or grace. This does not establish the initiating fault.
- The on-device ODM still had the legacy persistent charge-separation writer.
  `battery/tools/repack_charge_odm.py` verifies the pinned donor ODM/RC, requires
  the exact previously reviewed source RC, and removes only the four old
  direct write triggers. Verify all file bytes and metadata except that one
  replacement (allow only documented symlink permission normalization).
  This does not alter stock PD/PPS, power limits, thermal policy, ADSP, boot,
  kernel, DLKM, vendor, V5, original RedMagicControl or Settings.
- The signed UPDATE packager must verify the source RC matches target-files,
  the rebuilt ODM metadata receipt, and final signed payload hashes.
  When repackaging an existing V2 build, first verify the old signed V2
  payload against every original partition, then replace only ODM.
- `battery/tools/audit_vendor_charging.py`: compare pinned stock 11.5.9,
  hybrid 11.5.9 and available 11.5.6 vendor contents and charging-related
  properties; hash available local firmware references. No flashing.
- `battery/tools/runtime_firmware_audit.sh`: read-only active slot DSP,
  modem, boot, vendor_boot and DTBO hashes. Compare to exact stock firmware
  references, not just vendor build fingerprints.
- The December 28 V3 runtime capture passed the observed charging stability test (60/60 samples online; 65–68% in 104 seconds at 32°C; no detected reconnect). This is not proof of the initiating fault or maximum stock power. Do not force a higher charging voltage/current
  or change the stock fast-charger feature property based on these diagnostics.
  Avoid repeatedly provoking the unstable high-power mode.

## V2 regression scope
- Based on the exact pre-native-Toolbox device commit `61ccc10431dbe0b0e55485f6edb0bfd3845eec3d`.
- Restore original RedMagicControl; no new Toolbox, Settings entry or root companion.
- Reproduce the false 16.704 V × 3 mA (50,112 µW) display reading with
  negative, zero and weak positive cached battery current. Preserve the raw
  evidence and hide the invalid result rather than inventing adapter power.
- Preserve the stock vendor IHealth service, recovery health, V5 and the
  11.5.9 hybrid. No charge limit, pump, PD/PPS or thermal writes were added.
- Real charging speed, raw electrical units and negotiation transitions still
  require matching stock/ROM captures and a suitable external meter.

## Remaining runtime acceptance (partial charging stability validation)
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
   Charging stability was now observed on signed V3; these remaining tests are not all completed.

Run `battery/tests/runtime-audit.sh` on Android (root recommended for read-only
sysfs access), redirect stdout to a report. The ten samples collect independent
USB input estimates plus the live framework reading, charge control ownership,
and HAL values, with the raw USB pair read only once per sample. Optional
`fast` mode collects 30 samples with one-second sleeps and fewer framework dumps.
Raw arithmetic is never an actual meter reading. Run once with a stock charger at a naturally lower SOC, once
near full, and once with a PC cable. Do not discharge or heat the phone solely
for the test. Recovery: run `sh runtime-audit.sh recovery` via recovery ADB for
raw capacity and Health service information (no partition or settings writes).

Rollback: retain the signed original V3 and V2 UPDATEs, pre-promotion source branch backup and matching recovery path. The exact V3 signed build is the stable candidate, not a guarantee of stock 80 W, recovery battery accuracy or all hardware behavior. Mainline packaging must apply and verify the V3 ODM replacement, not reuse the legacy vendor-only builder. No firmware or V4A driver changes.
