#include "pagani_retained.h"
#include <stdio.h>
#include <assert.h>
int main(void)
{
    const char buffer[257]={0};
    assert(pkx_surface_extent(buffer,257,buffer,257));
    assert(!pkx_surface_extent(0,4,0,4));
    assert(!pkx_surface_extent(buffer,0,buffer,0));
    assert(!pkx_surface_extent(buffer,256,buffer+1,256));
    assert(!pkx_surface_extent(buffer,255,buffer,256));
    assert(!pkx_surface_extent((const void *)(UINTPTR_MAX-7),8,(const void *)(UINTPTR_MAX-7),8));
    for (unsigned i=0;i<32;i++) {
        assert(pkx_retained_match(i&1,i&2,i&4,i&8,5,(i&16)?5:6)==(i==23));
    }
    puts("PASS retained surface lifetime, exact length, pending write and stale copy");
}
