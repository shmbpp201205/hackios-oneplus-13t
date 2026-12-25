#include <assert.h>
#include <stdio.h>
#include "pagani_motion.h"
int main(void)
{
    struct pkx_motion s={0};
    unsigned events[4]={0},last=0;
    for (uint64_t now=100000000;now<=125000000;now+=4000) {
        int e=pkx_motion_tick(&s,now,104000000,0,1);
        events[e]++;
        if (e) {
            assert(s.x>=9830 && s.x<=55705 && now>=112500000);
            if(e==PKX_DRAG) assert(s.pass&1 ? s.x>last : s.x<last);
            if(e==PKX_LIFT) assert(now-s.start==400000);
            last=s.x;
        }
    }
    assert(events[1]==6 && events[2]==294 && events[3]==6);
    for(int i=0;i<4;i++){
        s=(struct pkx_motion){0};
        assert(pkx_motion_tick(&s,112500000,0,0,1)==PKX_NONE);
        assert(pkx_motion_tick(&s,112500000,104000000,0,1)==PKX_PRESS);
        uint64_t next=i==0 ? 112600000 : i==1 ? 112490000 : 112504000;
        assert(pkx_motion_tick(&s,next,104000000,i==2,i!=3)==PKX_LIFT);
        assert(pkx_motion_tick(&s,116000000,104000000,0,1)==PKX_NONE && s.stopped);
    }
    puts("PASS six bounded drags and permanent cancellation on IRQ, late wakeup, clock reversal or lost guard");
}
