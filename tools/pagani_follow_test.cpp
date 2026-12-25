#include <stdint.h>
#include <stdio.h>
#include <cassert>
#include <cstring>
#define PKX_FOLLOW 1
#include "pagani_frame_timing.h"
#include "pagani_material.h"
static uint8_t buf[2640][1216][4];
int main()
{
    int tags[]={2,5,3,6};
    for (int j=0;j<4;j++)
        for (int k=0;k<3;k++) {
            buf[845][266+228*j][k]=((tags[j]>>k)&1)*255;
            buf[1795][266+228*j][k]=((tags[3-j]>>k)&1)*255;
        }
    for (int freeze=0;freeze<2;freeze++) {
        pkx_material_motion m={};
        for (int edge=794;edge<=878;edge++) {
            for (int x=152;x<1064;x++) {
                memset(buf[1003][x],x<608?((x/28+edge)%2)*255:(x>=edge)*255,3);
                for (int i=0;i<3;i++) {
                    int d=x-(freeze && i==2?836:edge);
                    memset(buf[i==0?1214:i==1?1426:1637][x],
                           x<608?120:d<-50?20:d>50?220:120+d*2,3);
                }
            }
            pkx_motion_check(&m,&buf[0][0][0]);
        }
        const pkx_follow &z=m.follow;
        assert(!z.invalid && z.n==85 && z.xmax-z.xmin==84);
        assert(z.emin[0]==256 && z.emax[0]==256 && z.absolute[1]==0);
        assert(m.soft[2]==85);
        assert(z.ymax[2]-z.ymin[2]==(freeze?0:84));
        assert(z.emax[2]-z.emin[2]==(freeze?84:0));
        assert(z.absolute[2]==(freeze?1806:0));
    }
    pkx_follow z={};
    unsigned y[]={850,850,0};
    pkx_follow_check(&z,820,y);
    pkx_follow_check(&z,0,y);
    assert(z.invalid==2 && !z.n);
    puts("PASS moving raw edge, tracking and frozen blur with equal spatial softness");
}
