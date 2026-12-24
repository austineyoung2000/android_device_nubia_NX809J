# NX809J experimental native SM8850 display — source staging

These four patches adapt the ZTE display compatibility fixes to RR's native SM8850 sources, not the old EvoX snapshots. They are **experimental, source-only staging**: no Android 16 stock vendor images or proprietary binaries are replaced by this series. Do not flash a build solely on the basis of this package.

| Repository | RR base |
|---|---|
| display_core | 6722f487e0556a646f8609a1c528fd7605bc8144 |
| display_hal | eefc5bc45bd1c1c7719451db359f99e611b1ea54 |
| display_intf (RR's existing LineageOS pin, unchanged) | 70a4f1221f36758cb22595470571fcee5b976561 |

Each source patch retains the original author name, date, and original commit SHA in the message. IronShing's actual Git authorship is preserved for the July fixes. The August commits in IronShing's repository were authored as EvoX12 Spike; those identities are retained rather than relabeled. The patches were applied and tree-verified locally against the exact official RR file blobs. No Android build or physical device test has occurred.

## Prepare/publish the two forks

From this directory, run `bash apply-and-publish.sh` on an authenticated Linux development PC. It clones into a temporary standalone directory, verifies the base and resulting file hashes, and applies the four patches with `git am`. When ready, `bash apply-and-publish.sh --publish` fast-forwards ONLY the two personal `rr-17.0-nx809j-display-exp` branches. No force pushes and no changes to `rr-17.0`, existing ROM checkouts, or IronShing's repos.

The GitHub connector cannot specify commit authors on new commits, so the authored patch series is staged here instead of assigning IronShing's work to Austin. This helper is the publication step that preserves authorship.

## Device integration remains gated

The native-source display build needs a native SM8850 namespace and the device-only Soong setting `qtidisplay.nx809j_native=true`. The existing RR configuration and Android 16 vendor remain untouched at this stage. First confirm whether the runtime composer and SDM libraries come from untouched stock vendor.img or a reconstructed source-built vendor using Android 16 blobs. If untouched stock vendor.img is installed, replacing source HALs in the checkout alone will not replace its runtime HALs. Do not add a second vendor namespace or arbitrarily replace stock libraries. Do not run the old EvoX patches that map canoe to UM_6_6 or overwrite SM8750 display code.

No proprietary blobs, firmware, SELinux policy, audio, camera or kernel changes are included. Keep the tested ROM as the fallback. Boot-test 60/90/120/144Hz, suspend/resume, fingerprint/HBM, HDR, display brightness, power, camera, audio and thermal behavior before promotion. No software sanitizers were disabled and the ZTE extension/GPU fallback is not forcibly bypassed.
