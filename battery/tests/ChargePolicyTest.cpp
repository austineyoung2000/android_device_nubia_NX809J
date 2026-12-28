// SPDX-License-Identifier: Apache-2.0
#include "../ChargePolicy.h"
#include <cassert>
using nx809j::Action;
using nx809j::decide;
int main() {
    // No RR request: never enable a stock-disabled charger.
    assert(decide(false, false, false, false, false) == Action::NONE);
    assert(decide(false, false, false, false, true) == Action::NONE);
    assert(decide(true, false, false, false, true) == Action::ACQUIRE);
    assert(decide(false, true, false, false, true) == Action::ACQUIRE);
    // User charge limit always wins over bypass negotiation grace and release.
    assert(decide(true, true, true, true, false) == Action::NONE);
    assert(decide(true, true, true, true, true) == Action::ACQUIRE);
    assert(decide(true, false, false, true, false) == Action::NONE);
    // Explicit release of a RR-owned hold.
    assert(decide(false, true, true, true, false) == Action::RELEASE);
    assert(decide(false, false, false, true, false) == Action::RELEASE);
    assert(decide(false, false, false, true, true) == Action::CLEAR_OWNERSHIP);
    assert(decide(false, true, false, false, false) == Action::NONE);
    assert(decide(false, false, false, false, false) == Action::NONE);
}
