#include <stdio.h>
#include <assert.h>
#include "pagani_power.h"
int main(void)
{
    struct pagani_cable s={0};
    assert(pagani_power_status(&s,1,0x11,3,-271,100)==2 && !s.connected);
    assert(pagani_power_status(&s,1,0x11,3,-376,100)==2 && s.connected);
    assert(pagani_power_status(&s,1,0x11,7,-53,100)==2 && s.connected);
    assert(pagani_power_status(&s,1,0x11,5,0,100)==4 && s.connected);
    assert(pagani_power_status(&s,1,0x11,4,400,80)==3);
    assert(pagani_power_status(&s,1,0x11,4,500,80)==1);
    assert(pagani_power_status(&s,1,0x11,7,500,80)==3);
    assert(pagani_power_status(&s,0,0x11,3,500,80)==3 && !s.connected);
    for (unsigned rt=0; rt<256; ++rt) for (unsigned stage=0; stage<8; ++stage) {
        struct pagani_cable x={0};
        for (int n=0;n<3;n++) {
            unsigned result=pagani_power_status(&x,1,rt,stage,900,70);
            assert((result==1)==(n>0 && (rt&20)==16 && stage>=1 && stage<=4));
        }
        assert(pagani_power_status(&x,1,4,3,-210,70)==2 && !x.connected);
    }
    puts("PASS: 2048 VBUS/stage combinations, two samples, net discharge, full state, invalid read and unplug");
}
