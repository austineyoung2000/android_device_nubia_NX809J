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

# Experimental Pixel Essentials. Keep the Nubia device identity and native HALs.
TARGET_ENABLE_RR_PIXEL_NX809J_EXPERIMENTAL ?= true
ifeq ($(TARGET_ENABLE_RR_PIXEL_NX809J_EXPERIMENTAL),true)
TARGET_ENABLE_RR_PIXEL_AUDIO := true
TARGET_ENABLE_RR_PIXEL_NETWORK := true
TARGET_ENABLE_RR_PIXEL_INDICATORS := true
TARGET_ENABLE_RR_PIXEL_SATURATION := true
TARGET_ENABLE_RR_PIXEL_COLOR_PRESETS := true
# Pixel Essentials also checks for the required Android System Intelligence package.
TARGET_ENABLE_RR_PIXEL_LIVE_TRANSLATE := true
$(call inherit-product-if-exists, vendor/pixel-essentials/nx809j-colors.mk)
endif

# Keep the stock vibration patterns, adaptive services and panel controls separate.
TARGET_ENABLE_RR_PIXEL_HAPTICS := false
TARGET_ENABLE_RR_PIXEL_ADAPTIVE := false
TARGET_ENABLE_RR_PIXEL_AUTO_HBM := false
TARGET_ENABLE_RR_PIXEL_THERMALS := false

$(call inherit-product, device/nubia/NX809J/device.mk)
$(call inherit-product, vendor/rr/config/common_full_phone.mk)

# Android Auto: opt-in, NX809J_SHIP_AA=true
ifeq ($(NX809J_SHIP_AA),true)
$(call inherit-product, device/nubia/NX809J/android_auto.mk)
endif

# Power-off alarm client (see evolution_NX809J.mk for the background)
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
