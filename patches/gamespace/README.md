# NX809J native Game Space shoulder trigger editor (experimental)

This device-only branch adds an RR Game Space action using the existing RedMagic Control
profile store and IronShing's native `trigger_map` service. It does not replace the mapper,
start services, change input injection, or add permissions or SELinux rules. Toolbox and
Trigger Bridge are independent and unchanged; no module or Toolbox is required.

## Build
Use the existing consolidated NX809J RR17 manifest and validated vendor/ODM packaging
workflow. Select this device branch **after sync**. GameSpace is from RR's own
`ResurrectedRemixOS/packages_apps_GameSpace`, reviewed commit
`b82e5a8df2062c6d02a4d5d27ef7731bf23e32c6`. The patch is tracked here because the
upstream GameSpace repository is not modified by this experiment.

From the RR source root, with a clean GameSpace checkout:
```bash
git -C packages/apps/GameSpace fetch https://github.com/ResurrectedRemixOS/packages_apps_GameSpace.git rr-17.0
git -C packages/apps/GameSpace switch --detach b82e5a8df2062c6d02a4d5d27ef7731bf23e32c6
bash device/nubia/NX809J/patches/gamespace/apply.sh
```
Inspect the changes and build GameSpace + RedMagicControl together using the normal
NX809J build flow. A builder that re-syncs or checks out production after this step
must be adjusted before use; the production manifest/scripts remain unchanged.
The script rejects dirty or mismatched GameSpace source without resetting it.
Use `apply.sh reverse` to undo the exact patch; never build another device with local
experimental patches.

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

## Tests before promotion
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
