// SPDX-License-Identifier: Apache-2.0
// Local implementation of Lineage health AIDL v2 for NX809J; stock IHealth
// remains on vendor. No fast-charge mode mapping is asserted without stock evidence.
#include "ChargePolicy.h"

#include <aidl/vendor/lineage/health/BnChargingControl.h>
#include <aidl/vendor/lineage/health/BnFastCharge.h>
#include <aidl/vendor/lineage/health/ChargingControlSupportedMode.h>
#include <android-base/file.h>
#include <android-base/logging.h>
#include <android-base/properties.h>
#include <android-base/strings.h>
#include <android/binder_manager.h>
#include <android/binder_process.h>
#include <sys/system_properties.h>
#include <unistd.h>
#include <algorithm>
#include <chrono>
#include <cstdlib>
#include <cstdio>
#include <cstdint>
#include <mutex>
#include <string>
#include <thread>

using namespace aidl::vendor::lineage::health;
using android::base::GetBoolProperty;
using android::base::GetIntProperty;
using android::base::GetProperty;
using android::base::SetProperty;
using ndk::ScopedAStatus;
using Clock = std::chrono::steady_clock;

namespace {
constexpr char kNode[] = "/sys/class/qcom-battery/battery_charging_enabled";
constexpr char kLimit[] = "sys.rm.battery.limit_hold";
constexpr char kOwned[] = "sys.rm.battery.owned_hold";
constexpr char kBypass[] = "sys.rm.chargesep.active";
constexpr char kAllow[] = "sys.rm.chargesep.allow";
constexpr char kReapply[] = "sys.rm.chargesep.reapply";
constexpr char kGraceMs[] = "persist.sys.rm.chargesep.grace_ms";

ScopedAStatus unsupported() {
    return ScopedAStatus::fromExceptionCode(EX_UNSUPPORTED_OPERATION);
}

bool readEnabled(bool* enabled) {
    std::string value;
    if (!android::base::ReadFileToString(kNode, &value, true)) return false;
    value = android::base::Trim(value);
    if (value != "0" && value != "1") return false;
    *enabled = value == "1";
    return true;
}

bool writeEnabled(bool enabled) {
    if (!android::base::WriteStringToFile(enabled ? "1" : "0", kNode, true)) {
        PLOG(ERROR) << "NX809J charger toggle write failed";
        return false;
    }
    bool actual = false;
    if (!readEnabled(&actual) || actual != enabled) {
        LOG(ERROR) << "NX809J charger toggle not acknowledged";
        return false;
    }
    return true;
}

class ChargingControl final : public BnChargingControl {
public:
    ScopedAStatus getSupportedMode(int32_t* out) override {
        bool enabled;
        *out = readEnabled(&enabled) && access(kNode, W_OK) == 0
                ? static_cast<int32_t>(ChargingControlSupportedMode::TOGGLE)
                    | static_cast<int32_t>(ChargingControlSupportedMode::BYPASS)
                : 0;
        return ScopedAStatus::ok();
    }

    ScopedAStatus getChargingEnabled(bool* out) override {
        std::lock_guard<std::mutex> lock(mMutex);
        return readEnabled(out) ? ScopedAStatus::ok()
                : ScopedAStatus::fromExceptionCode(EX_ILLEGAL_STATE);
    }

    ScopedAStatus setChargingEnabled(bool enabled) override {
        std::lock_guard<std::mutex> lock(mMutex);
        if (!SetProperty(kLimit, enabled ? "0" : "1")) {
            return ScopedAStatus::fromExceptionCode(EX_ILLEGAL_STATE);
        }
        return reconcileLocked(true) ? ScopedAStatus::ok()
                : ScopedAStatus::fromExceptionCode(EX_ILLEGAL_STATE);
    }
    ScopedAStatus setChargingDeadline(int64_t) override { return unsupported(); }
    ScopedAStatus getChargingDeadline(int64_t*) override { return unsupported(); }
    ScopedAStatus getChargingLimit(ChargingLimitInfo*) override { return unsupported(); }
    ScopedAStatus setChargingLimit(const ChargingLimitInfo&) override { return unsupported(); }

    binder_status_t dump(int fd, const char**, uint32_t) override {
        std::lock_guard<std::mutex> lock(mMutex);
        bool enabled = false;
        bool valid = readEnabled(&enabled);
        dprintf(fd, "NX809J charge control; actual=%s limit_hold=%d bypass=%d owned=%d grace=%d\n",
                valid ? (enabled ? "enabled" : "disabled") : "unknown",
                GetBoolProperty(kLimit, false), GetBoolProperty(kBypass, false),
                GetBoolProperty(kOwned, false), Clock::now() < mGraceEnd);
        return STATUS_OK;
    }

