#include "pagani_pull.h"
#include <assert.h>
#include <stdio.h>
int main(void)
{
    for (unsigned mode=0;mode<=6;mode++) {
        struct pkx_pull p={0};
        unsigned n=0,lifts=0,drags=0,prior=0;
        for (uint64_t t=215000000;t<299000000;t+=4000) {
            unsigned approved=mode==1 ? 0 : mode==2 && n ? 1 : p.index+1;
            int gesture=pkx_pull_tick(&p,t,mode==3?0:179000000,approved,
                (mode==4 && t==252000000) || (mode==5 && t==270160000),
                !(mode==6 && t==270040000));
            if (gesture==PKX_PRESS) {
                assert(!drags && n==lifts && t>=270000000);
                assert(p.x==(n%2?32768u:58982u) && p.y==(n%2?65207u:328u));
                ++n;
            }
            if (gesture==PKX_DRAG) {
                assert(n==lifts+1 && (n%2?p.y>prior:p.y<prior));
                ++drags;
            }
            if (gesture==PKX_LIFT) {
                assert(n==lifts+1 && drags>0);
                if (mode<5) assert(p.y==(n%2?45875u:29491u));
                drags=0;
                ++lifts;
            }
            prior=p.y;
        }
        assert(n==lifts && n==(mode==0?7:mode==2||mode>=5?1:0));
    }
    struct pkx_pull p={0};
    assert(pkx_pull_tick(&p,270000000,180000000,1,0,1)==PKX_PRESS);
    assert(pkx_pull_tick(&p,270090000,180000000,1,0,1)==PKX_LIFT && p.stop);
    puts("PASS guarded edge pulls, no taps, state mismatch, real contact, missing marker and late wake");
}
