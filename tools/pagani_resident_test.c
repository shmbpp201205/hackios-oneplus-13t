#include "pagani_resident.h"
#include <pthread.h>
#include <stdio.h>
#include <assert.h>

static struct pkx_backing shared;
static void *stress(void *arg)
{
    (void)arg;
    struct pkx_charge b={0};
    for (unsigned i=0;i<50000;i++) {
        pkx_acquire(&shared,&b,16u<<20,i&1);
        assert(pkx_used(&shared)>=(16u<<20));
        pkx_release(&shared,&b,16u<<20);
    }
    return NULL;
}
int main(void)
{
    struct pkx_backing a={0},other={0};
    struct pkx_charge b={0},c={0},view={0};
    const uint64_t unit=128u<<20;
    pkx_release(&a,&view,unit);
    assert(!pkx_acquire(&a,&b,unit,true));
    assert(!pkx_acquire(&a,&b,unit,true));
    assert(a.images==unit && pkx_used(&a)==unit);
    pkx_release(&a,&b,unit);
    pkx_release(&a,&b,unit);
    assert(!pkx_used(&a) && !pkx_used(&other));
    assert(!pkx_park(&a,&b,unit,unit-1));
    assert(pkx_park(&a,&b,unit,unit));
    assert(!pkx_park(&a,&b,unit,2*unit));
    assert(!pkx_acquire(&a,&b,unit,true) && !pkx_used(&a));
    pkx_acquire(&a,&c,unit,true);
    pkx_release(&a,&c,unit);
    assert(!pkx_park(&a,&c,unit,unit));
    pkx_unpark(&a,&b,unit);
    pkx_unpark(&a,&b,unit);
    assert(!a.spares && !pkx_used(&a));
    assert(pkx_acquire(&a,&b,40*unit,true));
    assert(pkx_acquire(&a,&c,31*unit,false));
    assert(pkx_used(&a)==71*unit && a.images==40*unit);
    pkx_release(&a,&b,40*unit);
    pkx_release(&a,&c,31*unit);
    assert(!pkx_park(&a,&c,unit,unit));
    assert(!pkx_acquire(&a,&b,40*unit,true));
    pkx_release(&a,&b,40*unit);
    assert(!pkx_used(&a) && !a.images);
    pthread_t threads[8];
    for (unsigned i=0;i<8;i++) assert(!pthread_create(threads+i,NULL,stress,NULL));
    for (unsigned i=0;i<8;i++) assert(!pthread_join(threads[i],NULL));
    assert(!pkx_used(&shared) && !shared.images);
    puts("PASS active Adreno backing, image spares, imports, >4 GiB, 400000 concurrent lifetimes");
}
