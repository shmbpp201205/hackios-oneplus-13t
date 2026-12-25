/* Compile against the pinned Mesa source directory. */
#include <stdint.h>
#include <stdio.h>
#include <stdbool.h>
#include <stdlib.h>
#include <string.h>
#include <assert.h>
typedef uintptr_t vm_address_t;
typedef size_t vm_size_t;
#define KERN_SUCCESS 0
#define mach_task_self() 1
static unsigned mode,calls;
#ifdef PKX_READ_TIMES
static uint64_t timer;
static uint64_t mach_absolute_time(void) { return ++timer; }
#endif
#ifndef PKX_MIRROR_CHUNK
#define PKX_MIRROR_CHUNK (128u*1024u)
#endif
enum { block_bytes=PKX_MIRROR_CHUNK };
static const char *base;
static size_t length;
static int vm_read_overwrite(int task,vm_address_t from,vm_size_t n,vm_address_t into,vm_size_t *got)
{
    assert(task==1 && (const char *)from>=base && (const char *)from+n<=base+length && n);
    calls++;
    *got=n;
    if (mode==1 && n>16384) return -1;
    if (mode==2 && n>16384) { *got=n-1; return 0; }
    if (mode==3 && calls>=2) return -1;
    if (mode==4 && calls>=2) { *got=0; return 0; }
    memcpy((void *)into,(const void *)from,n);
    return 0;
}
#include "pagani_stream.h"
int main(void)
{
    char *a=malloc(512*1024+64),*b=malloc(512*1024+64);
    assert(a && b);
    for (unsigned i=0;i<512*1024+64;i++) a[i]=(char)((i*401u)^(i>>5)^(i>>11));
    size_t lengths[]={0,1,7,9,67,128,241,2048,4095,16383,16384,16385,32768,
                     131071,131072,131073,262143,262144,262145,471543,524288};
    for (unsigned start=0;start<32;start++) {
        base=a+start;
        for (size_t j=0;j<sizeof(lengths)/sizeof(*lengths);j++) {
            length=lengths[j];
            const uint64_t expected=XXH3_64bits(base,length);
            for (mode=0;mode<3;mode++) {
                calls=0;
                uint64_t stamp=0;
                memset(b,0x5a,length+2);
                assert(pkx_read_mirror(base,length,&stamp,b+1));
                assert(!memcmp(base,b+1,length) && b[0]==0x5a && b[length+1]==0x5a);
                assert(stamp==expected);
                if (!mode) assert(calls==(length+block_bytes-1)/block_bytes);
                assert(pkx_read_mirror(base,length,&stamp,NULL) && stamp==expected);
            }
        }
    }
    for (mode=3;mode<=4;mode++) {
        calls=0;
        uint64_t stamp=57;
        assert(!pkx_read_mirror(base,length,&stamp,NULL));
        assert(stamp==57);
    }
    free(b);
    free(a);
#ifdef PKX_READ_TIMES
    assert(pkx_main_reader.calls && pkx_main_reader.calls==pkx_main_reader.ticks &&
           pkx_main_reader.retry && pkx_main_reader.fail==2);
#endif
    printf("PASS protected reads, %u KiB chunks, tails, short reads, lost mappings and unchanged signatures\n",
           block_bytes/1024);
}
