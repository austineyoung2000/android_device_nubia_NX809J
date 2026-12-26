# NX809J narrow native policy receipt — 2026-12-25

Native Android 17 RR build, target lineage_NX809J userdebug, board API
202604. Isolated output: out/nx809j-oem-policy-narrow-20261225-234346-37202.
Soong policy-only build completed in 05:27; its neverallow checks passed.
The hal_vm_capabilities_default empty-permission-set warning was nonfatal.
No ROM build or device flash was performed.

## Verified inputs and results

Uploaded NX809J-native-policy-results.tar.gz SHA-256:
14f49539450975272b1cebea8ebeda4fa21ac3cfea29713cbbcc87435105b906.

All seven installed output files and all 22 generated CIL files match
the included SHA-256 manifests. Base source receipt
e42a195355301c3333d831aec6da80b33be7a5bd and review
ed872e7650b9e8eb0286cba0ab20866aed200588 match the intended narrow probe.
The source-file hashes for the two daemon TE files and file_contexts
are unchanged from the compiled overlay:

| Source | SHA-256 |
| --- | --- |
| zsubdiagcallback.te | d3c85e887e6ff2fe4a1cbf23ef73a089102c90a0f339990d80d9180162379cdc |
| zte_qrtrlookup.te | 3a8af5209c6201e17885f338d2d2fa3904f80b12f9a7f91f6f06872f47a705ca |
| file_contexts | 0a95d9c40ac25534939676ced9e389acf26dbd0230a2f020933bd71e112d1f98 |

Actual native platform/system_ext/product CIL, all three compatibility
mappings, genfs CIL and ODM CIL are byte-identical to the prior staged
inputs. plat_pub_versioned.cil differs only in the generated source-path
comment; normalized statements are identical.

Against the previous compiled vendor CIL, excluding source-path comments
and normalizing flat type attribute memberships, exactly 29 additions
match the two-domain strict reference. Zero missing statements, zero
unexpected additions, zero removals. Direct transition, permissions and
membership changes are exact.

Strict link of the original native vendor CIL plus the two verified
projections with the newly supplied platform inputs succeeded using
the pinned host secilc with neverallow checks enabled, no -N.
Projection SHA-256:
7c72e44ebc19e24689f5c2b9883a3bcad22585a0c55da49feaac56c851eef39f.

The independently linked reference policy and the uploaded native
precompiled policy are **byte-identical**:
0962ec48a05bdd6b31cdc3dd049ff66b2a3ee5051048783063567ea55b655ae3.

The separate effective-permission comparator confirms 127,655 normalized
tuples involving the four new daemon/executable types on each side,
zero missing, zero extra. Sorted scoped tuples SHA-256:
1d2c92c8f952ec3bec473d30d62660e8af68733f345e986ff59ebe6c6bad1.
Unlike the previous reconstructed fifteen-domain source harness, this
native narrow result is an exact binary match to the strict reference.

## Context results

Only these compiled file_contexts entries were added:

    /vendor/bin/qrtr-lookup u:object_r:zte_qrtrlookup_exec:s0
    /vendor/bin/zte_diag_callback u:object_r:zsubdiagcallback_exec:s0

Effective libselinux lookup on 5,748 paths (5,746 extraction/alias
inventory paths plus two suffix-negative controls) changes only these
two canonical /vendor paths from vendor_file to their exact new exec
labels. No other inventory path or negative control is relabelled.
Service and hwservice contexts are byte-identical; property contexts
differ only in the generated OUT_DIR #line comment.

## Decision

Promote only the two byte-exact narrow TE candidates and literal
file_contexts additions into the experimental NX809J device tree.
Retain the review headers as part of the tested file bytes; they refer
to the previous inactive candidate state. Current production binaries,
existing full-image policy receipt, and image-build guard remain
unchanged. No change to V5, camera, fingerprint, AOD, NFC, audio service
contracts or Pixel devices.

The other thirteen non-acoustic domains still require native validation.
The separate fifteen-domain policy-only probe deliberately starts from
the original audited base so it does not duplicate the two promoted
domains. Its complete outputs must be audited before accepting the larger
set. The acoustic direct-DSP restriction remains unresolved and no
acoustic policy has been installed. A compiled match is not runtime
service or boot proof. Full ROM build remains on hold.
