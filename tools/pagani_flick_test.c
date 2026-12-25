#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "pagani_flick.h"
#include "pagani_icons.h"
static uint8_t image[4864*2640];
int main(void)
{
    for (unsigned quantum=1500;quantum<=6900;quantum+=100) {
        struct pkx_series s={0};
        for (unsigned round=0;round<2;round++) {
            unsigned presses=0,lifts=0,moves=0;
            uint64_t card=round?179000000:103000000;
            for (uint64_t now=card+8100000;now<=card+16000000;now+=quantum) {
                int e=pkx_flick_tick(&s,now,card,0,1);
                struct pkx_motion *m=round?&s.late:&s.first;
                if (e==PKX_NONE) continue;
                assert(s.round==round && m->x>=9830 && m->x<=55705);
                if (e==PKX_PRESS) {
                    assert(presses==lifts && m->x==(presses%2 ? 9830u:55705u));
                    ++presses;
                } else if (e==PKX_LIFT) {
                    assert(presses==lifts+1 && m->x==(lifts%2 ? 55705u:9830u));
                    ++lifts;
                } else {
                    assert(e==PKX_DRAG && presses==lifts+1);
                    ++moves;
                }
            }
            assert(lifts==24 && presses==lifts && moves>=168);
        }
        assert(!s.late.stopped && !s.first.stopped);
    }
    for (int i=0;i<4;i++) {
        struct pkx_series s={0};
        uint64_t now=111500000;
        assert(pkx_flick_tick(&s,now,103000000,0,1)==PKX_PRESS);
        assert(pkx_flick_tick(&s,now+(i==2?81000:8000),i==3?0:103000000,i==0,i!=1)==PKX_LIFT);
        assert(!s.first.pass && s.first.stopped);
        assert(pkx_flick_tick(&s,188000000,179000000,0,1)==PKX_NONE);
    }
    struct pkx_series t={0};
    assert(pkx_flick_tick(&t,100000000,0,0,1)==PKX_NONE);
    assert(pkx_flick_tick(&t,112000001,103000000,0,1)==PKX_NONE && t.first.stopped);
    struct pkx_tile_sample sample={0};
    assert(!pkx_tiles(&sample,image,sizeof(image)-1,110000000));
    assert(pkx_tiles(&sample,image,sizeof(image),110000000));
    assert(strlen(sample.text)==84 && !memcmp(sample.text,"AAAAAA",6));
    memset(image,255,sizeof image);
    assert(!pkx_tiles(&sample,image,sizeof image,111000000));
    sample.ms=0;
    assert(pkx_tiles(&sample,image,sizeof image,111000000) && !memcmp(sample.text,"____AP",6));
    struct pkx_run_gap run={0};
    pkx_run_gap_add(&run,2000,1000,1,0);
    pkx_run_gap_add(&run,5000,1000,1,0);
    pkx_run_gap_add(&run,27000,1000,2,1);
    pkx_run_gap_add(&run,77000,1000,3,23);
    pkx_run_gap_add(&run,200000,1000,4,24);
    assert(run.n==2 && run.worst==50000 && run.over25==2 && run.over50==1 && run.repeats==1);
    puts("PASS 2640 fast reversals, marker, IRQ, cancellation, full-size icon color and gaps");
}
