# NX809J rr17-deep-audit

Isolated experimental stability work, based on device
`121dd80a606016938c527782e3ad6844ec6530cf` and vendor
`2e46a4632b31430f2763c354c982cdb55b56655e` from `nx809j-rr17`.
The main branch and its standard build manifest remain untouched.

## Candidate 1: Qualcomm QAPE service

The Dec 28 2026 audit observed **147** live `vendor.qsap.qapeservice`
SIGSYS exits, a median restart interval of about 5 seconds, and 147
explicit libminijail `blocked syscall: lseek` messages. Other service
policies already contain this syscall rule. The vendor branch adds only
`lseek: 1` to the QAPE service's private policy, not to a shared policy.
Seccomp and SELinux stay enabled. The cause of the denied call is observed;
stock runtime behavior and physical-device correction still need verification.

The 11.5.9 V5 builder consumes a **pinned prebuilt hybrid vendor**, so a
source-only policy edit would not reach the phone. The new
`repack_qape_vendor.py` prepares a separate candidate using both exact pinned
images. It requires byte-identical stock/hybrid QAPE policy, executable and
init file, rejects an existing/restricted lseek rule and unknown policy syntax,
and only appends the one rule to the hybrid's policy. It verifies every
entry's contents and metadata after EROFS reconstruction (same documented
symlink-mode normalization as V5/ODM V3), all eight V5 binaries and the
guarded resolution XML, the original partition extent and UUID, and the
untouched input hashes. It writes a new image and receipt, never overwrites
an existing image, and never flashes, signs or changes a device.

## Candidate 2: predefined haptics compatibility

The Dec 28 audit recorded 103 failed predefined vibrator requests:
95 CLICK (0), 7 TICK (2), and 1 HEAVY_CLICK (5). The QTI vibrator HAL
reported ENOENT opening `/sys/class/leds/zte_vibrator/effect_id` and returned
EX_SERVICE_SPECIFIC. This is distinct from the working charging stack.
The existing trigger map uses plain timed pulses instead of predefined effects.

