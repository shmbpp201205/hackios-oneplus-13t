#include <cstdint>
#include <cstring>
#include <cassert>
#include <cstdio>
#include "pagani_frame_timing.h"
#include "pagani_chart.h"
static uint8_t image[2640][1216][4];
static void fill(unsigned y,unsigned x,unsigned v) {
    memset(image[y][x],(int)v,3);
}
static void marker(unsigned y,unsigned x,unsigned bits) {
    for (unsigned c=0;c<3;c++) image[y][x][c]=(bits>>c)&1 ? 245:8;
}
int main() {
    pkx_card c={};
    auto take=[&](uint64_t t){ return pkx_card_sample(&c,&image[0][0][0],t,7,10,5500,49); };
    assert(!take(999));
    const unsigned tags[4]={2,5,3,6},y[4]={1003,1214,1426,1637};
    for (unsigned j=0;j<4;j++) {
        marker(845,266+j*228,tags[j]); marker(1795,266+j*228,tags[3-j]);
        for (int x=152;x<608;x++) fill(y[j],x,j ? 128:(x/28%2)*255);
        for (int x=608;x<1064;x++) fill(y[j],x,j ?
            (x<796 ? 20:x>=876 ? 220:20+(x-796)*5/2) : (x>=836)*255);
    }
    assert(take(1000000));
    assert(c.rows[0].width==0 && c.rows[0].stripe==255 && c.rows[0].high==255 && !c.rows[0].low);
    assert(c.rows[1].width==63 && c.rows[1].stripe==0 && c.rows[1].center==120);
    assert(take(2350000) && take(2366667));
    assert(c.animation.count==1 && c.changes==0);
    for (int x=152;x<608;x++) fill(y[0],x,255-image[y[0]][x][0]);
    assert(take(2416667) && c.changes==1 && c.animation.very_late==1);
    assert(!take(2400000) && take(6060000) && c.animation.count==2);
    marker(1795,950,0);
    assert(!take(6070000));
    puts("PASS markers, raw and softened edge, stripe contrast, unchanged frames and motion time bounds");
}
