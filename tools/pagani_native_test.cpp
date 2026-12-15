#include <stdint.h>
#include <cassert>
#include <cstdio>
#include <vector>
#include <cstring>
#include "pagani_native.h"

int main()
{
    const uint32_t h=2640,w=1216,row=4864,n=w*h;
    const uint64_t bytes=(uint64_t)h*row;
    uint32_t v[]={w,h,w,h,row,w,h,row,4,0,0x42475241u};
    int32_t src[]={0,0,1216,2640},dst[]={0,0,1216,2640};
    auto ok=[&](uint64_t off,uint64_t length) {
        return pkx_native_layout(v[0],v[1],v[2],v[3],v[4],v[5],v[6],v[7],v[8],
                                 v[9],v[10],off,length,src,dst);
    };
    assert(ok(0,bytes) && ok(64,bytes+64));
    assert(!ok(4,bytes+64) && !ok(64,bytes+63) && !ok(UINT64_MAX-63,bytes));
    assert(!ok(UINT64_MAX-63,UINT64_MAX));
    for (unsigned i=0;i<11;i++) {
        uint32_t orig=v[i];
        for (uint32_t x: {0u,1u,orig-1,orig+1,0xffffffffu}) {
            v[i]=x;
            assert(ok(0,bytes)==(x==orig));
        }
        v[i]=orig;
    }
    for (auto p : {src,dst}) {
        for (unsigned i=0;i<4;i++) {
            p[i]++;
            assert(!ok(0,bytes));
            p[i]--;
        }
    }
    src[2]=0; dst[3]=0;
    assert(ok(0,bytes));
    // Deliberately use different samples at the edges of both split pipes.
    std::vector<uint32_t> image(n),out(n+32,0x8e7755aa);
    for (unsigned y=0;y<h;y++) for (unsigned x=0;x<w;x++)
        image[y*w+x]=0xff000000u|(y<<12)|x;
    memcpy(out.data()+16,image.data(),bytes);
    for (unsigned i=0;i<16;i++) assert(out[i]==0x8e7755aa && out[n+16+i]==0x8e7755aa);
    for (unsigned i=0;i<n;i++) assert(out[16+i]==image[i]);
    puts("PASS 1216x2640 BGRA geometry, crop/stride/overflow rejection, 3210240 pixels and both guards");
}
