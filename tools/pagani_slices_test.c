#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdbool.h>
#include <stdlib.h>
#include <string.h>
#include <pthread.h>
typedef uintptr_t vm_address_t;
typedef size_t vm_size_t;
#define KERN_SUCCESS 0
#define mach_task_self() 1
#define PKX_READ_TIMES 1
#define PKX_MIRROR_CHUNK 32768u
#define PKX_LANES 4
static const char *fault;
static uint64_t timer;
static uint64_t mach_absolute_time(void)
{
    return __atomic_add_fetch(&timer,1,__ATOMIC_RELAXED);
}
static int vm_read_overwrite(int task,vm_address_t address,vm_size_t n,
                             vm_address_t dst,vm_size_t *got)
{
    assert(n && n<=PKX_MIRROR_CHUNK && task==1);
    if (fault && address<=(uintptr_t)fault && (uintptr_t)fault-address<n) {
        *got=n-1;
        return 0;
    }
    memcpy((void *)dst,(const void *)address,n);
    *got=n;
    return KERN_SUCCESS;
}
#include "pagani_stream.h"
#include "pagani_batch.h"
#include "pagani_slices.h"
static struct pkx_batch jobs;
static struct pkx_split plan;
static void *runner(void *lane)
{
    pkx_slice_worker(&plan,(uintptr_t)lane);
    return NULL;
}
static uint64_t execute(unsigned lanes)
{
    assert(pkx_prepare_parts(&plan,&jobs));
    pthread_t t[PKX_LANES];
    for (unsigned i=0;i<lanes;i++)
        assert(!pthread_create(&t[i],NULL,runner,(void *)(uintptr_t)i));
    for (unsigned i=0;i<lanes;i++) assert(!pthread_join(t[i],NULL));
    uint64_t count=pkx_finish_parts(&plan);
    assert(!plan.batch && !pkx_finish_parts(&plan));
    pkx_end_jobs(&jobs,&pkx_main_reader);
    return count;
}
static uint64_t reference(const char *from,size_t size)
{
    if (size<1048576 || size>33554432) return XXH3_64bits(from,size);
    uint64_t parts[64];
    size_t n=0;
    for (size_t i=0;i<size;i+=524288) {
        size_t bytes=size-i<524288?size-i:524288;
        parts[n++]=XXH3_64bits(from+i,bytes);
    }
    return XXH3_64bits_withSeed(parts,8*n,size);
}
int main(void)
{
    static char image[33554432+39],copy[sizeof image+1];
    for (size_t i=0;i<sizeof image;i++) image[i]=(char)(i*131u^(i>>5)^(i>>21));
    const size_t lens[]={1,17,32767,32768,32769,524288,1048575,1048576,1048577,
                         1572864,2097157,10190848,33554431,33554432,33554433};
    char *src=image+21;
    uint64_t h=0;
    assert(!pkx_sliced_read(NULL,1048576,&h,NULL));
    assert(!pkx_sliced_read(src,1048576,NULL,NULL));
    assert(!pkx_sliced_read((void *)(UINTPTR_MAX-1),1048576,&h,NULL));
    assert(!pkx_sliced_read(src,1048576,&h,(void *)(UINTPTR_MAX-1)));
    for (unsigned i=0;i<sizeof(lens)/sizeof(*lens);i++) {
        size_t n=lens[i];
        copy[n]=97;
        assert(pkx_sliced_read(src,n,&h,copy));
        assert(h==reference(src,n) && !memcmp(src,copy,n) && copy[n]==97);
        pkx_begin_jobs(&jobs);
        assert(pkx_add_job(&jobs,0,src,n,h));
        assert(pkx_add_job(&jobs,1,src,43,reference(src,43)));
        assert(execute(1+i%PKX_LANES)==(pkx_parts(n)==1?0:n));
        assert(jobs.job[0].same && jobs.job[1].same);
    }
    const size_t n=5*PKX_SLICE_BYTES+17;
    h=reference(src,n);
    for (unsigned piece=0;piece<6;piece++) {
        for (int which=0;which<4;which++) {
            size_t ix=piece*PKX_SLICE_BYTES;
            if (which==1) ix=piece==5 ? n-1 : ix+PKX_SLICE_BYTES-1;
            if (which<2) src[ix]^=1;
            if (which==2) fault=src+ix;
            uint64_t test=42;
            bool result=pkx_sliced_read(src,n,&test,NULL);
            assert(result==(which!=2));
            if (which==2) assert(test==42);
            else assert((test==h)==(which==3));
            pkx_begin_jobs(&jobs);
            assert(pkx_add_job(&jobs,0,src,13,reference(src,13)));
            assert(pkx_add_job(&jobs,2,src,n,h));
            assert(pkx_add_job(&jobs,5,src,n,h^7));
            assert(execute(PKX_LANES)==(which==3?n:0));
            assert(jobs.job[0].same==!(which==2 && !piece));
            assert(jobs.job[1].same==(which==3) && !jobs.job[2].same);
            if (which<2) src[ix]^=1;
            fault=NULL;
        }
    }
    /* Even previous matching stamps cannot satisfy an incomplete join. */
    pkx_begin_jobs(&jobs);
    assert(pkx_add_job(&jobs,0,src,n,h));
    assert(!execute(0) && !jobs.job[0].same);
    pkx_begin_jobs(&jobs);
    for (unsigned j=0;j<16;j++) assert(pkx_add_job(&jobs,j,src,33554432,h));
    assert(pkx_prepare_parts(&plan,&jobs) && plan.count==1024);
    assert(pkx_add_job(&jobs,16,src,1,h));
    assert(!pkx_prepare_parts(&plan,&jobs) && !plan.batch);
    pkx_end_jobs(&jobs,&pkx_main_reader);
    assert(pkx_main_reader.fail>0);
    puts("PASS split readers, full-byte reference, changed edges, tails, failed joins, overflow and 1-4 lanes");
}
