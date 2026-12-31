# NX809J native Game Space shoulder trigger editor (nx809j-rr17)

This device-only branch adds an RR Game Space action using the existing RedMagic Control
profile store and IronShing's native `trigger_map` service. It does not replace the mapper,
start services, change input injection, or add permissions or SELinux rules. Toolbox and
Trigger Bridge are independent and unchanged; no module or Toolbox is required.

## Build
Use the existing consolidated NX809J RR17 manifest and validated vendor/ODM packaging
workflow. Select `nx809j-rr17` and its V6-aware manifest **after sync**. GameSpace is from RR's own
`ResurrectedRemixOS/packages_apps_GameSpace`, reviewed commit
`b82e5a8df2062c6d02a4d5d27ef7731bf23e32c6`. The patch is tracked here because the
upstream GameSpace repository is not modified. The NX809J production manifest pins the exact tested RR base.

From the RR source root, with a clean GameSpace checkout:
```bash
git -C packages/apps/GameSpace fetch https://github.com/ResurrectedRemixOS/packages_apps_GameSpace.git rr-17.0
git -C packages/apps/GameSpace switch --detach b82e5a8df2062c6d02a4d5d27ef7731bf23e32c6
bash device/nubia/NX809J/patches/gamespace/apply.sh
```
Inspect the changes and build GameSpace + RedMagicControl together using the normal
NX809J build flow. A builder that re-syncs or checks out production after this step
must invoke the same patch after its final sync/checkout. Old V5-only build kits must be updated before building this consolidated source.
The script rejects dirty or mismatched GameSpace source without resetting it.
Use `apply.sh reverse` to undo the exact patch; never build another device with the NX809J patch applied.

## Runtime
* NX809J and RedMagic Control provider presence are both required to show the tile.
* Enable native shoulder triggers + touch mapping in RedMagic Control; add the game
  to RR Game Space and launch it. Open Game Space and swipe to the Shoulder triggers
  tile (or add/reorder it with the existing Game Space edit UI).
* Drag L/R over the actual game buttons and Save. Move bar repositions the toolbar.
  Save changes only the current game's current orientation; cancel makes no changes.
* The profile stays in RedMagic Control. If Toolbox is not installed, the already-active
  native mapper rereads the coordinates. No root module is required. If Toolbox is
  present, the new editor only saves RedMagic Control's profile privately; it cannot
  prove Toolbox's root-private native ownership or take over its session. If a running
  Bridge is detected, or the game/rotation/native mapper is not confirmed, editing
  or saving is blocked. Do not use both editors to control the same native session.
* The full-display overlay checks its bounds and rotation before saving. Game exit,
  screen-off, configuration changes and Cancel discard unsaved edits.
* The existing portrait/landscape convention is preserved at both NX809J resolution
  modes. No change to vendor, ODM, native trigger daemon, Toolbox, framework or policy.

## Regression tests
Host coordinate test (Java 8+):
```bash
tmp="$(mktemp -d)"
javac -d "$tmp" RedMagicControl/src/com/nubia/rmcontrol/NativeTriggerCoordinates.java patches/gamespace/NativeTriggerCoordinatesTest.java
java -cp "$tmp" com.nubia.rmcontrol.NativeTriggerCoordinatesTest
rm -r "$tmp"
```
Device test: with Toolbox/Bridge absent, verify L and R individually, simultaneous
finger and shoulder input, save/reopen two games, portrait and both landscape
directions, Max and High resolution, cancellation, screen lock, and game exit.
Reinstall Toolbox and Bridge for coexistence regression; native editor must not
take over Bridge or write live coordinates while Toolbox is installed.
Verify the tile is absent on non-NX809J. Android compile and hardware validation
are required before production promotion; host coordinate and patch tests alone
do not certify the feature.

## Expanded native hardware profiles (phase 2)

The new **RedMagic hardware** tile and RedMagic Control > Gaming > **Per-game
hardware settings** share one private RMC profile store. Individual overrides can be
inherited/reset. The existing property/service routes are narrowly enumerated:

* Gaming cooling and fan selection; manual Off/On pump request (native arbitration
  can still enable the pump or fan for charging, thermal and gaming demand).
* GPU floor and game touch sampling, respecting the existing Game Space Performance
  mode, vendor frequencies, thermal limits and supported touch gears.
* Automatic charge separation while gaming, respecting the existing battery-level
  and screen-off rules and the NX809J health service.
* Native trigger-to-touch setting, independent trigger enablement, and existing
  0/5–60 ms trigger vibration. Open the separate Shoulder triggers tile to set L/R
  locations in the game; the native mapper may need a moment to start.
