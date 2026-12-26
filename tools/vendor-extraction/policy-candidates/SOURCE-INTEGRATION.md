# NX809J OEM source integration (2026-12-25)

Scope: NX809J 11.5.6 vendor extraction experiment only. No active policy,
source V5 display implementation, Pixel repository or boot configuration
changed. Keep the existing image-build guard and policy receipt pinned.

## Source translation

The 15 non-acoustic domains (453 direct CIL rule statements) are now
rendered as source TE in fifteen-domains.te.review. The new renderer checks
every versioned public symbol, validates historical alias members against
the actual Android 17 202604 singleton mappings, expands the three old
aliases into explicit member sets instead of modifying platform attributes,
validates the implied object_r declarations, and refuses unknown forms.
The candidate contains 75 types, 4 new non-projection attributes, 418
allows, 16 dontaudits, 17 transitions and 2 ioctl extended allows.
It is a diagnostic source candidate, not ready-to-install TE. Existing
two-domain candidates are alternative subsets, not additional policy to
install alongside the aggregate.

Host checkpolicy and secil2conf were built from LineageOS/android_external_selinux
commit fbd5d3e731d34bc2ad6e5cacc43efa3a14a863c4.
The checkpolicy source compiler SHA-256 is
c6a64444062c1f59296b7a4cc07f8658201cdc14db391ba414332d2ec699f006.
The exported CIL text contains repeated declarations and oversized
attribute-set tokens. For the reconstructed harness only, deduplicate
identical type/attribute declaration lines, enable multiple declarations
in the exporter, and use a lexer with YYLMAX=262144
(SHA-256 939bebecf972fd590608cba0f2c716acf460121fcfb4ca180ac67dafb39868b0).
No neverallow checks were disabled. Native compile inputs and the user
device policy were not modified. The harness restores role r membership
for newly declared domains because the exporter flattens role membership.
It compiles the versioned variant of the emitted TE against the
reconstructed platform/vendor baseline.

| Item | SHA-256 |
| --- | --- |
| Actual strict staged baseline | 302fcb456da59cbea02bc7ed3416769be7199fd58a603abadaedc03e02445721 |
| Strict 15-domain CIL projection | 2268f9c9ef5caa3c93deb42233d1ace36ec6170abe4bf20e9fb307fb0bdfbcaf |
| Reconstructed baseline source | f8b95a0560be320e5f67bb00c10f8ca2ac276d5bde22028fcb8f7325ad780de0 |
| Reconstructed baseline binary, strict checkpolicy | 236918aa3889812fa4e7e75e95387f24d73336bf5283df137797ff9e1270158b |
| Combined source harness, strict checkpolicy binary | 6baf8eb01387b5c5d5324af582e593a96854aac55d7de30a335ef9a4c0f1846d |
| Review TE | a4aaacba88c9a0d7e9526e387563eba845ce4db595dec8ac97af44e82133084c |

Both baseline and source harness exit 0 with checkpolicy -M -c 30.
The direct CIL projection had also passed the original strict combined
staged/live compiler. Important limitation: exported and recompiled
binary rules do not have a one-to-one canonical textual match with the
original native binary. Exporter/compiler expansion and representation
differ; full semantic equivalence is not established. This is source
syntax and reconstructed-harness neverallow evidence, not a native
Soong/Android policy build receipt. No policy is promoted to the active
device tree based on this result.

## Context audit

The new effective matching audit reads the full staged platform, selected
native vendor context files, donor vendor contexts and exact image label
metadata. It uses host libselinux (not Android's property compiler) and
checks 5,746 inventory paths including /system/vendor alias paths.
Ten candidate labels change, zero other inventory paths change. Candidate
labels are limited to literal /vendor/bin paths backed by actual donor
image xattrs and current native generic labels:

- apdpswitch, init.ssdaemon_vendor.sh, qrtr-lookup, smartpa_cali,
  ssdaemon_vendor, variantid, zte_diag_callback, zte_diag_rf_selftest_callback,
  zte_ftm, zte_ldd_test.

The script escapes the shell-script dots; the donor's unescaped dots are
not copied as a wildcard. The /system/vendor aliases are deliberately
not relabelled by the new review fragment. 91 file selectors classify
as 10 exact executable candidates, 7 held protected/acoustic entries,
3 retained native conflicts, and 71 held for missing path/runtime
owner evidence. Existing camera/IFAA/touch/display handling, NFC
device labels and keybox script label remain untouched.

All 46 property selectors overlap an existing native prefix. Two-column
donor entries are prefixes under Android's property-info parser, not
automatically exact keys. Examples that need particular care are
ro.vendor.feature., ro.boot.emmcid, persist.vendor.sys.* and the acoustic
restart property under vendor.audio. Eight AIDL and three HIDL service
selectors are held for actual registered-owner validation. All 51 genfs
selectors are held for live node/owner proof, including the touchscreen
single_aod, aod_blind and screen_off_awake controls; no AOD changes.

## Acoustic blocker

Donor and old candidate init definitions match. Service is class hal,
disabled, oneshot, runs as system/system and exposes the lazy AIDL
vendor.zte.acousticservice.IAcousticModel/default interface. Boot mkdir
/data/vendor/acoustic is not a service start; the restart property
handler stops the service and clears the property. The supplied live
service/process snapshot does not show an active acoustic instance.
That is evidence of no active instance at capture, not proof of no
clients or a reason to remove the contract.

The stock extraction inventory contains the service, its init rc, manifest,
two model files, libonnxruntime_acoustic.so and the AIDL NDK library.
The older dependency audit did not show an unresolved candidate vendor
provider for the acoustic consumers; its reported system dependencies
still require linker namespace/VNDK verification. Actual updated runtime
ELF and model behavior is unverified.

The exact remaining hard block is the stock allow on the
vendor_xdsp_device chr_file (ioctl/read/open), rejected by SM8850
domain.te:96. The previously tested reduced projection minus that
permission links but is not proof the daemon can execute its inference
path. Keep the stock service contract and existing policy untouched.
Do not relax the Qualcomm neverallow, spoof a privileged domain, make
the service permissive, or install the reduced policy as a purported
functional fix. Next evidence must establish whether the binary can
operate via its existing supported audio/DSP IPC path without direct
device access. A native source policy-only test and actual service
registration/function validation are still required before vendorimage.

## Validation and gate

38 unit tests pass (including five new source/context checks).
The aggregate candidate and literal labels are inactive review artifacts.
No full vendorimage build or device flash is authorized by this report.
The prior native compiled receipt and all existing guards remain unchanged.
