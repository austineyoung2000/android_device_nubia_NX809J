#include "../../../tools/hwcontrol/cooling_policy.h"
#include <cassert>
int main() {
    using nx809j::arbitrate;
    // Manual settings remain independent of automatic owners.
    auto p = arbitrate(false, 3, false, 0, 0, 3, 2, false, false, 0, 2);
    assert(p.fan==3 && !p.pump);
    p=arbitrate(true, 5, false, 1, 0, 3, 2, false, false, 0, 2);
    assert(p.fan==1 && !p.pump);
    // Charge auto minimum, simultaneous game fixed speed, then charge ends.
    p=arbitrate(false,0,false,1,2,3,2,true,false,4,2);
    assert(p.fan==4 && p.pump);
    p=arbitrate(false,0,false,1,0,3,2,true,false,4,2);
    assert(p.fan==4 && p.pump);
    p=arbitrate(false,0,false,1,0,3,2,false,false,4,2);
    assert(p.fan==0 && !p.pump);
    p=arbitrate(false,5,true,1,1,2,2,true,true,0,2);
    assert(p.fan==5 && p.pump);
    p=arbitrate(true,0,false,5,0,0,2,true,true,0,2);
    assert(p.fan==5 && p.pump);
    // BatteryService temperature (tenths C), and thermal-status callbacks.
    auto state=nx809j::sleepThermal(350,0,0);
    assert(state.valid && state.level==0);
    state=nx809j::sleepThermal(400,0,0);
    assert(state.valid && state.level==1);
    state=nx809j::sleepThermal(380,0,1);
    assert(state.level==1);
    state=nx809j::sleepThermal(370,0,1);
    assert(state.level==0);
    state=nx809j::sleepThermal(350,3,0);
    assert(state.valid && state.level==3);
    state=nx809j::sleepThermal(-1000,0,3);
    assert(!state.valid && state.level==3);
    state=nx809j::sleepThermal(410,-1,0);
    assert(!state.valid && state.level==1);
    // Screen-off policy never rewrites the owner's request, even with fixed fan and pump.
    p=arbitrate(false,5,true,0,1,3,2,true,false,4,2);
    auto off=nx809j::screenIdleCooling(p,true,true,true,0);
    assert(off.fan==0 && !off.pump);
    auto warm=nx809j::screenIdleCooling(p,true,true,true,2);
    assert(warm.fan==5 && warm.pump);
    auto wake=nx809j::screenIdleCooling(p,true,false,true,0);
    assert(wake.fan==5 && wake.pump);
    auto disabled=nx809j::screenIdleCooling(p,false,true,true,0);
    assert(disabled.fan==5 && disabled.pump);
    auto unavailable=nx809j::screenIdleCooling(p,true,true,false,0);
    assert(unavailable.fan==5 && unavailable.pump);
    auto noRequest=nx809j::Cooling{0,false};
    auto heat=nx809j::screenIdleCooling(noRequest,true,true,true,3);
    assert(heat.fan==3 && heat.pump);
    auto unknownHot=nx809j::screenIdleCooling(noRequest,true,true,false,3);
    assert(unknownHot.fan==3 && unknownHot.pump);
    auto cool=nx809j::screenIdleCooling(noRequest,true,true,true,0);
    assert(cool.fan==0 && !cool.pump);
    for (int f=0; f<=5; ++f)
        for (int c=0; c<=2; ++c)
            for (int g=0; g<=1; ++g) {
                auto x=arbitrate(false,f,false,3,c,2,2,g,true,0,2);
                assert(x.fan>=f && x.fan<=5 && x.pump==(c>0 || g));
            }
}
