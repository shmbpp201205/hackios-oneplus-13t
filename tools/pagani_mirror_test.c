#include <assert.h>
#include <stdio.h>
#include "pagani_mirror.h"
int main(void)
{
    for (unsigned i=0;i<64;i++) {
        struct pkx_mirror_state state={.stamp=99,.private_copy=(i&1)!=0,.valid=(i&2)!=0};
        bool pending=i&4,uploaded=i&8,readable=i&16;
        uint64_t stamp=(i&32)?99:100;
        assert(pkx_mirror_matches(&state,pending,uploaded,readable,stamp)==(i==59));
        pkx_mirror_after(&state,pending,uploaded,readable,stamp);
        assert(pkx_mirror_matches(&state,false,true,true,stamp)==((i&29)==25));
        assert(!pkx_mirror_matches(&state,false,true,true,stamp+1));
        pkx_mirror_expose(&state);
        pkx_mirror_after(&state,false,true,true,stamp);
        assert(!pkx_mirror_matches(&state,false,true,true,stamp));
    }
    puts("PASS producer change, failed read, pending write, one-way MTLBuffer exposure and private-only mirror reuse");
}
