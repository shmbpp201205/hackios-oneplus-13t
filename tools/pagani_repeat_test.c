#include <stdio.h>
#include <assert.h>
#include "pagani_repeat.h"
int main(void)
{
    for (int mode=0;mode<=6;mode++) {
        struct pkx_series s={0};
        unsigned down[2]={0},lift[2]={0};
        int active=0;
        for (uint64_t now=100000000;now<=245000000;now+=4000) {
            uint64_t card=mode==1?0:104000000;
            if (now>=183000000 && mode!=2) card=mode==3?220000000:179000000;
            int physical=(mode==4 && now==155000000)||(mode==5 && now==187600000);
            int e=pkx_repeat_tick(&s,now,card,physical,mode!=6 || now!=113000000);
            if (e==PKX_PRESS) {
                assert(!active && now>=(s.round?187500000:112500000));
                active=1; ++down[s.round];
            }
            if (e==PKX_LIFT) { assert(active); active=0; ++lift[s.round]; }
            if (e==PKX_DRAG) assert(active);
        }
        assert(!active && down[0]==lift[0] && down[1]==lift[1]);
        assert(down[0]==(mode==1?0:mode==6?1:6));
        assert(down[1]==(mode==0?6:mode==5?1:0));
    }
    puts("PASS two Home-only windows, first and second marker loss, stale marker and permanent contact cancel");
}
