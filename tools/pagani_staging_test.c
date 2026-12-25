#include "pagani_staging.h"
#include <assert.h>
#include <stdio.h>

static uint64_t direct(const char *bytes,size_t size)
{
    uint64_t h=0xcbf29ce484222325ull,word;
    size_t i=0;
    for (;i+8<=size;i+=8) {
        memcpy(&word,bytes+i,8);
        h=(h^word)*0x100000001b3ull;
    }
    for (;i<size;i++) h=(h^(unsigned char)bytes[i])*0x100000001b3ull;
    return h;
}
int main(void)
{
    char image[16384+32];
    for (unsigned i=0;i<sizeof(image);i++) image[i]=(char)(11u*i^(i>>3));
    for (unsigned offset=0;offset<16;offset++) {
        const char *p=image+offset;
        for (size_t n=0;n<9000;n++) assert(direct(p,n)==pkx_staged_hash(p,n));
        for (size_t n=16370;n<16399;n++) assert(direct(p,n)==pkx_staged_hash(p,n));
    }
    puts("PASS staging hash equivalence across pitch, alignment, tail and page boundaries");
}
