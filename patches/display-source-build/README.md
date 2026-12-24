# Display source-build patches (native-enforcing vendor.img)

> **Historical / not the RR V5 build procedure:** Historical built-vendor experiment. The files and commands below are not the RR V5 process. Do not copy these files into native SM8850 or SM8750 for RR. See the [native RR SM8850 V5 integration](../rr-sm8850-experimental/README.md).

hardware/qcom-caf/sm8750/display is NOT a git repo in this tree, so these edits
are saved here (device tree IS git) to survive a repo sync. Re-apply if lost.

Files (dest under hardware/qcom-caf/sm8750/display/):
- core/sdm/libs/utils/formats.cpp   <- formats.cpp   (+float_2_FP16/FP16_2_float/IsFP16ExtendedRange/IsSCRGB)
- core/sdm/include/utils/formats.h  <- formats.h     (+4 decls)
- core/sdm/libs/dal/Android.bp      <- dal_Android.bp (+header_libs:[display_headers])
- hal/Android.bp                    <- hal_Android.bp (display_headers += nx809j_qti_display_uapi)

Plus (in git already): device-tree composer_version=v3_3 pin (vendor_hals.mk),
vendor/nubia prefer:false on libsdmcore/dal/utils, device/nubia/NX809J-kernel
display-uapi headers + header lib.
