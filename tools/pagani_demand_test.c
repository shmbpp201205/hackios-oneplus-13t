#include <assert.h>
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "pagani_demand.h"

static struct pkx_read_cache cache;
static uint8_t pool[PKX_STORAGE], out[PKX_SPAN*PKX_BLOCK+2], disk[1024*PKX_BLOCK];
static unsigned calls, blocks, fail;
static int fetch(uint64_t first,unsigned count,uint8_t *dst)
{
    assert(first<1024 && count && count<=1024-first && count<=16);
    ++calls;
    blocks+=count;
    if (fail) { --fail; memset(dst,0x55,count*PKX_BLOCK); return EIO; }
    memcpy(dst,disk+first*PKX_BLOCK,count*PKX_BLOCK);
    return 0;
}
static void read_check(unsigned first,unsigned count)
{
    unsigned n=count*PKX_BLOCK;
    out[0]=out[n+1]=0x77;
    assert(!pkx_small_read(&cache,1024,first,count,out+1,fetch));
    assert(!memcmp(out+1,disk+first*PKX_BLOCK,n));
    assert(out[0]==0x77 && out[n+1]==0x77);
}
int main(void)
{
    unsigned seed=77;
    for (unsigned i=0;i<sizeof disk;++i) {
        seed=1664525u*seed+1013904223u;
        disk[i]=seed>>24;
    }
    cache.bytes=pool;
    for (unsigned i=0;i<1024;i+=4) read_check(i,4);
    assert(calls==129 && blocks==1024 && cache.hits==127);
    printf("PASS sequential replay 256 requests, %u backing reads, %u blocks\n",calls,blocks);
    read_check(0,1);
    unsigned old=calls;
    fail=1;
    read_check(1,1);
    assert(calls==old+2);
    fail=2;
    assert(pkx_small_read(&cache,1024,2,1,out,fetch)==EIO);
    read_check(2,1);
    for (unsigned i=0;i<16000;i++) {
        seed=1664525u*seed+1013904223u;
        unsigned n=1+(seed>>28);
        read_check((seed>>8)%(1025-n),n);
    }
    old=calls;
    assert(pkx_small_read(&cache,1024,1023,2,out,fetch)==EINVAL);
    assert(pkx_small_read(&cache,1024,0,0,out,fetch)==EINVAL);
    assert(pkx_small_read(&cache,1024,1,17,out,fetch)==EINVAL);
    assert(pkx_small_read(&cache,UINT64_MAX,UINT64_MAX-1,3,out,fetch)==EINVAL);
    assert(old==calls);
    puts("PASS DSU data, mixed ranges, tail, replacement and failed expansion");
}
