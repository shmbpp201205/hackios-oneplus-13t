/* Read only anonymous spatial statistics from the guest's colour attachment.
 * These are at margins outside the marker card and normal Home icon columns. */
#pragma once
#include "pagani_chart.h"
#ifdef PKX_FOLLOW
#include "pagani_follow.h"
#endif
struct pkx_margins {
    unsigned n,black,lit,chroma,bins,range;
};
static inline pkx_margins pkx_background(const uint8_t *p)
{
    pkx_margins o={};
    unsigned lo=255,hi=0;
    uint32_t hist=0;
    const unsigned x[4]={22,47,1168,1193};
    for(unsigned y=268;y<2060;y+=43) {
        for (unsigned i=0;i<4;i++) {
            const uint8_t *q=p+4864*y+4*x[i];
            unsigned a=q[0], b=q[0];
            for (int k=1;k<=2;k++) {
                if(q[k]<a) a=q[k];
                if(q[k]>b) b=q[k];
            }
            unsigned v=pkx_y8(q);
            o.n++;
            o.black+=b<=8;
            o.lit+=v>24;
            o.chroma+=b>a+12;
            if (v<lo) lo=v;
            if (v>hi) hi=v;
            hist|=1u<<(v>>3);
        }
    }
    o.range=hi-lo;
    while(hist) { o.bins++; hist&=hist-1; }
    return o;
}
struct pkx_material_motion {
    unsigned n, changed,soft[3],flat[3],cut[3],invalid;
    uint32_t prev;
#ifdef PKX_FOLLOW
    pkx_follow follow;
#endif
};
static inline void pkx_motion_check(pkx_material_motion *m,const uint8_t *p)
{
    if(!p || !pkx_marked(p)) { ++m->invalid; return; }
    auto raw=pkx_band_sample(p+4864*1003);
    if (raw.stripe<180 || raw.low>40 || raw.high<215 || raw.width>4 || raw.reversals>2) {
        ++m->invalid; return;
    }
    uint32_t sig=pkx_pattern(p+4864*1003);
    if (m->n && m->prev!=sig) ++m->changed;
    m->n++; m->prev=sig;
#ifdef PKX_FOLLOW
    unsigned edge=pkx_crossing(p+4864*1003,raw.low,raw.high),pos[3]={};
#endif
    for (unsigned j=0;j<3;j++) {
        pkx_band b=pkx_band_sample(p+4864*(1214+211*j+(j?1:0)));
#ifdef PKX_FOLLOW
        const uint8_t *row=p+4864*(1214+211*j+(j?1:0));
        pos[j]=pkx_crossing(row,b.low,b.high);
        if (edge) b.center=pkx_y8(row+4*edge);
#endif
        if (b.high<b.low+16) ++m->flat[j];
        else if (b.center>b.low+2 && b.center+2<b.high && b.width>=8 && b.width<=270 &&
                 b.reversals<=4 && b.stripe*5<(b.high-b.low)*4) ++m->soft[j];
        else ++m->cut[j];
    }
#ifdef PKX_FOLLOW
    pkx_follow_check(&m->follow,edge,pos);
#endif
}
