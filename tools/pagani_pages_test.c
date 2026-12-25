#include <stdint.h>
#include <assert.h>
#include <string.h>
#include <stdio.h>
#include <pthread.h>
#include "pagani_pages.h"
static uint8_t storage[PKX_PAGE_BYTES*PKX_PAGE_SLOTS];
static struct pkx_pages p={.data=storage};
static void *exercise(void *arg) {
    unsigned seed=(unsigned)(uintptr_t)arg;
    uint8_t src[65536],dst[65536];
    for(unsigned j=0;j<5000;j++) {
        seed=seed*1664525u+1013904223u;
        unsigned at=(seed>>12)%32+2048*(seed%4),n=1+seed%16;
        for(unsigned i=0;i<n;i++) memset(src+i*4096,((at+i)*19+(at>>11))&255,4096);
        assert(pkx_pages_transfer(&p,at,n,src,1));
        if(pkx_pages_transfer(&p,at,n,dst,0)) assert(!memcmp(src,dst,n*4096));
    }
    return NULL;
}
int main(void){
    uint8_t data[4096]={1}; pthread_t t[6];
    assert(!pkx_pages_transfer(&p,0,1,data,0));
    assert(!pkx_pages_transfer(&p,UINT64_MAX,1,data,1));
    assert(!pkx_pages_transfer(&p,0,17,data,1));
    assert(pkx_pages_transfer(&p,0,1,data,1));
    p.slot[0].busy=1;assert(!pkx_pages_transfer(&p,0,1,data,0));p.slot[0].busy=0;
    memset(data,0,sizeof data);assert(pkx_pages_transfer(&p,0,1,data,0)&&data[0]==1);
    for(uintptr_t i=0;i<6;i++) assert(!pthread_create(&t[i],NULL,exercise,(void*)i));
    for(unsigned i=0;i<6;i++) assert(!pthread_join(t[i],NULL));
    puts("PASS concurrent lookups, collisions, overflow, busy slots and misses");
}
