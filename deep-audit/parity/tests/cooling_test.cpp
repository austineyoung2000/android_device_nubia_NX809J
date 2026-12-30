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
    for (int f=0; f<=5; ++f)
        for (int c=0; c<=2; ++c)
            for (int g=0; g<=1; ++g) {
                auto x=arbitrate(false,f,false,3,c,2,2,g,true,0,2);
                assert(x.fan>=f && x.fan<=5 && x.pump==(c>0 || g));
            }
}
