# NX809J fifteen-domain native policy receipt — 2026-12-26

Native Android 17 RR policy-only build, lineage_NX809J userdebug,
202604 policy mapping, isolated out/nx809j-oem-policy-fifteen-20261225-235558-50910.
Build completed in 05:36, including native neverallow checks. No full
ROM image was built or flashed. The earlier narrow result is subsumed.

## Verified inputs and results

Archive NX809J-native-policy-fifteen-results.tar.gz SHA-256:
e3edeaa67d621dc17f536c4d3c3bea52ca6972a512b5683abc0263f1af3b92be.

All 29 archived output/intermediate checksums (7 installed policy files
and 22 generated CIL files) match the included manifests. The source
baseline is e42a195355301c3333d831aec6da80b33be7a5bd and the aggregate
review is ed872e7650b9e8eb0286cba0ab20866aed200588, as expected.

| Input | SHA-256 |
| --- | --- |
| Aggregate review TE (nx809j_oem_review.te) | a4aaacba88c9a0d7e9526e387563eba845ce4db595dec8ac97af44e82133084c |
| file_contexts with ten literal executable paths | 00e2f7f4d5366b56cbaf9a94617c81047e176af81241c45c48f33bc93b22517f |
| Strict CIL reference projection | 2268f9c9ef5caa3c93deb42233d1ace36ec6170abe4bf20e9fb307fb0bdfbcaf |

Native platform, system_ext, product, selected genfs, all three 202604
mapping files and ODM CIL are byte-identical to the narrow native
receipt; public versioned CIL has only a generated source-path comment
difference.

Independent strict secilc link of the actual native split CIL (no -N,
neverallow checks enabled) exits zero and reproduces the exact uploaded
Soong precompiled policy bytes:
f6a2052492a7c9a192e39c7b01b79eb6328d27b20e9300cb19c62d4c3198332c.

The prior strict reference binary has a different representation
(SHA-256 4652e7b47eb178261a969c743085921b48d40cf006b876376a80f95704d062f4).
The independently measured concrete permission tuples involving all 75
new types are identical between native and strict reference:

| Metric | Result |
| --- | ---: |
| Strict reference tuples | 1,189,691 |
| Native Soong tuples | 1,189,691 |
| Missing | 0 |
| Extra | 0 |
| Sorted scoped tuple SHA-256 (both) | 94c80262fb464bcc402d5397bff75bdfaf399c81e1b6cdffc684bce945e69564 |

This resolves the previous reconstructed-host-source mismatch (75,707
missing tuples). Scope includes ordinary access, audit and transition
tuples and normalized ioctl extended permissions, not all possible
policy semantics. No byte-identical assertion is made for the strict
projection vs the native source binary.

## Native CIL delta and old memberships

After ignoring source-path comments and expanding flat attribute
memberships, native vendor CIL has 904 additions and zero removals
relative to the previously audited native baseline. The strict
projection has 798 additions; the 18 missing textual entries are
the three historical projection alias attributes, ten memberships,
and five alias-form allows. They become 22 explicit allows to/from
202604 public singleton members in native source. Those rules are
equivalent in the expanded tuple comparison.

The remaining 102 native-only memberships (23 coredomain and 79
system_restricted_property_type) are redundant: each versioned alias
resolves to members already in the corresponding attribute in the
unchanged platform/base vendor inputs. No old-only direct access rule
was added by the strict projection. All remaining differences are
accounted for; no new scope outside this reviewed projection is inferred.

## Context validation

Compiled vendor_file_contexts has exactly ten added literal executable
selectors, no deletions. Host libselinux effective matching on 5,757
paths (5,746 extraction/alias paths plus ten suffix negative controls
and one unescaped-dot negative control) finds exactly ten changes:

    /vendor/bin/apdpswitch -> vendorapdpswitch_exec
    /vendor/bin/init.ssdaemon_vendor.sh -> init-ssdaemon_vendor-sh_exec
    /vendor/bin/qrtr-lookup -> zte_qrtrlookup_exec
    /vendor/bin/smartpa_cali -> smartpa_cali_exec
    /vendor/bin/ssdaemon_vendor -> ssdaemon_vendor_exec
    /vendor/bin/variantid -> variantidBin_exec
    /vendor/bin/zte_diag_callback -> zsubdiagcallback_exec
    /vendor/bin/zte_diag_rf_selftest_callback -> zte_rf_diag_exec
    /vendor/bin/zte_ftm -> zte_ftm_exec
    /vendor/bin/zte_ldd_test -> zte_ldd_test_exec

Vendor service/hwservice contexts are byte-identical to the previous
native baseline; vendor property contexts differ only in a generated
OUT_DIR comment. No new genfs or device-node labels are installed.
Camera, LTM, touch, IFAA, keybox and acoustic executable labels remain
held, including the existing IFAA fingerprint label. No AOD or V5
display labels changed.

## Decision and limits

Promote the exact tested aggregate source and ten labels into the
experimental device tree, replacing the two narrow TE files to avoid
duplicate definitions. Keep the exact tested review header bytes;
the source is now on the experimental branch but not on a shipped
device. The native policy-only receipt is not runtime boot evidence.
Do not update the existing full-vendorimage receipt or bypass the
preflight guard: acoustic direct-DSP neverallow conflict, held resource
and executable labels, and mounted image audit remain unresolved.
No V5 display stack, Pixel source, production branch or running ROM
has been changed. No acoustic workaround is installed.
