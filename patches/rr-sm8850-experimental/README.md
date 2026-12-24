# NX809J experimental native SM8850 — stock Android 16 vendor

These four patches adapt the ZTE display compatibility fixes to RR's native SM8850 sources, not the old EvoX snapshots. They are **experimental, source-only staging**: no Android 16 stock vendor images or proprietary binaries are replaced by this series. Do not flash a build solely on the basis of this package.

| Repository | RR base |
|---|---|
| display_core | 6722f487e0556a646f8609a1c528fd7605bc8144 |
| display_hal | eefc5bc45bd1c1c7719451db359f99e611b1ea54 |
| display_intf (RR's existing LineageOS pin, unchanged) | 70a4f1221f36758cb22595470571fcee5b976561 |

Each source patch retains the original author name, date, and original commit SHA in the message. IronShing's actual Git authorship is preserved for the July fixes. The August commits in IronShing's repository were authored as EvoX12 Spike; those identities are retained rather than relabeled. The patches were applied and tree-verified locally against the exact official RR file blobs. No Android build or physical device test has occurred.

## Optional future source-built vendor experiment: prepare/publish two forks

Only for a separate source-built vendor experiment, from this directory run `bash apply-and-publish.sh` on an authenticated Linux development PC. It clones into a temporary standalone directory, verifies the base and resulting file hashes, and applies the four patches with `git am`. When ready, `bash apply-and-publish.sh --publish` fast-forwards ONLY the two personal `rr-17.0-nx809j-display-exp` branches. No force pushes and no changes to `rr-17.0`, existing ROM checkouts, or IronShing's repos.

The GitHub connector cannot specify commit authors on new commits, so the authored patch series is staged here instead of assigning IronShing's work to Austin. This helper is the publication step that preserves authorship.

## Current test build: stock vendor, native RR source namespace

The active experimental manifest now uses RR's own SM8850 display core, HAL and interface at their canonical paths. The device and vendor Soong namespace imports use SM8850. It deliberately does **not** enable `qtidisplay.nx809j_native`, apply the four optional source patches, or use the personal display forks. The live composer and SDM libraries were confirmed to load from /vendor; the existing packaging script takes stock-derived vendor, ODM and DLKM input images rather than a freshly built vendor.img. Keep those exact known-good input files and compare their hashes before packaging.

Use a separate RR test checkout if possible. Replace only the old NX809J-specific local manifest with `manifest/nx809j-rr17.xml`; do not load both. Preserve any unrelated local manifest entries and personal RR patches. Run a normal repo sync (no forced sync), followed by `bash device/nubia/NX809J/patches/rr-sm8850-experimental/check-native-build.sh`. After the usual lunch command, run `m nothing` before building the normal ROM system images. Use the existing stock-derived packaging procedure. Do not use the old source-display preparation scripts or the optional publication helper for this test; they are a different experiment.

The old shared SM8750 display and canoe platform-family patches are not auto-applied on this branch. No change to other existing patch steps is intended. The optional source-only patches above are retained for a later, separately validated source-built vendor experiment, not required for this test.

No proprietary blobs, firmware, SELinux policy, audio, camera or kernel changes are included. Keep the tested ROM as the fallback. Boot-test 60/90/120/144Hz, suspend/resume, fingerprint/HBM, HDR, display brightness, power, camera, audio and thermal behavior before promotion. No software sanitizers were disabled and the ZTE extension/GPU fallback is not forcibly bypassed.
