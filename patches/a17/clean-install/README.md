# NX809J RR 17 clean sideload prototype

> **Historical / not the RR V5 build procedure:** This is a separate CLEAN recovery prototype retained for development history. The RR native SM8850 V5 builder intentionally rejects CLEAN and BOTH modes. Do not use this procedure to move from stock or another ROM to V5; an end-to-end clean installation has not been validated. See the [V5 integration notes](../../rr-sm8850-experimental/README.md).

Build and review only. No device has run this clean path. This directory contains the recovery and sideload patches. The matching host command is in [scripts-for-backup](https://github.com/austineyoung2000/scripts-for-backup/blob/main/Austin/RedMagic/nx809j-ota). It contains no images, signing keys, firmware or USB commands.

## Updating an existing CLEAN checkout

Recovery can omit the vendor SKU. The check now requires NX809J, board platform canoe and a hardware revision starting with NX809J_ followed by a nonempty suffix. Any supplied SKU must match canoe. Both slots still require the signed modem and DSP references.

Only for a source tree with the original CLEAN patches already applied, run this once from this directory. Fresh installs use the full patch below.

```bash
(
set -e
recovery="$HOME/android/ressurected/bootable/recovery"
python3 -B test-environment.py
python3 -B test-merge.py
git -C "$recovery" apply --check "$PWD/upgrade-sku.patch"
git -C "$recovery" apply "$PWD/upgrade-sku.patch"
bash install.sh --check
)
```

Rebuild recovery and both packages after upgrading. The older build still requires the SKU. Hardware access and the complete clean installation remain untested on stock.

## Local installation

Use the existing RR checkout with the NX809J QTI recovery, startup trigger and snapshot patch already integrated. Keep the trusted extracted 11.0.18 GB kit and donor mounted at the paths used during the audit. Adjust the path to your backup repository checkout if necessary. Run from this directory as the regular build user.

```bash
set -e
ota="$HOME/scripts-for-backup/Austin/RedMagic/nx809j-ota"
echo "81eb99f09f5e0d2787f6e83c5e608fa9003fadd9cb0c534f1962134080738dcb  $ota" | sha256sum -c -
python3 -B test-merge.py
bash install.sh --check
bash install.sh
sudo cp -a /usr/local/bin/nx809j-ota "/usr/local/bin/nx809j-ota.bak.$(date +%s)"
sudo install -m 0755 "$ota" /usr/local/bin/nx809j-ota
```

The installer preflights both patches before applying them. It leaves uncommitted changes in bootable/recovery and system/update_engine, gated by the existing nx809j_ota.require_snapshots setting. It performs no Git resets, commits, pulls or pushes. Preserve those edits before syncing. To review, use git diff in each repository. To remove the changes use git apply -R --check and then git apply -R in each repository with the matching absolute patch path. Restore your saved host command separately.

## Build checks

```bash
cd ~/android/ressurected
nx809j && nx809j-ota --recovery-only && nx809j-ota --both --check
```

The normal nx809j command builds the existing EDL input kit and retains its usual kit rotation behavior. No changes to that command are included. The recovery-only check reads the compiled RR recovery. Do not substitute the donor recovery shipped in the EDL folder.

After successful checks run one generation mode. Output goes to ~/Downloads with experimental names and hash sidecars. Existing outputs are never overwritten. Use a new build stamp to regenerate.

- nx809j-ota --update or no mode builds the normal full signed A/B upgrade with no wipe request.
- nx809j-ota --clean builds an RR recovery-specific signed ZIP and exports the corresponding recovery image. It uses a temporary verified update as input.
- nx809j-ota --both verifies both packages against the same 14 target hashes and exports the recovery.
- --stock PATH selects the trusted extracted stock directory for clean builds. --check validates inputs only. --vintf-only checks the staged hybrid.

## Clean path and boundaries

The host pins the ten audited reference images and binds both modem and DSP slot hashes from the supplied stock directory into signed package metadata. Keep that directory trusted. The check samples firmware components. It cannot establish the origin of all partitions or prove that every custom ROM is compatible. The host requires the original donor boot image with SHA-256 7ce9a25e11eeb59f3eff860eefa5e689a55cdbd83581e450fbc18e5a7dd88921. Both output modes use the KSU-capable 6.12.38-android16-OP-WILD kernel. The initial recovery still relies on the installed boot environment. A clean reset erases internal storage, apps, KSU module data and permissions. Donor VBMeta flags remain 3. Never relock on this hybrid build.

CLEAN uses rrclean.bin with the original signed payload, a new signed outer archive, explicit wipe flags and no obsolete streaming offsets. Use only with the matching rebuilt recovery. It is not a generic system-updater package. The prior RR recovery requires payload.bin and should fail before invoking the updater. Do not rename internal entries. The recovery verifies the clean package, hardware properties, idle snapshot state and firmware, then asks whether to stage it. Cancel here to avoid starting the installation.

The sideload updater writes a destination-specific bootloader reason instead of a generic wipe request. Recovery preserves it while rebooting to the destination recovery. Host transfer completion only means staging. There is a second on-device confirmation before merge and formatting. Declining at this point leaves a staged OTA, powers off and may re-enter recovery on power-up. It does not undo staging. The destination checks the slot and snapshot indicators, requires a completed merge and successful unmapping, clears the handoff, then checks the result of WipeData. Failures stop the clean path. A failed format can leave partially erased storage. No guaranteed rollback after merge begins. Never manually format metadata before or during this process.

## Validation still required

Only patch application, host fixture tests with simulated signing and a mocked C++ merge routine have run here. Compile the complete Android build and verify both signatures with the real local tools. Validate the stock bootloader, recovery UI and USB, SELinux access to firmware, BCB persistence, destination boot, snapshot mapping, wipe and retry behavior on a backed-up test handset before release. Neither stock nor other-ROM migration has been proven. Pixel builds have not been regression tested.
