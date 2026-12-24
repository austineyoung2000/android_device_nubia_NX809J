# vendor_hals.mk — Phase A of the native-enforcing built-vendor.img effort.
#
# WHY: the BUILT vendor.img was missing all 9 QTI HAL services because they were
# never in PRODUCT_PACKAGES (they have Soong install rules but nothing pulled
# them in) -> super had to splice STOCK vendor_a.img -> BOARD_VENDOR_SEPOLICY_DIRS
# never reached the device -> permissive-only.
#
# STATUS (2026-06-23): these 6 source-build CLEANLY from the qcom-caf namespaces
# and now land in vendor.img (verified). They pull their lib deps transitively.
PRODUCT_PACKAGES += \
    android.hardware.health-service.qti \
    android.hardware.sensors-service.multihal \
    android.hardware.usb-service.qti \
    audiohalservice.qti \
    vendor.qti.hardware.memtrack-service \
    vendor.qti.hardware.vibrator.service

# Native SM8850 V5: source selection for this product, tested with the hybrid
# stock-derived Android 16 vendor. The final UPDATE replaces exactly the eight
# display files in the vendor contract, not the whole source-built vendor image.
$(call soong_config_set,qtidisplay,composer_version,v3_4)
$(call soong_config_set,qtidisplay,default,true)
$(call soong_config_set,qtidisplay,nx809j_native,true)
$(call inherit-product, vendor/nubia/NX809J/native-display-v5.mk)

# Compile-time services and dependencies. The hybrid runtime keeps donor
# allocator, demura, snapalloc, mapper, proprietary extension and interface libs.
PRODUCT_PACKAGES += \
    vendor.qti.hardware.display.allocator-service \
    vendor.qti.hardware.display.demura-service \
    vendor.qti.hardware.display.snapalloc-impl

# ============================================================================
# Missing vendor libs (2026-07-12): boot reached zygote+system_server (display +
# HintManagerService fixes) but a tail of frozen-aidl -ndk libs + the audio core
# HAL impl were never pulled into /vendor, so their consumers crash-loop at dlopen:
#   libaudiocorehal.default        -> audiohalservice.qti -> audioserver SIGSEGV ->
#                                     AudioService onAudioServerDied loop (boot blocker)
#   android.hardware.boot-V1-ndk   -> android.hardware.boot-service.qti (CANNOT LINK)
#   android.hardware.thermal-V3-ndk-> android.hardware.thermal-service.qti (CANNOT LINK)
#   display.config-V2-ndk          -> camx.device-impl.so -> camera provider (CANNOT LINK)
#   graphics.common-V5-ndk         -> libqcodec2_core.so -> codec2 media service
# All 4 -ndk are frozen source versions (ABI-identical to stock); source-built vendor
# variants install to /vendor/lib64. No prebuilt -> no "partition is different" collision.
PRODUCT_PACKAGES += \
    android.hardware.boot-V1-ndk \
    android.hardware.thermal-V3-ndk \
    android.hardware.graphics.common-V5-ndk \
    vendor.qti.hardware.display.config-V2-ndk
