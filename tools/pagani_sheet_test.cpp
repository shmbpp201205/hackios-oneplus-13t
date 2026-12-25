#include <cassert>
#include <cstdio>
#include <vector>
#define PKX_LIFT_TIMING 1
#include "pagani_sheet.h"
int main()
{
    std::vector<uint8_t> bg(4864u*2640,0);
    pkx_dock dock={};
    pkx_sheet test={};
    uint8_t *p=bg.data();
    auto fill=[&](unsigned v) {
        for (unsigned i=0;i<PKX_GRID;i++) {
            unsigned x=48+(i%24)*48,y=150+(i/24)*49;
            for (int c=0;c<3;c++)
                p[y*4864+x*4+c]=v+(v>0 && i%3==0 ? 60 : 0);
        }
    };
    uint64_t t=265000000;
    fill(70);
    assert(!pkx_sheet_sample(&test,&dock,p,t,1,0,0,0));
    dock.gestures=dock.motion=6; dock.n=100;
    assert(pkx_sheet_sample(&test,&dock,p,t,1,0,0,0)==1);
    assert(!pkx_sheet_sample(&test,&dock,p,t+1,2,2,t,0));
    unsigned fence=1;
    for (unsigned j=1;j<=7;j++) {
        t+=2000000;
        unsigned ready=0;
        for (unsigned i=1;i<=46;i++) {
            unsigned progress=i<20?i:20;
            fill(70+(j&1?progress:20-progress)*2);
            unsigned ok=pkx_sheet_sample(&test,&dock,p,t+16000*i,++fence,j,t,
                                            i>=22?t+16*22000:0);
            if (ok) { assert(!ready && i>=31 && ok==j+1); ++ready; }
        }
        assert(ready);
    }
    assert(!test.bad && !test.repeat && test.mask==127 && test.far==4 && test.back==3);
    assert(test.drag.count==140 && test.drag.worst==16000);
    assert(test.peak_number==1 && test.peak_move==1 && test.peak_start==32000);
    for (unsigned n=0;n<7;n++) {
        assert(test.intervals[n]==20 && test.total[n]==320000 && test.stall[n]==16000);
        assert(test.across[n]==16000);
    }
    assert(!pkx_sheet_sample(&test,&dock,p,t+900000,fence,7,t,t+300000) && test.repeat);
    fill(0);
    assert(!pkx_sheet_sample(&test,&dock,p,t+950000,++fence,7,t,t+300000) && test.bad);
    puts("PASS alternating pull-down and return, grid change, flat frame and repeated-fence rejection");
}
