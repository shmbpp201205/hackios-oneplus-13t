#include <stdint.h>
#include <cassert>
#include <cstdio>
#include "pagani_frame_timing.h"
int main() {
    pkx_pacing s={};
    auto frame=[&](uint64_t t,uint64_t d,uint64_t m,uint64_t u){
        pkx_present_sample(&s,t,d,m,u,208,930,778,33);
    };
    frame(11000,10000,0,0);
    frame(35000,10000,0,31000);
    assert(!s.drag.count && !s.release.count);
    frame(150000,120000,140000,31000);
    frame(166667,120000,165000,31000);
    frame(288000,120000,284000,31000);
    frame(310000,120000,284000,300000);
    frame(460000,120000,284000,300000);
    frame(461000,120000,284000,300000);
    assert(s.drag.count==2 && s.drag.sum==138000 && s.drag.very_late==1);
    assert(s.first_wait_n==1 && s.first_wait_sum==30000);
    assert(s.drag.wait==416 && s.drag.gpu==1860 && s.drag.copy==1556 && s.drag.queued==66);
    assert(s.release.count==1 && s.release.sum==22000);
    assert(pkx_percentile(&s.drag,50)==17 && pkx_percentile(&s.drag,95)==101);
    frame(490000,470000,480000,300000);
    frame(510000,470000,501000,300000);
    assert(s.drag.count==3 && s.drag.worst==121333 && s.first_wait_n==2);
    frame(516000,470000,550000,300000);
    frame(503000,470000,501000,300000);
    assert(s.drag.count==3 && pkx_percentile(&s.drag,50)==20);
    puts("PASS motion, idle separation, long frames, timestamp reversal, release, percentile bounds");
}
