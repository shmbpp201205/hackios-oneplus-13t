#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static unsigned live,fail_next;
static void *tracked_calloc(size_t n,size_t s)
{
    if (fail_next) {
        fail_next=0;
        return NULL;
    }
    void *p=calloc(n,s);
    assert(p);
    live++;
    return p;
}
static void tracked_free(void *p)
{
    assert(p && live);
    --live;
    free(p);
}
#define calloc tracked_calloc
#define free tracked_free
#include "pagani_constants.h"
#undef calloc
#undef free

static struct pkx_constant_counts counts;
static void binding(struct pkx_constants *c,size_t size)
{
    unsigned char *p=pkx_constant_alloc(c,size,&counts);
    if (!size) {
        assert(!p);
        return;
    }
    assert(p && (p==c->local)==(size<=256));
    if (p==c->local) assert(!((uintptr_t)p%16));
    for (size_t j=0;j<size;j++) assert(p[j]==0);
    memset(p,0x5a,size);
    assert(pkx_constant_alloc(c,1,&counts)==NULL && p==c->bytes);
}
int main(void)
{
    struct pkx_constants v={0},f={0},compute={0};
    const size_t sizes[]={0,1,15,16,17,255,256,257,512,4097,16384};
    for (unsigned i=0;i<100000;i++) {
        size_t a=sizes[i%11],b=sizes[(i/11)%11];
        binding(&f,a);
        if (i%7) binding(&v,b);  /* also test first stage failure */
        binding(&compute,257);
        if (v.bytes && f.bytes) assert(v.bytes!=f.bytes);
        if (f.bytes) assert(((unsigned char *)f.bytes)[a-1]==0x5a);
        pkx_constant_close(&compute,&counts);
        pkx_constant_close(&v,&counts);
        pkx_constant_close(&f,&counts);
        pkx_constant_close(&f,&counts);
        assert(!live && counts.closed==counts.local+counts.heap);
    }
    fail_next=1;
    assert(!pkx_constant_alloc(&v,257,&counts));
    pkx_constant_close(&v,&counts);
    assert(!live && counts.failed==1 && !v.bytes && counts.local && counts.heap);
    printf("PASS %llu stage uploads, zero fill, isolation, error exits, balanced release\n",
           (unsigned long long)counts.closed);
}
