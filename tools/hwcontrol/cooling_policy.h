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
}
