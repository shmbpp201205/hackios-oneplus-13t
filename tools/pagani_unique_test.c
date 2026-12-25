#include "pagani_unique.h"
#include <stdio.h>
#include <assert.h>
struct rwa_texture { unsigned a; };
struct rwa_buffer { unsigned a; };
int main(void)
{
    struct pkx_index_set images={0},buffers={0};
    struct rwa_texture bank[257],*tex[256]={0};
    struct rwa_buffer source[257],*buf[256]={0};
    unsigned nt=0,nb=0;
    for (unsigned i=0;i<65536;i++) {
        unsigned at=(i*53)&255;
        assert(pkx_unique_texture(&images,tex,&nt,bank+at));
        assert(pkx_unique_buffer(&buffers,buf,&nb,source+at));
        assert(tex[i&255]==bank+at && buf[i&255]==source+at);
        assert(nt==nb && nt==(i<256?i+1:256));
    }
    assert(!pkx_unique_buffer(&buffers,buf,&nb,source+256));
    assert(!pkx_unique_texture(&images,tex,&nt,bank+256));
    assert(!pkx_unique_texture(&images,tex,&nt,NULL));
    assert(nt==256 && nb==256);
    for (unsigned i=0;i<512;i++) images.index[i]=257;
    assert(!pkx_unique_texture(&images,tex,&nt,bank+3));
    puts("PASS 65536 repeated bindings, collision chains, stable order, full and unrepresentable sets");
}
