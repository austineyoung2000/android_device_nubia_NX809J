# NX809J / RR17 RedMagicControl parity candidate

Experimental only. Two Settings cards; original IronShing RedMagicControl and the independent
root Toolbox remain installed independently. No change to production RR, Pixel, native V5 repos,
thermal limits, battery V4 ownership or the original V3 ODM input. No ROM build or flash performed
for this commit; Android compilation, split CIL compilation and physical tests are mandatory.

## Build and pack gate

Use ONE manifest alias from this branch; it pins the RR-based framework and dual-card Settings
commits. Source-build gameperfd, hwcontrol, RedMagicControl, Settings and SystemUI. Use the existing
11.5.9 V5/QAPE/pump packing sequence with the original hwlevels/redmagic_hw_arm.rc (V3 SHA256
753068a1f101489d27cd8a59a0f3dfacdb5fb17eaf334e07fbedcb9476dab4b9). Keep the exact V3 input
and final pump-policy vendor derivative for rollback. Do not use the default release signer
without integrating the final parity repack stage.

Immediately after the existing pump vendor stage, BEFORE signing/AVB, pass the final hybrid and
unmodified V3 ODM, their reviewed sha256 values, the ARM64 gameperfd from the new build, and the
actual staged system, system_ext, product partition etc/selinux directories to:

```bash
sudo python3 device/nubia/NX809J/deep-audit/parity/repack.py \
  --vendor /path/to/final-pump-vendor.img --vendor-sha REVIEWED_SHA256 \
  --odm /path/to/odm-v3.img --odm-sha REVIEWED_SHA256 \
  --gameperfd out/target/product/NX809J/vendor/bin/gameperfd --gameperfd-sha REVIEWED_SHA256 \
  --bin out/host/linux-x86/bin \
  --system-policy /path/to/system/etc/selinux \
  --system-ext-policy /path/to/system_ext/etc/selinux \
  --product-policy /path/to/product/etc/selinux \
  --vendor-output /path/to/vendor-parity.img --odm-output /path/to/odm-parity.img \
  --receipt /path/to/parity-receipt.json
```

Substitute real reviewed paths/hashes; no automatic acceptance of unknown images. Existing V5 and
QAPE metadata are checked and all original files compared. Only gameperfd/rc, vendor file contexts
and narrow gameperfd CIL are added; only the ODM control RC is replaced. It refuses to overwrite
inputs; preserves extents, UUIDs and metadata. It refuses to silently waive strict SELinux
compilation. If the *existing* baseline already fails strict compilation, review the reported
diagnostic separately before choosing the explicit compatibility switch; that is not a strict
policy certification. Runtime split-policy compilation is required in all cases. No permissive
domain, global policy relaxation, new vendor property writer or thermal/charging override.

Use the new candidate images in the actual packager's target-files before AVB/payload signing.
Check extracted signed payload vendor and ODM contents (daemon hash, init RC, SELinux CIL and
parity RC, V5 binaries, QAPE and pump overlay). If signing does not retain these, STOP. The
existing signer lives outside this tree; it has NOT been edited or run.

## Runtime acceptance matrix (do not use setprop or direct node writes)

Use UI, sample the read-only report before/during/after each action and restore the UI option.
Game mode is the actual GameManager performance selection; shoulder triggers arm in every
GameSpace foreground session. A listed app that GameManager classifies as unsupported does not
receive a speculative perf boost. Only one system-side owner publishes effective cooling;
independent rooted Toolbox direct writes can still compete and require real coexistence testing.

| Option group | Required observation |
| --- | --- |
| Settings cards | Open each card, both activities load; no package replacement, animation regression or crash. |
| Manual fan, Off/Auto/1–5; QS tile | Saved preference stable; effective fan and RPM correspond; automatic curve 40/46/54/62/70 C unchanged. |
| Pump Off/On; QS tile | Effective request, enable/freq4/speed90; actual physical circulation independently verified. |
| Charge cooling fixed and Auto | Charge request engages at existing threshold; no charging-enable writer; manual settings retained; release with cable removal. |
| Game cooling Off/Auto/1–5 | No stale user preference; superposition with charge/manual; original 39 C/default 120s cooldown (configured values respected). |
| CPU performance/standard | Game mode and gameperfd PID; CPU floor only in Performance, releases on exit or within finite lease after daemon death. |
| GPU profiles | Balanced -1 / 902 / 1050 / 1200 MHz; reset on exit; thermal protection remains. |
| Touch sampling | Gear choices 1–4 while performance active, idle gear1/play_game0 after exit; explicit Off restores idle. |
| Both triggers and mappings, haptic buzz, edge rejection | Toggle left/right independently, SAR mode1 only while listed game in foreground, mode3 at home; actual key/touch mappings and gesture behavior. |
| DT2W and fingerprint wake | Disable means node0; enabled re-arm pulses while asleep; actual wake/unlock, no stray taps. Screen-on baseline alone isn't proof. |
| Logo, shoulder, fan LEDs; fan-follow; DND | Independent zones/stored color/effect, quiet/restore, fan off with lighting, no Toolbox races. |
| Magic Slider / audio / notification lights | Each action including screen off; haptic/loudness/volume/DSP/notification behavior checked physically. |
| Charge separation | Manual/tile and game mode; fast charge/limit owner stays unchanged, no override by cooling. |
| Camera gesture | Chosen installed camera receives the correct secure/nonsecure camera intent; missing app falls back. |
| Battery stats | 1/6/off with offline sleep opt-in; switch back after Off without reboot, no history loss beyond selected cadence. |
| Logs | Capture from unlocked power menu; switch hides item, receiver remains permission protected. |
| Display | High/Max, 144Hz, AOD, anti-flicker, external display, UDC, no V5 HAL change. |
| Additional RMC features | Home clock statusbar/lockscreen, privacy guard, screenshot options, GPP, external display, VoIP recording, OTP, centered notifications, desktop mode, add-ons, RKP, power-off alarm and all other controls are **not certified** by this pass. They require independent software/hardware tests; do not advertise them as fixed. |

Network IRQ/RPS affinity was intentionally not re-enabled: original daemon wrote blanket
restore masks and required unrelated privileges. GamePerfWifi remains the existing Wi-Fi lock.
CPU boost keeps the previously validated default frequencies; raw debug GPU override no longer
competes with the explicit GPU profile. Keep RR's privacy and secure-content policy in place.
Do not deploy unverified GPP/graphics ABI hooks on the tested native V5 stack.

## Source verification performed

23 original deep-audit unit tests, seven new parity unit tests, and the C++ host cooling
arbitration test passed. These are not Android build, CIL compile, physical pump, UX or game
performance proof. Re-run after sync:

```bash
cd device/nubia/NX809J
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s deep-audit/tests -v
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s deep-audit/parity/tests -v
g++ -std=c++17 -Wall -Wextra -Werror deep-audit/parity/tests/cooling_test.cpp -o /tmp/rmc-cooling-test
/tmp/rmc-cooling-test
```
