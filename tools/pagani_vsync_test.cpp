#include "pagani_vsync.h"
#include <cassert>
#include <cstdio>
#include <initializer_list>

int main()
{
    unsigned n=0;
    for (uint64_t p : {8308u,159514u,199392u,8308000u}) {
        uint64_t t=p*20;
        for (unsigned line=0;line<PKX_CYCLE;line++) {
            uint64_t now=t+p*line/PKX_CYCLE;
            for (unsigned read : {0u,1u,4u,9u}) {
                uint64_t end=now+p*read/1000;
                uint64_t when=pkx_next_refresh(now,end,t,PKX_FIRST+line,p);
                assert(when>=end+p/16 && when<=end+2*p);
                assert(when>=t+p/2);
                uint64_t wrap=when>t+p+p/2?t+2*p:t+p;
                assert(when+1>=wrap && when<=wrap+(end-now)/2+1);
                ++n;
            }
        }
        assert(pkx_next_refresh(t,t,t,PKX_FIRST,p)==t+p);
        assert(pkx_next_refresh(t,t,0,PKX_FIRST-1,p)==0);
        assert(pkx_next_refresh(t,t,0,PKX_FIRST+PKX_CYCLE,p)==0);
        assert(!pkx_next_refresh(t,t-1,0,PKX_FIRST,p));
        assert(!pkx_next_refresh(t,t+p/50,0,PKX_FIRST,p));
        assert(!pkx_next_refresh(t,t,t+p,PKX_FIRST,p));
        assert(!pkx_next_refresh(UINT64_MAX-p,UINT64_MAX-p,0,PKX_FIRST,p));
        /* A slightly early callback must advance a full frame. */
        assert(pkx_next_refresh(t-1,t-1,t,PKX_FIRST+PKX_CYCLE-1,p)>=t+p-1);
        /* An outlier may skip a frame but must converge on the next wrap,
         * not leave a lasting error in future phase. */
        assert(pkx_next_refresh(t+3*p,t+3*p,t,PKX_FIRST,p)==t+4*p);
    }
    std::printf("PASS %u panel deadlines, early and late callbacks, counter loss and clock wrap\n",n);
}
