// SPDX-License-Identifier: Apache-2.0
#pragma once

namespace nx809j {
// Only release a hold the RR controller itself acquired. A stock-disabled
// charger is not ours to enable. An explicit limit always wins over bypass grace.
enum class Action { NONE, ACQUIRE, RELEASE, CLEAR_OWNERSHIP };
constexpr Action decide(bool limitHold, bool bypass, bool grace, bool owned, bool enabled) {
    const bool hold = limitHold || (bypass && !grace);
    if (hold) return enabled ? Action::ACQUIRE : Action::NONE;
    if (!owned) return Action::NONE;
    return enabled ? Action::CLEAR_OWNERSHIP : Action::RELEASE;
}
}  // namespace nx809j
