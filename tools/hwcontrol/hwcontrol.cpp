// NX809J hwcontrol — RedMagic auto-fan daemon (system_ext coredomain).
//
// Coredomain-clean work only: reads thermal zones and publishes effective fan/pump
// requests separately from the user's saved manual controls. vendor_init (redmagic_hw_arm.rc) does the actual
// /sys/kernel/fan write off that property — a coredomain can't write the vendor-
// labelled hardware nodes. RGB / edge-reject / triggers / haptics are likewise
// applied by vendor_init off the persist.sys.rm.* props the app sets.

#include <android-base/properties.h>
#include <android-base/file.h>
#include <android-base/logging.h>
#include <unistd.h>
#include <algorithm>
#include <string>
#include <cstdlib>
#include <fstream>
#include "cooling_policy.h"

using android::base::GetBoolProperty;
using android::base::GetProperty;
using android::base::SetProperty;
using android::base::ReadFileToString;

namespace {

// ---- fan-ring RGB follows the auto fan ----
//
// Lights the fan ring only while the automatic fan is actually spinning, so the ring is a
// readout of "the phone is cooling itself" rather than static decoration.
//
// We do NOT write persist.sys.rm.led.fan: that is the user's own Lighting setting, and
// clobbering it would lose their colour the first time the fan spun (the same mistake
// ChargeCooling documents for persist.sys.fan.level). Instead we publish a request pair and
// let vendor_init drive the LED, exactly like chargecool.active -- on release it re-writes
// the user's value, so there is no saved state to drift.
constexpr char kFollowProp[]  = "persist.sys.rm.fan_rgb_follow";
constexpr char kActiveProp[]  = "persist.sys.rm.fan_rgb.active";
constexpr char kValueProp[]   = "persist.sys.rm.fan_rgb.value";
constexpr char kUserLedProp[] = "persist.sys.rm.led.fan";
// Do Not Disturb lights-out. RedMagicControl (QuietLights) owns this: 1 while DND is active and
// the user's switch is on. Every LED trigger in redmagic_hw_arm.rc is chained on "=0", so an
// UNSET property (first boot after the update, before the app has run once -- it is not
// directBootAware) would keep every zone dark until first unlock. vendor_init may not set
// rm_ctrl_prop, so we seed the 0 here; the app corrects it once it starts.
constexpr char kQuietProp[]   = "persist.sys.rm.lights_quiet";
// Encoding is 0x<pos><eee><ccc> -- the same string the settings app writes. Fan ring is
// position 3, effect 002 = constant, and colours 101-108 are the multi-colour RGB presets,
// which ship for the fan ring only (aw_fan*_10{1..8}.bin).
constexpr char kOnEffect[]      = "002";        // constant: a plain "it is on" effect
constexpr char kFallbackValue[] = "0x3002101";  // constant + RGB 1, used only if nothing is set

// What to light the ring with.
//
// Three cases, in order:
//   1. The zone is already set to something lit -> use it verbatim, effect and all.
//   2. The zone has a colour but its effect is Off (000) -> keep THEIR colour and substitute a
//      constant effect. Turning the zone off in the Lighting tab is a statement about the idle
//      ring, not a request to discard the colour, and the previous code threw the colour away
//      and fell back to red -- a user with RGB 3 selected got red, which is not what they asked
//      the ring to be.
//   3. Nothing usable stored -> an RGB preset, not red.
std::string fanRingValue() {
    const std::string v = GetProperty(kUserLedProp, "");
    const bool wellFormed = v.size() == 9 && v.rfind("0x", 0) == 0;
    if (!wellFormed) return kFallbackValue;
    if (v.compare(3, 3, "000") != 0) return v;                  // already lit
    return v.substr(0, 3) + kOnEffect + v.substr(6, 3);          // their colour, made visible
}

// Only sensors a fan can actually do something about: the SoC complexes and the battery.
//
// Verified on hardware 2026-08-20 at idle: cpu-*/gpuss-*/ddr sat at 28-29 C and batt2-therm at
// 34 C, while pmih010x_lite_tz -- a PMIC rail -- read 66 C. Chasing that rail would hold the fan
// at level 4 permanently on a cold phone, which is not a fan controller, just noise.
bool isFanRelevantZone(const std::string& type) {
    static const char* kPrefixes[] = { "cpu-", "cpuss", "cpullc", "gpuss", "nsp", "ddr", "batt" };
    for (const char* pfx : kPrefixes) {
        if (type.rfind(pfx, 0) == 0) return true;   // starts_with
    }
    return false;
}

// Hottest REAL sensor, in degrees C.
//
// Not every thermal_zone is a thermometer. On this device cpu-hw-trip-0 and cpu-hw-trip-1 are
// trip-point pseudo-zones that report a constant 105000 (105 C). Taking a naive max over all
// zones therefore always returned 105, which pins the fan at level 5 forever -- verified on
// hardware 2026-08-20, where the real sensors read 29-37 C at idle.
//
// So: skip any zone whose type contains "trip", and ignore implausible readings. A genuine skin
// or CPU sensor on this phone does not sit above 95 C; anything that does is a threshold
// constant, not a temperature.
int readMaxTempC() {
    int maxm = 0;
    for (int z = 0; z < 40; z++) {
        const std::string base = "/sys/class/thermal/thermal_zone" + std::to_string(z);

        std::string type;
        if (!ReadFileToString(base + "/type", &type)) continue;
        while (!type.empty() && (type.back() == '\n' || type.back() == '\r')) type.pop_back();

        if (type.find("trip") != std::string::npos) {
            continue;                       // trip-point pseudo-zone, not a sensor
        }
        if (!isFanRelevantZone(type)) {
            continue;                       // PMIC rails etc. -- not what a fan can influence
        }

        std::string t;
        if (!ReadFileToString(base + "/temp", &t)) continue;
        int mv = atoi(t.c_str());
        if (mv >= 95000) continue;          // threshold constant, not a real reading
        if (mv > maxm) maxm = mv;
    }
    return maxm / 1000;
}

// Median of the last few polls. A single core jumps from 33 to 70+ C for a few milliseconds on
// any small burst of work, and a poll that lands on it used to start the fan at level 5 on a cold,
// idle phone, then stop it 2 s later, all night long. Real heat lasts: more than half the window
// has to be hot, so the fan reacts within about 8 s and ignores the spikes.
constexpr size_t kTempWindow = 7;   // polls, 2 s apart

int steadyTempC(int now) {
    static int ring[kTempWindow];
    static size_t next = 0, filled = 0;
    if (now < 0) {
        next = filled = 0;
        return -1;
    }
    ring[next] = now;
    next = (next + 1) % kTempWindow;
    if (filled < kTempWindow) filled++;
    int v[kTempWindow];
    std::copy(ring, ring + filled, v);
    std::sort(v, v + filled);
    return v[(filled - 1) / 2];
}

// Lowest temperature (C) for each fan level; index = level.
constexpr int kLevelMinC[] = {0, 40, 46, 54, 62, 70};
constexpr int kDownMarginC = 3;

int curveLevel(int c) {
    for (int l = 5; l > 0; --l) {
        if (c >= kLevelMinC[l]) return l;
    }
    return 0;
}

std::string g_skinTempPath;
int ReadSkinTempC() {
  if (g_skinTempPath.empty()) {
    g_skinTempPath = "-";  // sentinel: searched, not found
    for (int i = 0; i < 200; i++) {
      std::string base = "/sys/class/thermal/thermal_zone" + std::to_string(i);
      std::ifstream tf(base + "/type");
      if (!tf.good()) break;  // no more zones
      std::string type;
      std::getline(tf, type);
      if (type == "skin-msm-therm") { g_skinTempPath = base + "/temp"; break; }
    }
  }
  if (g_skinTempPath == "-") return -1;
  std::ifstream f(g_skinTempPath);
  long milli;
  if (!(f >> milli)) return -1;
  return static_cast<int>(milli / 1000);  // QCOM thermal zones report millidegrees
}

}  // namespace