The framework candidate (one commit atop NX809J's framework mainline)
removes only these three IDs from the donor HAL's known supported-effect list
and returns unsupported for direct calls with those IDs. Its device overlay
defaults off in Frameworks and is enabled only here, additionally gated on
Build.DEVICE NX809J/canoe. Both legacy and modern HAL paths use the existing
Android fallback behavior, **only when the caller permits it**. No new pulse
patterns, forced vibrations, sysfs writes, HAL blob edits, kernel changes,
or other vibrator capability changes. If the HAL reported unknown effect
support, retain that status. Disable the opt-in if a future driver restores
the actual predefined-effect interface.

The helper passed a 70-assertion Java host fixture using API stubs.
Android regression tests are included; run in a complete RR build tree:

```bash
atest FrameworksVibratorServicesTests:Nx809jHapticsCompatTest
atest FrameworksVibratorServicesTests:PrebakedFallbackAdapterTest
```

The real Android build and a device boot are still required. After boot,
exercise ordinary keyboard/UI clicks, ticks and long-press haptics with user
haptic settings enabled; confirm physical timed feedback and no new
effect_id/perform-related errors for the three IDs. Check existing trigger
bridge haptics separately. The physical actuator and stock waveform parity
are not yet verified; this is not a native driver repair.

## Candidate 3: RedMagicControl RGB property bridge

The follow-up runtime sample shows that all three LED zone properties change from
breathing green to constant green, `lights_quiet=0`, the original ODM V3 RC SHA256
is unchanged, both services run, and all 15 fan-rail samples stay at 0.
The AW22xxx driver exists; its `effect` and `cfg` nodes are system-owned 0664.
This rules out a missing LED device and a DND gate as the immediate explanation.

The source policy labels all RedMagic settings `system_internal_prop`, but the
existing ODM init actions run in `vendor_init`. Android init checks whether
vendor_init can read actionable property triggers (when the compatibility flag
is enabled) and expands their property arguments in the vendor subcontext.
Internal properties are inaccessible to non-coredomain readers. This is a
source-level contract mismatch consistent with the observed non-execution;
the original boot-time rejection log was not captured.

Expose **only the seven exact existing RGB action keys** as a system-restricted
property type. Grant vendor_init read access, not setter access; retain the
existing app, hwcontrol and system_server writers. The existing ODM action
code and fan/charging/trigger/battery property types and rules are unchanged.
No new sysfs permissions, direct root app, or hardware controls added. The
ODM RC hash and vendor/display/framework pins remain unchanged.

The separate Qualcomm Lights HAL failure targets the existing `rgb` attribute
(root:root 0644), whereas the HAL runs as system:system. This candidate targets
the built-in app only; see candidate 4 for the separate stock ownership fix.

After a full Android policy build, signed experimental update and boot:
verify the seven keys carry the new type (`getprop -Z KEY`), with SELinux
enforcing; repeat the RGB test, confirm physical light and correct DND restore;
verify the fan rail transitions appropriately, including all effects off and
auto fan transitions, and confirm V3 charging/cooling remain working. The
original actions deliberately raise the shared rail; idle power must be tested
before merging. Static tests do not prove a policy build or device fix.

## Candidate 4: stock Lights HAL DAC ownership

The follow-up log shows the `rgb` attribute is present at root:root 0644,
whereas the vendor Lights HAL runs as system:system (PID 1822 during the
audit). The open failures are consistent with DAC write denial, not a
missing sysfs endpoint. The stock-derived vendor repository's
`proprietary/vendor/etc/init/hw/init.vendor.rc` has an explicit
post-fs-data chown to system:system and chmod 0666 for this exact node.
Its shipped source policy maps the device node to `sysfs_multicolor_led`,
grants the `hal_light` attribute read/write/open on that type, and includes
`hal_light_default` in that attribute. No matching ownership setup exists
in RR's `rootdir/etc/init.NX809J.rc`: it sets up effect/cfg only.
These are source comparisons; the exact locally reconstructed 11.5.9
stock image and a live syscall errno trace are not available here.

Restore only the `rgb` attribute's system:system ownership and 0664 mode,
matching the existing RR effect/cfg mode (no world write, narrower than
the stock-derived 0666). Add a system_ext init fragment, running in the
init domain at post-fs-data and retrying once at boot. It only changes DAC
metadata; no LED values are written, no fan or pump is enabled, and no
SELinux rule, HAL binary, vendor image, ODM V3 RC or framework pin changes.
Placing it in the rebuilt system_ext makes it survive the hybrid V5/ODM V3
packaging strategy. Verify the fragment in the signed target-files and
final packed system_ext before flashing. Static guardrail tests are not
a full Android build or live permission test.

The permission candidate is deliberately a separate commit from the RGB
property bridge, so it can be dropped independently if enabling the stock
Lights HAL competes with RedMagicControl. Before merging, test normal light
events (screen lock/unlock and notifications) with the original lighting
app enabled/disabled, check for new HAL failures and unintended black/white
overwrites of the selected logo/shoulder/fan effects, DND behavior and idle
power. The observed HAL requests were black/white, not the selected green
zone commands. If arbitration fails, do not compensate by granting wider
permissions or forcing raw writes; retain the previous candidate while
investigating stock light IDs and driver semantics.

## Candidate 5: DSP-first Now Playing and safe fallback

The Dec 28 audit contains 25 software music triggers, each almost exactly
30 seconds apart (roughly 12 minutes). The 25 corresponding QTI HOTWORD_RECORD
sessions each lasted a median of 8.03 seconds before standby/shutdown. Android
System Intelligence owns these short captures; its unload/reload and duplicate
stats messages are model lifecycle activity, not service process crashes.
The audio HAL and audioserver retained their PIDs and there is no observed
audio-server death in this sample.

There is a **separate** AudioIn wakelock attributed to the Google Assistant
isolated process (UID 99006), held 13 minutes 21 seconds at the final snapshot.
This is not the shorter Now Playing recording. Do not force-release that
wakelock, disable voice activation, or change AudioFlinger routing without
evidence of a genuine leak versus the user's active assistant settings.

The NX809J overlay did not enable `config_backgroundMusicRecognitionUsesQcAcd`
(default false). All nine stock-derived Canoe PAL resource-manager variants
declare ACD enabled, the exact QC ACD vendor UUID
`4e93281b-296e-4d73-9833-2710c3c7c1db`, and `music.eai` with context
`0x08001336`; the vendor source includes the model. The audit confirms a
registered AIDL sound-trigger service, but does not establish that ACD works
on the actual hybrid 11.5.9 vendor and current DSP firmware. It is an
experimental opt-in to RR's existing Qualcomm detector, not a new DSP blob.

The framework policy is gated on the explicit ACD overlay and NX809J/canoe
identity. On this device, the existing Now Playing setting and battery-saver
gate remain in force; the native detector is requested only with a started
music recognition. If the DSP is unavailable, retain screen-on timer fallback
but cap its frequency at one scan per 60 seconds (or a longer configured
interval), and suspend blind polling when noninteractive. Re-arm on screen-on,
and re-check the gate at dispatch and forced recognition. Stop retrying the
detector for the rest of the boot after the first observed active HAL death,
instead of the normal three-death limit. DSP event-driven detection may still
work with screen off; if it fails, software-only screen-off Now Playing is
deliberately unavailable. Other devices, ordinary audio and non-music
sound-trigger models retain their existing behavior.

No vendor audio, calibration, routing, kernel, firmware, V5 binaries, or
charging changes. In particular, the audit's CFCM.so.1 and SAPlusCmnModule.so.1
early path-probe ENOENT messages are followed by successful opens in
`/vendor/dsp/adsp`, so do not add duplicate DSP libraries or path shims.
ACDB calibration and a single EC-reference error need stock comparison;
do not edit calibration based only on this capture.

The exact pure-Java helper passed 48 host assertions. Android tests included:
`atest FrameworksVoiceInteractionTests:Nx809jMusicPolicyTest`.
A full Android build and a signed experimental boot are still required.

Acceptance: verify the stock ACD model exists on-device, confirm
`QcMusicDetector: Listening for music on the DSP` and genuine music events,
observe 10 minutes of quiet screen-on/off idle without the old periodic
HOTWORD_RECORD starts, and test recognition with external music. Check
Now Playing off, battery saver, Assistant voice activation/typing, calls,
Bluetooth, speakers, mic recording and audio HAL PID stability. If the
detector fails, verify the bounded screen-on-only fallback and no HAL crash
loop. Separately measure the Assistant-attributed wake lock (with Assistant
settings noted) before deciding on further changes. Do not treat a lack of
error messages alone as proof of lower battery consumption.

## Source-only branch selection

`manifest/rr17-deep-audit.xml` selects experimental device and vendor
plus the pinned experimental framework haptics and DSP commits, retaining the existing
kernel, Settings and native V5 pins.
The unchanged standard manifest aliases still select mainline. Only install
one manifest, and **do not run the mainline V3 helper** on this experimental
source selection. That helper deliberately rejects different vendor pins.
No boot, firmware, ODM V3, kernel module, battery telemetry, Pixel, or PR
branch changes are made here.

## Offline experimental image creation

Once the original stock 11.5.9 vendor and pinned existing 11.5.9 V5 hybrid
are available on the build host, use exact paths and a new destination:

```bash
sudo python3 -I device/nubia/NX809J/deep-audit/repack_qape_vendor.py \
  --stock /absolute/path/to/verified-stock-11.5.9-vendor.img \
  --hybrid /absolute/path/to/verified-11.5.9-V5-hybrid-vendor.img \
  --bin "$PWD/out/host/linux-x86/bin" \
  --output /absolute/path/to/new-qape-vendor.img \
  --report /absolute/path/to/new-qape-vendor.json
```

The expected stock SHA256 is
`f3429fea93381b5cf09d97b0e3682aed3f4b999203e5315baf7cac5900509013`;
the V5 hybrid SHA256 is
`bc9afa4c5f3fdb22b9ed84c5db2030a2f59f1fb1da83eeb037de9cbbc554c164`.

Do not flash either raw image. Before producing a test UPDATE, integrate the
verified candidate hash and receipt in the branch-specific signed OTA builder,
independently compare candidate entries against the existing hybrid, and
retain full VINTF, V5, ODM V3, donor partition and signed payload verification.
Keep the existing signed V3 rollback. No candidate digest is guessed here;
real image reconstruction requires Austin's locally held inputs.

Run host-only fixtures:

```bash
python3 -B -m unittest discover -s device/nubia/NX809J/deep-audit/tests -v
```

For a later booted candidate, copy `runtime-check.sh` to the phone's Download
directory and run `su -c 'sh /sdcard/Download/runtime-check.sh'` from Termux.
It samples the QAPE PID/state for a minute and captures relevant log evidence.
Acceptance: QAPE stays running with the same PID, no new SIGSYS or blocked
lseek, and no loss of normal performance features during an extended soak.

## Remaining audit queue (not patched)

- Qualcomm Lights HAL RGB: DAC candidate prepared; physical ownership and
  arbitration with RedMagicControl require device validation.
- Audio: DSP-first candidate prepared. Investigate the separate Assistant
  AudioIn wakelock and calibration/echo-reference warnings with stock evidence.
- DMA-BUF: 61 missing BPF iterator access messages; compare kernel config and
  loaded BPF programs before changing accounting.
- Display: 10 repeated post-blend dither errors; preserve V5 mode/size and
  test feature behavior. Camera extension 14 errors need stock comparison.
- Fingerprint: no framework HAL deaths during audit; ZTE process retained
  the same PID. No speculative fingerprint change.
- Charging: confirmed working V3 baseline, no change.

## Candidate 6: restore manual and charging cooling through existing ODM

The Dec 28 14:51 runtime capture from the booted deep-audit build shows
manual fan level 3 and auto=0, but all ten hardware samples report
fan_enable=1 (the working RGB rail), fan_speed_level=0. Pump state is
persist.sys.cooling.level=2 and all ten physical enable samples are 0.
The two properties carry rm_hw_prop; chargecool.active and chargecool.fan
carry rm_ctrl_prop. Actionable property enforcement is enabled. The running
ODM RC hash is the exact V3 hash
753068a1f101489d27cd8a59a0f3dfacdb5fb17eaf334e07fbedcb9476dab4b9.
This reproduces the system-internal property contract mismatch previously
found for RGB, plus an independent UI error: the original app's Settings
spinner offered pump levels 2/3 although the existing ODM implements only
0/1, exactly like the QS tile. No evidence here of a failed physical motor.

Map the two exact existing manual level keys to a dedicated system-restricted
property type, vendor-readable not vendor-writable. Keep the existing rm_hw_prop
internal declaration unchanged, preserve system-side writers and auto-fan curve.
Separate only the two existing charge cooling ODM action keys from internal
rm_ctrl_prop into a system-restricted property type. Give vendor_init read,
system_app write, hwcontrol read; the charge toggle, current threshold,
battery controller properties, RGB bridge and unrelated settings stay as-is.
No new raw hardware access or ODM actions, no changes to kernel, V5, donor,
battery telemetry, charging enable/voltage/current or thermal thresholds.
The original app's pump spinner becomes Off/On. The existing spinner clamps
legacy 2/3 selections when the panel opens; explicitly select Off then On to
apply the valid request. No new app-startup migration. Clear a stale persisted
charge cooling request on a fresh app instance when inactive/low current
and not holding, without changing the existing 120s release hysteresis.

Five static tests verify the revised candidate. Earlier host trials verified
the stale-request handling and on/off limits; real Android sepolicy compilation and physical operation remain
untested. Test with charger unplugged: manual fan 0,1,3,5 and fan_speed_count;
pump off/on and enable, then restore prior preference, test auto and idle,
RGB/DND, charge cooling toggle and fixed/auto behavior independently while
charging normally. Check thermal behavior; don't stress/fast-charge a phone
without working cooling. Verify the unchanged V3 ODM hash and V5 pins.

### DMA-BUF follow-up (diagnosis, no patch)

The 14:51 capture has dmabufIter.bpf installed, but no /sys/fs/bpf/dmabuf
directory and no dmabuf-iterator name in the filtered kallsyms output. BPF,
BTF, DMA-BUF sysfs stats are enabled; /sys/kernel/dmabuf/buffers exists.
dumpsys reports total DMA-BUF 462356 KiB, GPU 512320 KiB, normal RAM.
The earlier 12-minute capture showed DMA-BUF, imported gralloc and GPU
memory all declining, not a demonstrated growing leak. The missing BPF
enumerator is an accounting/observability problem; distinguish absent
kernel iterator target from boot loader/feature flag before patching.
Preserve stock-derived kernel and native V5 allocation. Do not create
fake pinned programs, change memory limits or disable security to hide it.

The maintainer has deferred graphics/DMA-BUF changes until a concrete
allocation, rendering or memory issue is reproduced. The LineageOS
system/bpf loader additionally gates dmabufIter on the
load_dmabuf_iterator feature flag, so an absent pin alone is not proof
that the kernel lacks the target. No BPF, graphics or kernel patch in
this cooling candidate.


## Candidate 7: exact micropump policy isolation (11.5.9 vendor)

The 2026-12-28 post-flash test recorded six failed vendor_init open/write
attempts on `/proc/driver/micropump/{enable,freq,speed}`; manual control
properties and all six fan levels were working. A subsequent live enforcing
policy dump confirmed root vendor_init, all three exact genfs labels in the
11.5.9 vendor CIL, and a newline-only ODM policy. The old
`proc_ztelcd_set` type is also shared by unrelated LCD/HBM/HDR/FPS controls.
The deployed vendor CIL SHA256 is
`b16d53fdadbff75b68c993702fa5c1d8b22f95cab28b89d4cb9696bf2166d5c9`,
not the older vendor tree reference CIL. Do not grant vendor_init write
access to that entire old type.

`pump_policy.py` changes only the three exact pump genfs labels to
`vendor_proc_nx809j_micropump`. It duplicates their existing stock
attribute membership and seven explicit access rules, keeping all LCD
labels/rules intact, and adds just vendor_init file getattr/open/write
on the pump type. The other pump entries, generic proc, fan sysfs,
stock app permissions, charging policy and ODM V3 actions stay untouched.
The existing pump drive values and manual/charge-cooling arbitration are
not changed. No root service, module, permissive domain, or new setting.

The actual signed OTA uses a prebuilt 11.5.9 vendor, so compile-time source
policy alone is insufficient. `repack_pump_vendor.py` is the offline
packaging entry point **after** the verified QAPE and display ABI vendor
stages and after ODM V3 has been applied. It requires the original exact
stock vendor, byte-identical/pinned vendor CIL from the source image,
the source image hash, and the final packed split-policy directories.
It refuses precompiled vendor/ODM policy, changed labels, extra stock
rules and references in other split-policy components. It compiles both
the original and candidate split policies using the Android init policy
version and arguments; libsepol must confirm the vendor_init denial in the
baseline, the exact narrow new access, and unchanged existing LCD, fan,
generic proc and stock pump access for seven relevant domains. If the
baseline passes strict neverallow checks, the candidate must pass them too;
otherwise the baseline failure is explicitly recorded, not certified.
It then reconstructs a separate vendor image, verifies every entry and
metadata, retains all eight V5 binaries including the current ABI candidate,
and rechecks ODM RC hash and both input images. The output receipt is
required before OTA signing. The builder must additionally validate the
packed image against this receipt and the previous V5/QAPE receipts.

Run host regression tests with:

```bash
python3 -m unittest discover -s device/nubia/NX809J/deep-audit/tests -p 'test_pump_policy.py' -v
```

The exact live CIL excerpt passed the transformation audit; the complete
final split-policy compilation and physical pump verification are required
on the actual build. Keep SELinux enforcing. After flash, verify all three
new labels, compare manual Off/On and charging automatic cooling readbacks,
check fan levels 0..5, fast charging, and V5 display profiles/refresh rate.
Keep the previous signed experimental OTA as rollback. No OTA or runtime
success is claimed merely by this commit.


### Host tool correction

The first full pump build compiled and correctly packaged the QAPE, display ABI
and ODM V3 intermediates, but Linux Mint's distribution libsepol rejected the
Android compiler's baseline binary policy (invalid AVTAB). This is a host
verification compatibility failure, not a device policy compilation failure.
The verifier now requires the Android host libsepol.so from the same RR source
checkout, records its hash, and uses it for both original and candidate AV
queries. No policy transform or access checks are weakened. Build only
`out/host/linux-x86/lib64/libsepol.so` if missing, then resume packaging the
previous completed staging kit with its matching target-files. This correction
changes packaging/test documentation only, not any Android-built component.
