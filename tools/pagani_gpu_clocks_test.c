#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
static uint32_t regs[0x9800/4];
static unsigned writes;
static uint32_t pkx_cc_read(uint32_t off) { assert(off<0x9800 && !(off&3)); return regs[off/4]; }
static void pkx_cc_write(uint32_t off,uint32_t val)
{
    assert((pkx_cc_read(off)^val)==1u && !(val&1u));
    regs[off/4]=val;
    ++writes;
}
#include "pagani_gpu_clocks.h"
int main(void)
{
    struct pkx_votes v={0};
    for (unsigned bits=0;bits<4096;bits++) {
        for (unsigned i=0;i<12;i++) regs[pkx_branches[i]/4]=0x88000000|((bits>>i)&1u);
        assert(pkx_clock_before(&v) && !pkx_clock_before(&v));
        for (unsigned i=0;i<12;i++) regs[pkx_branches[i]/4]=0x08000003;
        writes=0;
        assert(pkx_clock_restore(&v) && writes==12u-__builtin_popcount(bits));
        for (unsigned i=0;i<12;i++) assert(pkx_cc_read(pkx_branches[i])==(0x08000002|((bits>>i)&1u)));
    }
    for (unsigned j=0;j<12;j++) {
        uint32_t *reg=&regs[pkx_branches[j]/4];
        *reg=UINT32_MAX;
        assert(!pkx_clock_before(&v) && v.count==0);
        *reg=1u;
        assert(pkx_clock_before(&v));
        *reg=0;
        assert(!pkx_clock_restore(&v));
        *reg=1u;
        assert(pkx_clock_restore(&v));
    }
    puts("PASS 4096 GPUCC vote combinations, changed status, bad read and lost inherited votes");
}
