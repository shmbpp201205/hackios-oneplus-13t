#include <cstdint>
#include <cassert>
#include <cstdio>
#include "pagani_wait.h"
int main()
{
    pkx_wait_sum sum{};
    auto us=[](uint64_t x){return x*5/96;};
    pkx_wait_marks valid{192,192+96*287,192+96*290,192+96*509,true};
    uint64_t end=valid.finished+96;
    for (unsigned i=0;i<2000;i++) {
        valid.sync=(i&1)==0;
        pkx_measure_wait(sum,valid,96,end,us);
    }
    assert(sum.n==2000 && sum.synced==1000 && sum.lock==10000 &&
           sum.fence==2000*287*5 && sum.cache==1000*219*5);
    for (unsigned i=0;i<5;i++) {
        pkx_wait_marks bad=valid;
        switch (i) {
        case 0:bad.locked=95;break;
        case 1:bad.waited=bad.locked-1;break;
        case 2:bad.unlocked=bad.waited-1;break;
        case 3:bad.finished=bad.unlocked-1;break;
        case 4:bad.finished=end+1;break;
        }
        pkx_measure_wait(sum,bad,96,end,us);
    }
    pkx_measure_wait(sum,valid,96,UINT64_C(6000000000),us);
    pkx_measure_wait(sum,{},96,end,us);
    assert(sum.n==2000);
    puts("PASS surface lock, completion wait, cache sync, stale and missing clock samples");
}
