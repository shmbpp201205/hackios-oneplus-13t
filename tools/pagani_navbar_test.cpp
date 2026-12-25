#include <cstdio>
#include <cstdint>
#include <cassert>
#include <cstring>
#include "pagani_frame_timing.h"
#define PKX_NAV_ARC 1
#define PKX_NAV_RIM 1
#include "pagani_navbar.h"
static uint8_t pic[2640][1216][4];
static void tag(unsigned x,unsigned y,unsigned mask)
{
    for (unsigned b=0;b<3;++b) pic[y][x][b]=(mask>>b&1u)*255;
}
static void button(unsigned slot,unsigned tone,unsigned cx=114)
{
    memset(pic,slot?0:238,sizeof pic);
    const unsigned tags[]={2,5,3,6};
    for (unsigned i=0;i<4;i++) {
        tag(266+228*i,845,tags[i]);
        tag(266+228*i,1795,tags[3-i]);
    }
    tag(954,516,2);tag(1086,516,slot?3:5);
    for(int y=-53;y<=53;++y) for (int x=-53;x<=53;++x) {
        if (x*x+y*y>53*53 || x+(int)cx<0) continue;
        int at=x+10-(y<0?-y:y);
        int v=at>=-3 && at<=3 && y>=-22 && y<=22 ? (slot?245:18) : (int)tone;
        memset(pic[516+y][cx+x],v,3);
    }
}
int main()
{
    const uint8_t *p=&pic[0][0][0];
    for (unsigned i=0;i<2;i++) {
        pkx_navbar s={};
        unsigned tone=i?42:249;
        button(i,tone);
        pkx_nav_observe(&s,p,i);
        assert(s.seen==1 && s.accepted==1 && !s.flat && !s.invalid);
        assert(s.fill_sum==tone && s.ink_sum==(i?245u:18u) && s.base_sum==(i?0u:238u));
        assert(s.min_fill==tone && s.max_fill==tone && s.width==29 && s.height==45);
        assert(pkx_nav_arc(&s,0)==tone*0x01010101u && pkx_nav_arc(&s,3)==s.base_sum*0x01010101u);
        assert(pkx_nav_arc(&s,4)==((s.base_sum<<8)|tone)*0x00010001u);
        assert(pkx_nav_arc(&s,5)==0);
        pkx_nav_observe(&s,p,1-i);
        tag(954,516,0);
        pkx_nav_observe(&s,p,i);
        button(i,tone); tag(266,845,0);
        pkx_nav_observe(&s,p,i);
        assert(s.missing==3 && s.accepted==1);
        button(i,i?0:164);
        pkx_nav_observe(&s,p,i);
        assert(s.flat==1 && s.accepted==2);
        button(i,tone,31);pkx_nav_observe(&s,p,i);
        button(i,tone);memset(pic[432],i?0:239,164*4864);
        tag(954,516,2);tag(1086,516,i?3:5);
        pkx_nav_observe(&s,p,i);
        assert(s.invalid==2 && s.accepted==2);
        pkx_nav_observe(&s,nullptr,i);pkx_nav_observe(&s,p,2);
        assert(s.seen==7);
    }
    puts("PASS paired native bar marks, light/dark contrast, gray disk, missing and clipped glyphs");
}
