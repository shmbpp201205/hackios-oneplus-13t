#include "pagani_reclaim.h"
#include <assert.h>
#include <limits.h>
#include <stdio.h>
int main(void)
{
    struct pkx_watermarks r=pkx_reclaim_targets(16384,500000,1500,2000);
    assert(r.low==4096 && r.goal==5120);
    for (unsigned page=4096;page<=65536;page*=2) {
        for (unsigned n=0;n<=1048576;n+=887) {
            for (unsigned low=1;low<=8200;low+=97) {
                unsigned goal=low+501;
                struct pkx_watermarks w=pkx_reclaim_targets(page,n,low,goal);
                assert(w.low>=low && w.goal>=goal && w.low<w.goal);
                if (page!=16384 || n<163840 || low>=4096 || goal>=5120)
                    assert(w.low==low && w.goal==goal);
                else assert(w.low==4096 && w.goal==5120 && w.goal<=n/32);
            }
        }
    }
    assert(pkx_reclaim_targets(0,UINT_MAX,2,3).low==2);
    assert(pkx_reclaim_targets(16384,UINT_MAX,4,3).goal==3);
    assert(pkx_reclaim_targets(16384,UINT_MAX,0,3).low==0);
    puts("PASS 16 KiB graphics guest, earlier ordinary pageout, small and unknown layouts unchanged");
}
