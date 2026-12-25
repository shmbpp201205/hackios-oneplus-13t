#include <cassert>
#include <cstdint>
#include <cstdio>
#include <initializer_list>
#include "pagani_deadline.h"

int main()
{
    constexpr unsigned budget=33000;
    for (unsigned elapsed=0;elapsed<=2*budget;++elapsed) {
        unsigned step=pkx_poll_us(elapsed,0,budget);
        assert(step<=200);
        if (elapsed>=budget) assert(step==0);
        else assert(step && elapsed+step<=budget);
    }
    assert(!pkx_poll_us(UINT64_MAX,0,budget));
    assert(!pkx_poll_us(0,165,budget));
    assert(!pkx_poll_us(0,0,0));
    for (unsigned pause: {0u,1u,832u,18000u,145000u}) {
        unsigned elapsed=0,polls=0;
        while (unsigned step=pkx_poll_us(elapsed,polls,budget)) {
            ++polls;
            elapsed+=step+pause;
        }
        assert(elapsed>=budget && elapsed-budget<=pause && polls<=165);
        if (pause>=budget) assert(polls==1);
        if (!pause) assert(polls==165);
    }
    std::puts("PASS elapsed deadline, late wakes, poll cap and clock reversal");
}
