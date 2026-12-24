#
# Copyright (C) 2025 The LineageOS Project
#
# SPDX-License-Identifier: Apache-2.0
#
# Resurrected Remix (rr-17.0) product for the RedMagic 11 Pro (NX809J).
# RR's envsetup accepts lineage_* and rr_* names and `brunch NX809J` lunches
# lineage_NX809J, so the product keeps the lineage_ name.

$(call inherit-product, $(SRC_TARGET_DIR)/product/core_64_bit_only.mk)
$(call inherit-product, $(SRC_TARGET_DIR)/product/full_base_telephony.mk)

# RR full Google apps and UI options, before device and common products.
RR_MAINTAINER := EliteDarkKaiser
WITH_GMS := true
TARGET_SUPPORTS_BLUR := true
TARGET_SUPPORTS_QUICK_TAP := true
TARGET_INCLUDE_LIVE_WALLPAPERS := true

# Opt in only this RR product to the SystemUI advanced restart action.
TARGET_SUPPORTS_REBOOT_EDL := true
ifeq ($(TARGET_SUPPORTS_REBOOT_EDL),true)
PRODUCT_COPY_FILES += \
    device/nubia/NX809J/permissions/com.resurrectedremix.feature.nx809j_edl.xml:$(TARGET_COPY_OUT_PRODUCT)/etc/permissions/com.resurrectedremix.feature.nx809j_edl.xml
endif

# Device-only RR display settings capability; not a Pixel or global Settings flag.
PRODUCT_COPY_FILES += \
    device/nubia/NX809J/permissions/com.resurrectedremix.feature.nx809j_refresh_rate.xml:$(TARGET_COPY_OUT_PRODUCT)/etc/permissions/com.resurrectedremix.feature.nx809j_refresh_rate.xml

# Only start QTI boot control in the RR recovery ramdisk.
PRODUCT_COPY_FILES += \
    device/nubia/NX809J/nx809j-boot-control.rc:$(TARGET_COPY_OUT_RECOVERY)/root/system/etc/init/nx809j-boot-control.rc

$(call soong_config_set_bool,nx809j_ota,require_snapshots,true)
$(call inherit-product, device/nubia/NX809J/device.mk)
$(call inherit-product, vendor/rr/config/common_full_phone.mk)

# ZTE fingerprint init requests BigCluster. RR loads system_ext profiles last.
PRODUCT_COPY_FILES += \
    device/nubia/NX809J/cpuset/task_profiles.json:$(TARGET_COPY_OUT_SYSTEM_EXT)/etc/task_profiles.json

# Stock TxPwrAdmin checks package importance on PACKAGE_ADDED.
PRODUCT_PACKAGES += NX809JTxPwrSetup
PRODUCT_COPY_FILES += \
    device/nubia/NX809J/TxPwrSetup/users.xml:$(TARGET_COPY_OUT_SYSTEM_EXT)/etc/sysconfig/nx809j-txpwr-setup.xml

# Provide the cpuset used by the donor's init.zte.post_boot.sh.
PRODUCT_COPY_FILES += \
    device/nubia/NX809J/cpuset/nx809j-audio-cpuset.rc:$(TARGET_COPY_OUT_SYSTEM_EXT)/etc/init/nx809j-audio-cpuset.rc

# Android Auto: opt-in, NX809J_SHIP_AA=true
ifeq ($(NX809J_SHIP_AA),true)
$(call inherit-product, device/nubia/NX809J/android_auto.mk)
endif

# Power-off alarm client for NX809J.
PRODUCT_PACKAGES += \
    PowerOffAlarm
PRODUCT_COPY_FILES += \
    $(LOCAL_PATH)/PowerOffAlarm/etc/default-permissions-poweroffalarm.xml:$(TARGET_COPY_OUT_SYSTEM_EXT)/etc/default-permissions/default-permissions-poweroffalarm.xml

# Device identifiers
PRODUCT_NAME := lineage_NX809J
PRODUCT_DEVICE := NX809J
PRODUCT_BRAND := nubia
PRODUCT_MODEL := NX809J
PRODUCT_MANUFACTURER := nubia
PRODUCT_SYSTEM_NAME := NX809J

PRODUCT_GMS_CLIENTID_BASE := android-zte

BUILD_FINGERPRINT := nubia/NX809J/NX809J:16/BP2A.250605.031.A3/V11.0.16:user/release-keys

# We ship the stock NubiaCamera, not Aperture.
PRODUCT_PACKAGES := $(filter-out Aperture ApertureLensLauncher, $(PRODUCT_PACKAGES))
