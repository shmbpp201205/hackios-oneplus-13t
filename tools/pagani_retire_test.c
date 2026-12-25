#include <stdio.h>
#include <stdint.h>
#include <stdbool.h>
#include <assert.h>
#include <pthread.h>
#include "pagani_retire.h"
static struct pkx_retire_history h;
static uint32_t read_ticks(uint32_t f) {return pkx_retire_ticks(&h,f);}
static void *producer(void *arg)
{
    for (unsigned i=1;i<10000;i++) {
        unsigned id=500u+PKX_RETIRE_SLOTS*i;
        pkx_remember_retire(&h,1,id,100,100+i,false);
    }
    return arg;
}
int main(void)
{
    struct pkx_retire_list l={0};
    pkx_remember_retire(&h,1,1,0,19200,false);
    pkx_remember_retire(&h,1,2,100,19300,true);
    pkx_remember_retire(&h,2,3,100,19300,false);
    pkx_remember_retire(&h,1,4,100,90,false);
    pkx_remember_retire(&h,1,5,100,UINT64_MAX,false);
    pkx_remember_retire(&h,1,6,100,100,false);
    for (unsigned i=0;i<=6;i++) assert(!read_ticks(i));
    unsigned ticks[]={19200,160000,160001,192000};
    for (unsigned i=0;i<4;i++) {
        unsigned id=i+17;
        pkx_remember_frame(&l,id);
        pkx_remember_frame(&l,id);
        pkx_remember_frame(&l,id-1);
        pkx_remember_retire(&h,1,id,0xfffffff0ull,0xfffffff0ull+ticks[i],false);
    }
    struct pkx_retire_summary s=pkx_retire_collect(&l,read_ticks);
    assert(l.n==4 && s.n==4 && s.mean==6917 && s.peak==10000 && s.over==2);
    pkx_remember_retire(&h,1,PKX_RETIRE_SLOTS+17,100,19200,false);
    assert(!read_ticks(17) && pkx_retire_collect(&l,read_ticks).n==3);
    for (unsigned i=0;i<650;i++) pkx_remember_frame(&l,1000+i);
    assert(l.n==PKX_RETIRE_SAMPLES && pkx_retire_collect(&l,read_ticks).n==3);
    pthread_t worker;
    assert(!pthread_create(&worker,NULL,producer,NULL));
    for (unsigned i=1;i<10000;i++) {
        unsigned value=read_ticks(500u+PKX_RETIRE_SLOTS*i);
        assert(!value || value==i);
    }
    assert(!pthread_join(worker,NULL));
    assert(read_ticks(500u+PKX_RETIRE_SLOTS*9999u)==9999u);
    puts("PASS GMU timestamp conversion, exact fence match, context rejection, delays and slot reuse");
}
