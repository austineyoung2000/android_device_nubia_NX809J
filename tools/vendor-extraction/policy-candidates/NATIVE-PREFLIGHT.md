# NX809J native policy-only follow-up

Scope: experimental device tree only. No active device sepolicy, V5
implementation, Pixel target, stock service contract, boot configuration or
previous audited source receipt is changed.

## Expanded binary comparison

Using the same pinned Android libsepol as the strict linker, dump concrete
source/target access-vector tuples where either endpoint belongs to the 75
new projected types. Expand type attributes and named permission masks and
OR extended ioctl masks by driver (without emitting millions of individual
ioctl numbers). Reject conditional policies and unsupported xperm forms.
This checks allow, auditallow, dontaudit and ordinary type-transition/member/
change tuples; not named file transitions, role assignments, MLS constraints,
old-only access relations or full policy equivalence.

| Metric | Strict projected binary | Reconstructed source harness |
|---|---:|---:|
| Scoped normalized tuple count | 1,189,691 | 1,113,984 |
| SHA-256 of sorted scoped tuple lines | 94c80262fb464bcc402d5397bff75bdfaf399c81e1b6cdffc684bce945e69564 | 3a234e239d4010560f95c374e71e20dc5a0138b74e354164a20aa69192ee7949 |

75,707 strict tuples are absent in the reconstructed harness: 75,211
allow tuples, 239 dontaudit tuples, 210 auditallow tuples and 47 ordinary
type-transition tuples. No extra scoped tuples were found. This confirms
the reconstructed harness is **not equivalent**, despite compiling
successfully. For instance, inherited directory access to adsprpcd_file
for alipayServiced is absent. A reconstructed binary must not be installed
or accepted as a substitute for native Soong compilation. Do not manually
restore missing permissions from this comparison: the native policy's
original macros, rules and attribute membership must participate in the
actual source build.

The binary dumper can be compiled against the pinned Android libsepol with
cc -O2 -I<libsepol>/include dump-oem-effective.c <libsepol>/src/libsepol.a
-o dump-oem-effective; use audit-oem-effective-policy.py with the executable,
the strict binary, source-harness binary and projected CIL. Its report is
scoped and diagnostic, even when tuple sets match.

## Context source and runtime evidence

The captured live service list is complete at 431 AIDL entries. Exactly
one of the eight held AIDL names and none of three held HIDL names is
registered: vendor.goodix.hardware.biometrics.fingerprint.IGoodixFingerprintDaemon/default.
Preserve that existing working registration. Absence from the capture is
not evidence that the other ten services should be removed.

Seven of 46 held donor property selectors are referenced by actual stock
init rules:
- vendor.fingerprint.id (gum5228 init)
- vendor.tp.rmlog.done (touchscreen init)
- ro.vendor.feature. (charger ADSP, zperf, IFAS, PV version)
- persist.odm.zswrfdiag.selftest and persist.odm.zswrfdiag.rfaging
- persist.vendor.apdpswitch.flag (apdpswitch init)
- vendor.audio.restart.acoustic (acoustic init)

All seven require exact owner and Android property-context compiler
validation. Preserve the fingerprint/touch/feature prefixes; no sweeping
prefix replacement. The other 39 lack evidence of references in these
init files; other clients may exist. This is not a full device property
snapshot. Do not convert donor prefixes to exact types or install new
property labels automatically.

All 51 held genfs selectors resolve to generic native ancestors in the
captured staged 202604 CIL: 50 proc / -> proc and one sysfs / -> sysfs.
No live node label/consumer evidence is available for those selectors.
Keep all existing kernel labels, including touchscreen AOD and display
state, unchanged. The existing ten literal executable review labels
remain inactive; no additional file labels are approved without owner
and actual source-compile evidence.

## Acoustic

The current native and donor file contexts agree on vendor_xdsp_device
for /dev/fastrpc-lpass[0-9]+, /dev/adsprpc-smd-secure, and secure
ADSP/CDSP/SDSP FastRPC nodes. This is not a mislabeled file that can be
fixed by changing contexts. Selected native policy permits specific
existing DSP broker/audio domains (vendor_adsprpcd, vendor_audioadsprpcd,
vendor_cdsprpcd, vendor_dspservice, hal_audio_default, etc.) to access it.
Do not reuse their domains or change the Qualcomm restriction for the
OEM daemon.

Stock daemon policy also contains an audio HAL Binder call/transfer path,
FD use, model data access and adsprpcd directory access. The reduced
projection preserves those rules but the binary is not proven to use
that path instead of opening the protected node. In the provided
stock-derived vendor CIL and captured companion platform inputs,
vendor_acoustic_client is declared but no concrete client membership
was found; the original stock platform client topology is not established.
No live acoustic service registration was captured. The service remains
lazy and unmodified. No permission is dropped or bypassed in active
policy. The actual acoustic ELF and models are not available in the
analysis workspace; audit-acoustic-elf.py can inspect those files on an
already extracted/read-only mounted vendor root (hashes, DT_NEEDED,
relevant undefined symbols, direct device-path strings). It cannot
establish runtime function or prove the absence of indirect opens.

## Native policy-only gate

probe-oem-policy-only.sh prepares an isolated, read-only sepolicy overlay
from the exact previous native policy receipt and reviewed Git commit.
Default narrow mode compiles only the two previously reviewed non-display
daemon domains and two exact executable labels. Explicit fifteen mode
uses the aggregate inactive candidate and ten exact review labels; run
only after the narrow native result has been assessed. The script
verifies NX809J/canoe product selection, selects a unique OUT_DIR, invokes
policy/context module targets, captures hashes and compiled policy/CIL
archives in Downloads, and rejects full-image outputs. It never changes
the audited vendorimage receipt or writes to a phone. The whole RR tree
is not available in this workspace, so the script has been shell-syntax
checked but the actual Soong run has NOT occurred. No full build is
approved. The native result must be reviewed for both policy compilation
and effective permission/label equivalence before promotion.

Tests: 41 unit tests pass (three new evidence/normalization tests);
shell syntax check passes; actual target build pending.
