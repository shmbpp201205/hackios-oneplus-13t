/* Replay the two system-volume caches in the same order as ufs_read. */
#include <assert.h>
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#define PKX_RELAY 1
#include "pagani_pages.h"
static struct pkx_pages pkx_pages;
#include "pagani_demand.h"
#include "pagani_handoff.h"

static struct pkx_read_cache reads;
static uint8_t pages[PKX_PAGE_SLOTS*PKX_PAGE_BYTES], slots[PKX_STORAGE];
static uint8_t result[PKX_BLOCK*PKX_SPAN], disk[1024*PKX_BLOCK];
static unsigned locks, requests, blocks, fail;

static int fetch(uint64_t first, unsigned n, uint8_t *dest)
{
    assert(n && n<=PKX_SPAN && first<1024 && n<=1024-first);
    ++requests;
    blocks+=n;
    if (fail) {
        --fail;
        memset(dest,0xee,n*PKX_BLOCK);
        return EIO;
    }
    memcpy(dest,disk+first*PKX_BLOCK,n*PKX_BLOCK);
    return 0;
}

static int read_system(unsigned first,unsigned count)
{
    if (!pkx_pages_transfer(&pkx_pages,first,count,result,0)) {
        ++locks;
        int error=pkx_small_read(&reads,1024,first,count,result,fetch);
        if (error) return error;
        pkx_pages_transfer(&pkx_pages,first,count,result,1);
    }
    assert(!memcmp(result,disk+first*PKX_BLOCK,count*PKX_BLOCK));
    return 0;
}

int main(void)
{
    assert(pkx_boot_window(5,5,0,29245000,0,1));
    assert(pkx_boot_window(6,5,1,29504000,0,0));
    assert(!pkx_boot_window(7,5,2,29504001,0,0));
    assert(!pkx_boot_window(5,5,0,29245000,1,1));
    assert(!pkx_boot_window(5,5,0,35000000,0,1));
    assert(!pkx_boot_window(6,5,0,29245000,0,1));
    assert(!pkx_boot_window(9,9,0,29245000,0,1));
    assert(!pkx_boot_match(362,0xd0609a1d57919c29ULL));
    assert(!pkx_boot_match(361,0xd0609a1d57919c28ULL));
    assert(pkx_boot_match(362,0xd0609a1d57919c28ULL));

    unsigned seed=71;
    for (unsigned i=0;i<sizeof(disk);++i) {
        seed=1664525u*seed+1013904223u;
        disk[i]=seed>>24;
    }
    reads.bytes=slots;
    pkx_pages.data=pages;
    for (unsigned i=0;i<1024;i+=4) assert(!read_system(i,4));
    assert(requests==129 && blocks==1024 && locks==129 && pkx_pages.ahead_hits==127);
    printf("PASS 256 sequential requests, %u mailbox locks, %u backing reads, %u blocks\n",
           locks,requests,blocks);
    memset(&pkx_pages,0,sizeof(pkx_pages));
    memset(&reads,0,sizeof(reads));
    reads.bytes=slots;
    pkx_pages.data=pages;
    assert(!read_system(0,4));
    fail=1;
    assert(!read_system(4,4));
    assert(!fail && !pkx_pages_transfer(&pkx_pages,8,4,result,0));
    fail=2;
    assert(read_system(8,4)==EIO && !fail);
    assert(!pkx_pages_transfer(&pkx_pages,8,4,result,0));
    assert(!pkx_pages_transfer(&pkx_pages,12,4,result,0));
    pkx_pages.slot[16].busy=1;
    assert(!read_system(12,4));
    pkx_pages.slot[16].busy=0;
    assert(!pkx_pages_transfer(&pkx_pages,16,4,result,0));
    assert(!pkx_pages_transfer(&pkx_pages,17,4,result,0));
    assert(!pkx_pages.ahead_hits);
    assert(!read_system(16,4));
    for (unsigned i=0;i<16000;++i) {
        seed=1664525u*seed+1013904223u;
        unsigned n=1+(seed>>28);
        assert(!read_system((seed>>8)%(1025-n),n));
    }
    puts("PASS five-swap logo window, failed expansion, retry, busy slot, partial hits and mixed reads");
}