    // Event-driven: no periodic sysfs polling or writes when nothing changes.
    // Timeout exists solely while an explicit bypass negotiation grace is active.
    void watch() {
        for (;;) {
            uint32_t serial = __system_property_area_serial();
            struct timespec timeout {};
            bool timed = false;
            {
                std::lock_guard<std::mutex> lock(mMutex);
                reconcileLocked(false);
                auto remaining = mGraceEnd - Clock::now();
                if (remaining > Clock::duration::zero()) {
                    const auto ns = std::chrono::duration_cast<std::chrono::nanoseconds>(
                            remaining).count();
                    timeout.tv_sec = ns / 1000000000LL;
                    timeout.tv_nsec = ns % 1000000000LL;
                    timed = true;
                }
            }
            uint32_t newSerial;
            __system_property_wait(nullptr, serial, &newSerial, timed ? &timeout : nullptr);
        }
    }

private:
    bool reconcileLocked(bool force) {
        const bool limit = GetBoolProperty(kLimit, false);
        const bool bypass = GetBoolProperty(kBypass, false);
        const std::string allow = GetProperty(kAllow, "");
        const std::string reapply = GetProperty(kReapply, "");
        const auto now = Clock::now();
        bool changed = !mInitialized || limit != mLastLimit || bypass != mLastBypass;
        if (!bypass) mGraceEnd = Clock::time_point{};
        if (mInitialized && bypass && !allow.empty() && allow != mLastAllow) {
            const int grace = std::clamp(GetIntProperty<int>(kGraceMs, 8000), 0, 15000);
            mGraceEnd = now + std::chrono::milliseconds(grace);
            changed = true;
        }
        if (mInitialized && reapply != mLastReapply) {
            mGraceEnd = Clock::time_point{};
            changed = true;
        }
        const bool grace = bypass && now < mGraceEnd;
        changed |= grace != mLastGrace;
        mLastLimit = limit;
        mLastBypass = bypass;
        mLastAllow = allow;
        mLastReapply = reapply;
        mLastGrace = grace;
        mInitialized = true;
        if (!changed && !force) return true;

        const bool owned = GetBoolProperty(kOwned, false);
        // On pristine boot with no requests, do not touch the stock charger at all.
        if (!owned && !limit && (!bypass || grace)) return true;
        bool enabled;
        if (!readEnabled(&enabled)) {
            LOG(ERROR) << "NX809J charger toggle unavailable";
            return false;
        }
        switch (nx809j::decide(limit, bypass, grace, owned, enabled)) {
            case nx809j::Action::NONE:
                return true;
            case nx809j::Action::ACQUIRE:
                // Mark ownership first so a same-boot service restart can release it.
                if (!owned && !SetProperty(kOwned, "1")) return false;
                if (writeEnabled(false)) return true;
                // Preserve ownership if write succeeded but readback is unavailable.
                if (!owned && readEnabled(&enabled) && enabled) SetProperty(kOwned, "0");
                return false;
            case nx809j::Action::RELEASE:
                if (!writeEnabled(true)) return false;
                return SetProperty(kOwned, "0");
            case nx809j::Action::CLEAR_OWNERSHIP:
                return SetProperty(kOwned, "0");
        }
        return false;
    }

    std::mutex mMutex;
    bool mInitialized = false;
    bool mLastLimit = false;
    bool mLastBypass = false;
    bool mLastGrace = false;
    std::string mLastAllow;
    std::string mLastReapply;
    Clock::time_point mGraceEnd{};
};

class FastCharge final : public BnFastCharge {
public:
    ScopedAStatus getSupportedFastChargeModes(int64_t* out) override {
        *out = 0;
        return ScopedAStatus::ok();
    }
    ScopedAStatus getFastChargeMode(FastChargeMode*) override { return unsupported(); }
    ScopedAStatus setFastChargeMode(FastChargeMode, FastChargeMode*) override {
        return unsupported();
    }
};
}  // namespace

int main() {
    ABinderProcess_setThreadPoolMaxThreadCount(0);
    auto charging = ndk::SharedRefBase::make<ChargingControl>();
    auto fast = ndk::SharedRefBase::make<FastCharge>();
    std::string chargingName = std::string(ChargingControl::descriptor) + "/default";
    std::string fastName = std::string(FastCharge::descriptor) + "/default";
    CHECK_EQ(AServiceManager_addService(charging->asBinder().get(), chargingName.c_str()), STATUS_OK);
    CHECK_EQ(AServiceManager_addService(fast->asBinder().get(), fastName.c_str()), STATUS_OK);
    std::thread([charging] { charging->watch(); }).detach();
    ABinderProcess_joinThreadPool();
    return EXIT_FAILURE;
}
