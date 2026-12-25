#include <assert.h>
#include <stdio.h>
#include "pagani_ownership.h"
#include "pagani_mirror.h"
int main(void)
{
    for (unsigned seq=0;seq<65536;seq++) {
        unsigned char state=PKX_UNKNOWN;
        unsigned created=0,attached=0;
        bool exposed=false;
        for (unsigned i=0;i<8;i++) {
            switch (seq>>(2*i)&3) {
                case 1: if (attached) exposed=true; ++created; pkx_owner_observe(&state,true); break;
                case 2: ++attached; pkx_owner_attach(&state); break;
                case 3: exposed=true; pkx_owner_observe(&state,false); break;
            }
            bool valid=created==1 && attached==1 && !exposed;
            assert(pkx_owner_sole(state,true,true)==valid);
            assert(!pkx_owner_sole(state,true,false) && !pkx_owner_sole(state,false,true));
            struct pkx_mirror_state m={.private_copy=pkx_owner_sole(state,true,true)};
            assert(!pkx_mirror_matches(&m,false,true,true,42));
            pkx_mirror_after(&m,false,true,true,42);
            assert(pkx_mirror_matches(&m,false,true,true,42)==valid);
            assert(!pkx_mirror_matches(&m,false,true,true,43));
            assert(!pkx_mirror_matches(&m,true,true,true,42));
            assert(!pkx_mirror_matches(&m,false,true,false,42));
        }
    }
    puts("mirror lifetime, direct access, aliases and change detection OK");
}
