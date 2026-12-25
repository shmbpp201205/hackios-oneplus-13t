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
static const char *bad;
static uint64_t timer;
static uint64_t mach_absolute_time(void) {return __atomic_add_fetch(&timer,1,__ATOMIC_RELAXED);}
static int vm_read_overwrite(int task,vm_address_t src,vm_size_t n,vm_address_t dst,vm_size_t *got)
{
    assert(n && n<=PKX_MIRROR_CHUNK && task==1);
    if (bad && src==(uintptr_t)bad) { *got=n-1;return 0; }
    memcpy((void *)dst,(const void *)src,n);
    *got=n;
    return 0;
}
#include "pagani_stream.h"
#include "pagani_batch.h"
static struct pkx_batch group;
static void *worker(void *lane)
{
    pkx_batch_worker(&group,(uintptr_t)lane);
    return NULL;
}
int main(void)
{
    static char image[6*1024*1024+17];
    for (size_t i=0;i<sizeof image;i++) image[i]=(char)((i*59u)^(i>>7));
    uint64_t stamp;
    assert(pkx_read_mirror(image,sizeof image,&stamp,NULL));
    for (unsigned test=0;test<8;test++) {
        pkx_begin_jobs(&group);
        assert(!pkx_add_job(&group,0,NULL,8,0));
        assert(!pkx_add_job(&group,0,image,0,0));
        assert(!pkx_add_job(&group,0,(const char *)(UINTPTR_MAX-8),9,0));
        assert(pkx_add_job(&group,0,image,sizeof image,stamp));
        assert(!pkx_add_job(&group,0,image,1,0));
        for (unsigned i=1;i<PKX_JOB_LIMIT;i++) {
            size_t len=(i*373u%75001u)+1;
            assert(pkx_add_job(&group,i,image+i,len,XXH3_64bits(image+i,len)+(i%3==0)));
        }
        assert(!pkx_add_job(&group,512,image,1,0));
        for (unsigned i=1;i<group.n;i++)
            assert(group.job[group.order[i-1]].size>=group.job[group.order[i]].size);
        bad=test&1 ? image+223 : NULL;
        pthread_t t[PKX_LANES];
        for (size_t i=0;i<PKX_LANES;i++)
            assert(!pthread_create(t+i,NULL,worker,(void *)i));
        for (size_t i=0;i<PKX_LANES;i++) assert(!pthread_join(t[i],NULL));
        pkx_end_jobs(&group,&pkx_main_reader);
        for (unsigned i=0;i<group.n;i++) {
            assert(group.job[i].slot==i && !group.job[i].from);
            assert(group.job[i].same==(i==0 || (i%3!=0 && image+i!=bad)));
        }
    }
    assert(pkx_main_reader.fail==4);
    puts("PASS joined readers, shuffled sizes, aliases, stale and unmapped inputs, tails and limits");
}