* Independent Logo, Shoulder strip and Fan-ring preset selections. Only the fan
  ring has the eight existing multicolor firmware presets; RGB bubbles are generic
  multicolor icons, not simulations of the animations. RedMagic Control's main
  Lighting page now uses the same named circular palette instead of color lists.

A profile overrides only chosen keys while its game is confirmed foreground.
The persistent journal saves former property values before applying changes,
restores on game exit/switch, screen lock and application restart, and preserves
external changes when it no longer owns that value. An unset property returns to
its supported semantic default, not necessarily an absent property. This is a
source experiment; Android property read/write and service timing require testing.
Toolbox presence or an active Bridge blocks the hardware editor/profile application.
No new permissions, property types, raw sysfs writers, firmware changes, vendor/ODM
changes, daemon changes or thermal-control bypasses. If you flash back to an older
ROM, leave the game and confirm its profile has been restored **before** rebooting
to the older image; older RMC cannot recover the new profile journal.

Native hardware controls use the existing persistent property contracts. Use the
existing RMC Settings UI for device-wide defaults; use the Game Space tile for
session-scoped overrides. The Game Space UI reports that the profile was saved,
not that every property or physical hardware operation succeeded.

### Shoulder split and sensitivity investigation

The Toolbox has a true split effect, not merely the existing three independent
zones. Its `ShoulderLedSplit.kt` on branch `sixteen` (blob
`346b351b0a760bb8b11ed4c88c4f9093f15fe51f`) replays a specifically sized,
SHA-256 checked vendor `aw_touch*_7.bin` program and changes validated RGB
register-value pairs for the top and bottom halves. It uses the AW22xxx
`reg` attribute through a root command; no vendor files are modified.
The current native ROM instead uses `effect` + `cfg` through ODM init,
with independent replays on settings revisions, quiet-light transitions and
fan-follow changes. Direct register replay by a second writer would conflict
with that ownership and cannot be treated as a supported native color preset.
The existing DAC repair concerns the stock `rgb` attribute, not `reg`.
True split-color support is plausible but **not enabled**. Before a native port,
verify the actual firmware program hashes, register attribute ownership/SELinux
labels, restore behavior, and a single serialized LED owner that honors
quiet lights and fan-ring arbitration. Do not add broad sysfs permissions,
direct arbitrary-register access or modify the firmware to force it.

No native source-backed shoulder sensor sensitivity range/control was found.
The existing SAR mode enables/disables each side; the touch-panel report-rate
and haptic pulse duration are distinct controls, not shoulder sensitivity.

Read-only device checks (Termux, if root is available; do not write any node):
```bash
su -c '
for n in effect cfg reg rgb; do ls -lZ /sys/class/leds/aw22xxx_led/$n; done
for n in /vendor/firmware/aw_touch2_7.bin /vendor/firmware/aw_touch3_7.bin /vendor/firmware/aw_touch4_7.bin /vendor/firmware/aw_toucha_7.bin; do
    [ ! -f "$n" ] || sha256sum "$n"
done
ls -lZ /sys/class/leds/sar0/ /sys/class/leds/sar1/
'
```
The current Toolbox fingerprints (for supported firmware only):
* steady: `01e64e48ee9b7012025868c885e0c12dbfa49d16877a668a258fd343d395cc93`
* breathe: `3827fd2731060da9c801866676ad56d083641da40097c2e6942df2ea6a7223a3`
* flash: `d989f3d2443999e2b12a650309ca5483e308f793ee587004c2c9ba40149d8107`
* rapid: `0052635ab29486f4f3ec5c698dc1e767c245d892433e21d548c6f28aac5cb711`

### Host checks and upgrade

From the device tree root:
```bash
python3 patches/gamespace/test_native_profiles.py
```
This compiles and tests actual Java profile and color-palette logic using simulated
Android service stubs; it does not compile the complete Android applications.
If the phase-1 Game Space patch is already applied in the local checkout,
reverse that exact old patch first before applying this replacement. Never reset
unrelated modifications:
```bash
old="$(mktemp)"
git -C device/nubia/NX809J show 4c95909115f14619794fe53ed4fef7737eb818bf:patches/gamespace/0001-nx809j-native-trigger-editor.patch > "$old" &&
git -C packages/apps/GameSpace apply --reverse --check "$old" &&
git -C packages/apps/GameSpace apply --reverse "$old" &&
bash device/nubia/NX809J/patches/gamespace/apply.sh
rm -f "$old"
```
Run those commands from the RR source root. If the old commit is unavailable or
the reverse check fails, stop and preserve the working tree.

On device, test every override, the profile's reset/inherit controls, moving
between two different games and out of Game Space, native mapper enable and
coordinate saves, reboot/lock restoration, charging and hot-device arbitration,
DND behavior, fan ring follow, and all preset colors. Validate both display
resolutions as before. Then test absent tile on non-NX809J and coexistence gates.
