#include "pagani_gap.h"
#include <stdio.h>
#include <assert.h>
#include <initializer_list>

/* Replay a range of late wakes on every phase of the measured panel.
 * Sleep and the final precision wait have independent scheduling error. */
static void wake_test()
{
    unsigned trials=0;
    for (unsigned start: {0u,2037u,2748u}) {
        pkx_gap g={};
        g.start=start;
        g.span=680;
        assert(pkx_gap_lead_entry(&g)==64);
        for (unsigned raw=0;raw<=65535;++raw) {
            const bool invalid=raw<PKX_FIRST || raw>=PKX_FIRST+PKX_CYCLE;
            assert(pkx_gap_resample(&g,raw,false,12,23,16800)==invalid);
            assert(!pkx_gap_resample(&g,raw,true,12,23,16800));
            assert(!pkx_gap_resample(&g,raw,false,12,11,16800));
            assert(!pkx_gap_resample(&g,raw,false,12,16812,16800));
            unsigned entry=PKX_CYCLE;
            if (invalid) {
                assert(pkx_gap_lead(&g,raw,false,&entry)<0);
                assert(entry==PKX_CYCLE);
            }
        }
        pkx_gap empty={};
        assert(!pkx_gap_resample(&empty,0,false,0,0,16800));
        for (unsigned phase=0; phase<PKX_CYCLE; ++phase) {
            for (unsigned late: {0u,20u,80u,160u,240u,300u}) {
                unsigned us=0,entered=PKX_CYCLE;
                bool ok=false;
                for (unsigned a=0;a<10;++a) {
                    const unsigned delta=(us*PKX_CYCLE+4153)/8307;
                    const unsigned pos=(phase+delta)%PKX_CYCLE;
                    const unsigned line=PKX_FIRST+(pos+start)%PKX_CYCLE;
                    const int wait=pkx_gap_lead(&g,line,pos>=g.span,&entered);
                    assert(wait>=0 && wait<8400);
                    if (!wait) {
                        assert(pos==entered && pos<=64 && g.span-pos>=PKX_COPY_GUARD);
                        ok=true;
                        break;
                    }
                    assert(entered==PKX_CYCLE);
                    if (wait>=1800) us+=1000*((wait-800)/1000)+late;
                    else if (unsigned sleep=pkx_sleep_part(wait)) us+=sleep+late;
                    else {
                        assert(wait<=PKX_LAST_US);
                        us+=wait+late/10;
                    }
                }
                assert(ok && us<=16800);
                ++trials;
            }
            unsigned scratch=PKX_CYCLE;
            assert(pkx_gap_lead(&g,PKX_FIRST+phase,true,&scratch)>0 && scratch==PKX_CYCLE);
        }
    }
    assert(trials==49500);
}