int main() {
    LOG(INFO) << "hwcontrol: started (NX809J request arbiter)";
    if (GetProperty(kQuietProp, "").empty()) SetProperty(kQuietProp, "0");
    int lastCurve = 0;
    int lastSleepCurve = 0;
    bool gameBefore = false;
    int cooldownTicks = 0;
    for (;;) {
        using android::base::GetIntProperty;
        const bool idle = GetBoolProperty("sys.rm.screen_idle", false);
        const bool idleEnabled = GetBoolProperty("persist.sys.rm.screen_idle_cooling", true);
        const bool thermalIdle = idle && idleEnabled;
        const bool perf = GetBoolProperty("sys.rm.game_perf", false);
        const bool gameEnabled = GetBoolProperty("persist.sys.rm.gamecool", true);
        const bool game = perf && gameEnabled;
        if (!gameEnabled) cooldownTicks = 0;
        else if (game) cooldownTicks = 0;
        else if (gameBefore) {
            cooldownTicks = GetIntProperty("persist.sys.rm.gameperf.cooldown_max_s", 120, 0, 600) / 2;
        }
        gameBefore = game;
        if (cooldownTicks > 0 && !thermalIdle) {
            const int skin = ReadSkinTempC();
            const int target = GetIntProperty("persist.sys.rm.gameperf.cooldown_c", 39, 20, 90);
            if (skin < 0 || skin <= target) cooldownTicks = 0;
        }
        const bool gameCooling = game || cooldownTicks > 0;
        if (cooldownTicks > 0) --cooldownTicks;
        const int charge = GetIntProperty("persist.sys.rm.chargecool.active", 0, 0, 2);
        const bool userAuto = GetBoolProperty("persist.sys.rm.fan_auto", true);
        const std::string gameFan = GetProperty("persist.sys.rm.gamecool.fan", "auto");
        const bool gameAuto = gameCooling && gameFan == "auto";
        const bool chargeAuto = charge == 2;
        const bool anyAuto = userAuto || gameAuto || chargeAuto;
        bool thermalValid = false;
        if (thermalIdle) {
            // No thermal-zone reads while the screen sleeps. RedMagicControl
            // updates these volatile values only from existing battery broadcasts
            // and the Android thermal-status callback. No alarm or new poller.
            const int batteryDeciC = GetIntProperty("sys.rm.screen_battery_temp", -1000);
            const int thermalStatus = GetIntProperty("sys.rm.screen_thermal_status", -1);
            const auto sleep = nx809j::sleepThermal(batteryDeciC, thermalStatus, lastSleepCurve);
            thermalValid = sleep.valid;
            lastSleepCurve = sleep.level;
            lastCurve = 0;
            steadyTempC(-1);
        } else if (anyAuto) {
            lastSleepCurve = 0;
            // Preserve the original screen-on automatic fan curve.
            int c = steadyTempC(readMaxTempC());
            int lvl = curveLevel(c);
            if (lastCurve > 0 && lvl < lastCurve && c > kLevelMinC[lastCurve] - kDownMarginC)
                lvl = lastCurve;
            lastCurve = lvl;
        } else {
            lastCurve = lastSleepCurve = 0;
            steadyTempC(-1);
        }
        const int curve = thermalIdle ? lastSleepCurve : lastCurve;
        const auto requested = nx809j::arbitrate(
            userAuto, GetIntProperty("persist.sys.fan.level", 0, 0, 5),
            GetIntProperty("persist.sys.cooling.level", 0, 0, 3) > 0,
            curve, charge,
            GetIntProperty("persist.sys.rm.chargecool.fan", 3, 0, 5),
            GetIntProperty("persist.sys.rm.chargecool.floor", 2, 0, 5),
            gameCooling, gameAuto,
            GetIntProperty("persist.sys.rm.gamecool.fan", 0, 0, 5),
            GetIntProperty("persist.sys.rm.gamecool.floor", 2, 0, 5));
        const auto effective = nx809j::screenIdleCooling(
            requested, idleEnabled, idle, thermalValid, curve);
        auto publish = [](const char* key, const std::string& value) {
            if (GetProperty(key, "") != value && !SetProperty(key, value))
                LOG(WARNING) << "hwcontrol: property publish failed: " << key;
        };
        publish("sys.rm.hw.fan", std::to_string(effective.fan));
        publish("sys.rm.hw.pump", effective.pump ? "1" : "0");
        publish("sys.rm.hw.touch", std::to_string(perf
                ? GetIntProperty("persist.sys.rm.gametouch.rate", 4, 0, 4) : 0));
        const bool ring = anyAuto && effective.fan > 0 && GetBoolProperty(kFollowProp, true);
        if (ring) publish(kValueProp, fanRingValue());
        publish(kActiveProp, ring ? "1" : "0");
        usleep(2 * 1000 * 1000);
    }
    return 0;
}
