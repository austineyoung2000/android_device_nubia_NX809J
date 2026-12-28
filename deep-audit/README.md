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

## Source-only branch selection

`manifest/rr17-deep-audit.xml` selects experimental device and vendor
plus the pinned experimental framework haptics commit, retaining the existing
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
- Audio: long hotword AudioIn wakelock and periodic software music model
  restarts; distinguish intended Now Playing behavior from duplication.
- DMA-BUF: 61 missing BPF iterator access messages; compare kernel config and
  loaded BPF programs before changing accounting.
- Display: 10 repeated post-blend dither errors; preserve V5 mode/size and
  test feature behavior. Camera extension 14 errors need stock comparison.
- Fingerprint: no framework HAL deaths during audit; ZTE process retained
  the same PID. No speculative fingerprint change.
- Charging: confirmed working V3 baseline, no change.
