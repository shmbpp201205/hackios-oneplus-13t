/* A serial FNV chain must not read one word at a time from a write-combined
 * mapping. Copy a small block into normal memory, then hash the same words
 * in the same order as AIR. Preserve the byte-wise tail for odd pitches. */
#pragma once
#include <stddef.h>
#include <stdint.h>
#include <string.h>
static inline uint64_t pkx_staged_hash(const char *bytes,size_t size)
{
    uint64_t h=0xcbf29ce484222325ull,word;
    uint64_t scratch[512] __attribute__((aligned(64)));
    while (size>=8) {
        size_t block=size>sizeof(scratch)?sizeof(scratch):size&~(size_t)7;
        memcpy(scratch,bytes,block);
        for (size_t i=0;i<block;i+=8) {
            memcpy(&word,(char *)scratch+i,8);
            h=(h^word)*0x100000001b3ull;
        }
        bytes+=block; size-=block;
    }
    for (size_t i=0;i<size;++i) h=(h^(unsigned char)bytes[i])*0x100000001b3ull;
    return h;
}
