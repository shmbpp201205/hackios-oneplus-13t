#include <cassert>
#include <cstdio>
#include <cstdint>
#include <cstring>
#include "pagani_frame_timing.h"
#include "pagani_material.h"
static uint8_t buf[2640][1216][4];
int main()
{
    auto p=&buf[0][0][0];
    auto a=pkx_background(p);
    assert(a.n==168 && a.black==a.n && a.range==0 && !a.lit && a.bins==1);
    for (unsigned y=0;y<2640;y++)
        for(auto &b:buf[y]) {b[0]=255; b[1]=y/11; b[2]=0;}
    auto g=pkx_background(p);
    assert(g.black==0 && g.chroma==168 && g.range>100 && g.bins>10);
    pkx_material_motion m={};
    pkx_motion_check(&m,p);
    assert(m.n==0 && m.invalid==1);
    const int tags[]={2,5,3,6};
    for(int j=0;j<4;j++) {
        for(int k=0;k<3;k++) {
            buf[845][266+228*j][k]=((tags[j]>>k)&1)*255;
            buf[1795][266+228*j][k]=((tags[3-j]>>k)&1)*255;
        }
    }
    for(int frame=0;frame<40;frame++) {
        for(int x=152;x<1064;x++) {
            memset(buf[1003][x],x<608?((x/28+frame)%2)*255:(x>=836)*255,3);
            memset(buf[1214][x],x<608?124:x<796?20:x>=876?220:20+(x-796)*5/2,3);
            memset(buf[1426][x],(x>=836)*255,3);
            memset(buf[1637][x],120,3);
        }
        pkx_motion_check(&m,p);
    }
    assert(m.n==40 && m.changed==39 && m.soft[0]==40 && m.cut[1]==40 && m.flat[2]==40);
    puts("PASS margin statistics and moving calibration card: filtered, sharp, flat and invalid");
}
