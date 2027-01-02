#pragma once
#include <algorithm>
namespace nx809j {
struct Cooling { int fan; bool pump; };
inline Cooling arbitrate(bool userAuto, int manualFan, bool manualPump, int curve,
                         int charge, int chargeFan, int chargeFloor,
                         bool game, bool gameAuto, int gameFan, int gameFloor) {
    int fan = userAuto ? curve : manualFan;
    if (charge == 1) fan = std::max(fan, chargeFan);
    if (charge == 2) fan = std::max(fan, std::max(curve, chargeFloor));
    if (game) fan = std::max(fan, gameAuto ? std::max(curve, gameFloor) : gameFan);
    return {std::clamp(fan, 0, 5), manualPump || charge > 0 || game};
}
// Android battery temperature is in tenths of a degree C; thermal status
// is the framework's 0..6 throttling severity. Keep the existing temperature
// breakpoints and 3 C down hysteresis, and never suppress a request if either
// event source is unavailable. Framework heat can request cooling even when
// the battery sensor itself is cool.
struct SleepThermal { int level; bool valid; };
inline SleepThermal sleepThermal(int batteryDeciC, int thermalStatus, int previous) {
    const bool batteryValid = batteryDeciC > 0 && batteryDeciC <= 1200;
    const bool statusValid = thermalStatus >= 0 && thermalStatus <= 6;
    constexpr int thresholds[] = {0, 400, 460, 540, 620, 700};
    previous = std::clamp(previous, 0, 5);
    int level = 0;
    if (batteryValid) {
        for (int i = 5; i > 0; --i) {
            if (batteryDeciC >= thresholds[i]) { level = i; break; }
        }
        if (previous > level && batteryDeciC > thresholds[previous] - 30) level = previous;
    }
    if (statusValid) level = std::max(level, std::min(thermalStatus, 5));
    if (!batteryValid || !statusValid) level = std::max(previous, level);
    return {level, batteryValid && statusValid};
}
// Screen-off power saving is an output policy, not another owner of persisted
// manual/charge/game settings. Unavailable temperature must never suppress a
// pending cooling request; retain the last hot curve until valid readings return.
inline Cooling screenIdleCooling(Cooling requested, bool enabled, bool idle,
                                 bool thermalValid, int curve) {
    if (!enabled || !idle) return requested;
    if (!thermalValid) return {std::max(requested.fan, curve), requested.pump || curve > 0};
    if (curve == 0) return {0, false};
    return {std::max(requested.fan, curve), true};
}
}
