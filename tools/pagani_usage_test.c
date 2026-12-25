#include <assert.h>
#include <stdio.h>
#include "pagani_usage.h"

int main(void)
{
    for (unsigned i=0;i<0x80000;++i) {
        const unsigned real=pkx_storage_usage(i);
        assert((real&0xfffcffffu)==(i&0xfffcffffu));
        assert(!(real&~i) && real==pkx_storage_usage(real));
        if (!(i&7) || (i&0xfffcffe8u)) assert(real==i);
        else assert(real==(i&23));
    }
    assert(pkx_storage_usage(0x10005)==5);
    assert(pkx_storage_usage(0x80010005)==0x80010005);
    puts("PASS 24B119 texture usage hints and unknown-bit rejection");
}
