#include "pagani_transfer.h"
#include <cassert>
#include <cstdio>

int main()
{
    const uintptr_t a=0x80000000,b=a+PKX_TRANSFER_BYTES;
    const size_t bytes=PKX_TRANSFER_BYTES;
    for (unsigned off=0;off<128;off++) {
        assert(pkx_transfer_allowed(a,b+off,bytes,256,true,true)==(off%64==0));
        assert(pkx_transfer_allowed(b+off,a,bytes,256,true,true)==(off%64==0));
    }
    for (unsigned mod=0;mod<8;mod++)
        assert(pkx_transfer_allowed(a,b,bytes,(mod&4)?256:255,mod&2,mod&1)==(mod==7));
    for (unsigned off=0;off<bytes;off+=64) {
        assert(!pkx_transfer_allowed(a,a+off,bytes,256,true,true));
        assert(!pkx_transfer_allowed(a+off,a,bytes,256,true,true));
    }
    assert(!pkx_transfer_allowed(a,b,bytes-1,256,true,true));
    assert(!pkx_transfer_allowed(a,b,bytes+1,256,true,true));
    assert(!pkx_transfer_allowed(a,0,bytes,256,true,true));
    assert(!pkx_transfer_allowed(0,a,bytes,256,true,true));
    assert(!pkx_transfer_allowed(UINTPTR_MAX-63,b,bytes,256,true,true));
    assert(!pkx_transfer_allowed(a,UINTPTR_MAX-63,bytes,256,true,true));
    pkx_transfer t={};
    assert(pkx_transfer_p95(t.bin[0])==0);
    for (unsigned i=0;i<PKX_TRANSFER_WARM;i++) {
        assert(!pkx_transfer_plan(&t,true));
        pkx_transfer_finish(&t,0,true,100,950,false);
    }
    pkx_transfer warm=t;
    for (unsigned i=0;i<2*PKX_TRANSFER_PAIRS;i++) {
        assert(!pkx_transfer_plan(&t,false));
        pkx_transfer_finish(&t,0,false,20,40,false);
        unsigned plan=pkx_transfer_plan(&t,true);
        assert(plan==1+(i%4==1 || i%4==2));
        pkx_transfer_finish(&t,plan,true,100,plan==1?1126:1075,false);
    }
    assert(t.bin[0].n==512 && t.bin[1].n==512 && !t.stopped);
    assert(t.bin[0].us==512*1026 && t.bin[1].us==512*975);
    assert(pkx_transfer_p95(t.bin[0])==1050 && pkx_transfer_p95(t.bin[1])==975);
    assert(!pkx_transfer_plan(&t,true) && t.excluded==1024);
    assert(!pkx_transfer_choose(&warm) && pkx_transfer_choose(&t)==2);
    for (unsigned i=0;i<7;i++) {
        pkx_transfer slow=t;
        if (i==0) slow.bin[1].us=slow.bin[0].us;
        if (i==1) slow.bin[0].cross=1;
        if (i==2) slow.bin[1].peak=1027;
        if (i==3) slow.bin[1].slow=1;
        if (i==4) slow.bin[0].peak=slow.bin[1].peak=1800;
        if (i==5) slow.bin[1].hist[38]=0;
        if (i==6) slow.stopped=1;
        pkx_transfer_run run={};
        assert(pkx_transfer_pick(&slow,&run,true)==0 && run.decision==1);
        assert(!pkx_transfer_pick(&t,&run,true));
    }
    for (unsigned i=0;i<3;i++) {
        pkx_transfer_run run={};
        assert(!pkx_transfer_pick(&t,&run,false));
        assert(pkx_transfer_pick(&t,&run,true)==3);
        pkx_transfer_done(&t,&run,3,true,100,1075,false);
        assert(!run.stop && run.us==975 && run.n==1);
        assert(!pkx_transfer_pick(&t,&run,false));
        pkx_transfer_done(&t,&run,3,true,100,i==0?99:i==1?1900:1100,i==2);
        assert(run.stop==(i==0?1u:2u) && !pkx_transfer_pick(&t,&run,true));
        assert(t.bin[1].n==512 && t.bin[1].us==512*975);
    }
    for (unsigned fail=0;fail<4;fail++) {
        t=warm;
        for (unsigned i=0;i<128 && !t.stopped;i++) {
            unsigned p=pkx_transfer_plan(&t,true);
            unsigned duration=p==1?1000u:(fail==0?0u:fail==1?2100u:fail==2?960u:1151u);
            pkx_transfer_finish(&t,p,true,100,100+duration,p==2 && fail==2);
        }
        assert(t.stopped==(fail==0?1u:fail==3?3u:2u));
        assert(!pkx_transfer_plan(&t,true));
        if (fail==2) assert(t.bin[1].cross==1);
        if (fail==3) assert(t.bin[1].n==32);
    }
    t=warm;
    pkx_transfer_finish(&t,1,true,100,2299,true);
    assert(pkx_transfer_p95(t.bin[0])==2199 && t.bin[0].slow==1);
    puts("PASS native transfer geometry, 401280 overlaps, A/B order, timing and immediate fallback");
}