int main()
{
    wake_test();
    pkx_gap edge={};
    for (unsigned i=0;i<2750;i++)
        pkx_gap_observe(&edge,2640+i,i<1980 || i>2720);
    assert(edge.seen==2750 && !edge.bad && pkx_gap_fit(&edge));
    pkx_gap_observe(&edge,5390,false);
    assert(edge.bad==1 && !pkx_gap_fit(&edge));
    unsigned checked=0;
    for (unsigned start=0;start<PKX_CYCLE;start+=3) {
        pkx_gap g={};
        for (unsigned i=0;i<1024;i++) {
            unsigned line=(61+379*i)%PKX_CYCLE;
            unsigned pos=(line+PKX_CYCLE-start)%PKX_CYCLE;
            pkx_gap_observe(&g,PKX_FIRST+line,pos>=780);
        }
        assert(pkx_gap_fit(&g));
        for (unsigned i=0;i<PKX_CYCLE;i++) {
            unsigned pos=(i+PKX_CYCLE-start)%PKX_CYCLE;
            int delay=pkx_gap_wait(&g,PKX_FIRST+i,pos>=780);
            assert(0<=delay && delay<8310);
            if (delay==0) assert(pkx_gap_wait(&g,PKX_FIRST+i,true)==-1);
            unsigned predict=(pos+(delay*PKX_CYCLE+4153)/8307)%PKX_CYCLE;
            assert(predict>=16 && predict+PKX_COPY_GUARD<780);
            int early=pkx_gap_target(&g,PKX_FIRST+i,pos>=780,true);
            assert(early>=0 && early<=delay && (!early)==(!delay));
            unsigned target=(pos+(early*PKX_CYCLE+4153)/8307)%PKX_CYCLE;
            assert(target>=16 && target+PKX_COPY_GUARD<780);
            int busy=pkx_gap_target(&g,PKX_FIRST+i,true,true);
            assert(busy>0 && busy<=9000);
            unsigned recheck=(i+(busy*PKX_CYCLE+4153)/8307)%PKX_CYCLE;
            assert(!pkx_gap_target(&g,PKX_FIRST+recheck,false,true));
            assert(pkx_gap_target(&g,PKX_FIRST+recheck,true,true)>0);
            int strict=pkx_gap_narrow(&g,PKX_FIRST+i,pos>=780);
            assert(strict>=0 && strict<8400);
            if (!strict) assert(!early && !delay && pos+PKX_COPY_GUARD<780);
            unsigned at=(i+(strict*PKX_CYCLE+4153)/8307)%PKX_CYCLE;
            assert((at+PKX_CYCLE-g.start)%PKX_CYCLE<=32);
            assert(!pkx_gap_narrow(&g,PKX_FIRST+at,false));
            assert(pkx_gap_narrow(&g,PKX_FIRST+at,true)>0);
            ++checked;
        }
        assert(pkx_gap_wait(&g,PKX_FIRST+PKX_CYCLE,false)==-1);
        assert(pkx_gap_target(&g,PKX_FIRST+PKX_CYCLE,false,true)==-1);
        assert(pkx_gap_wait(&g,0,false)==-1);
        pkx_gap_observe(&g,5400,false);
        assert(!pkx_gap_fit(&g));
        assert(pkx_gap_wait(&g,PKX_FIRST+start,false)==-1);
        assert(pkx_gap_target(&g,PKX_FIRST+start,false,true)==-1);
        assert(pkx_gap_narrow(&g,PKX_FIRST+start,false)==-1);
    }
    pkx_gap short_gap={};
    short_gap.span=PKX_COPY_GUARD+15;
    short_gap.start=2745;
    unsigned arrived=999;
    assert(pkx_gap_lead_entry(&short_gap)==15);
    assert(pkx_gap_lead(&short_gap,PKX_FIRST+10,false,&arrived)==0 && arrived==15);
    assert(pkx_gap_lead(&short_gap,PKX_FIRST+11,false,&arrived)>0);
    assert(pkx_gap_lead(&short_gap,0,false,&arrived)==-1);
    assert(pkx_gap_entry(&short_gap)==15);
    assert(!pkx_gap_narrow(&short_gap,PKX_FIRST+10,false));
    assert(pkx_gap_narrow(&short_gap,PKX_FIRST+11,false)>0);
    assert(pkx_gap_narrow(&short_gap,PKX_FIRST+10,true)>0);
    assert(pkx_gap_narrow(&short_gap,PKX_FIRST+PKX_CYCLE,false)<0);
    short_gap.start=PKX_CYCLE;
    assert(pkx_gap_lead(&short_gap,PKX_FIRST,false,&arrived)==-1);
    assert(pkx_gap_narrow(&short_gap,PKX_FIRST,false)<0);
    for (unsigned period: {0u,1u,5u,35u,48u}) {
        pkx_gap g={};
        for (unsigned i=0;i<PKX_CYCLE;i++)
            pkx_gap_observe(&g,PKX_FIRST+i,i*PKX_BUCKETS/PKX_CYCLE>=period);
        assert(!pkx_gap_fit(&g));
    }
    printf("PASS %u DSI phases, active transfer, missing line and stalled link\n",checked);
}
