/* Lab only. Native 1216 x 2640 BGRA with the original UIKit motion card
 * and both extra marks on the disposable navigation strip. Keep just
 * luminance statistics. Never search the normal Home or any app page. */
#pragma once
#include "pagani_chart.h"

struct pkx_navbar {
    unsigned seen,missing,invalid,accepted,flat;
    unsigned base_sum,fill_sum,ink_sum,min_fill,max_fill;
    unsigned left,top,width,height;
#ifdef PKX_NAV_ARC
    unsigned arc[16];
#ifdef PKX_NAV_RIM
    unsigned rim[4];
#endif
#endif
};
static inline unsigned pkx_nav_mean(unsigned a,unsigned n)
{
    return n ? (a+n/2)/n : 0;
}

static inline void pkx_nav_observe(pkx_navbar *s,const uint8_t *p,unsigned slot)
{
    if (!s || !p || slot>1 || s->seen>=512) return;
    ++s->seen;
    if (!pkx_marked(p) || pkx_marker(p+516*4864+954*4)!=2 ||
        pkx_marker(p+516*4864+1086*4)!=(slot==0 ? 5u : 3u)) {
        ++s->missing;
        return;
    }
    unsigned x0=300,y0=700,x1=0,y1=0,ink=0,count=0;
    for (unsigned y=410; y<622; ++y) {
        const uint8_t *q=p+y*4864;
        for (unsigned x=10; x<280; ++x) {
            unsigned v=pkx_y8(q+4*x);
            if (slot==0 ? v>97 : v<161) continue;
            if (x<x0) x0=x;
            if (x>x1) x1=x;
            if (y<y0) y0=y;
            if (y>y1) y1=y;
            ++count;
            ink+=v;
        }
    }
    if (count) {
        s->left=x0; s->top=y0;
        s->width=x1+1-x0; s->height=y1+1-y0;
    }
    /* Locate the actual chevron before taking the inner-ring average.
     * The 32..39 px annulus excludes its strokes, bevel and drop shadow.
     * The reference is translated on the same rows away from the item. */
    if (count<90 || count>1550 || s->width<11 || s->width>51 ||
        s->height<24 || s->height>68 || x0+x1<96 || x0+x1>424) {
        ++s->invalid;
        return;
    }
    unsigned cx=(x0+x1+1)/2,cy=(y0+y1+1)/2;
    unsigned base=0,fill=0,n=0;
    for (int y=-39;y<=39;++y) {
        const uint8_t *q=p+(cy+y)*4864;
        for (int x=-39;x<=39;++x) {
            int dd=x*x+y*y;
            if (dd<32*32 || dd>39*39) continue;
            base+=pkx_y8(q+(580+x)*4);
            fill+=pkx_y8(q+(cx+x)*4);
            ++n;
        }
    }
    unsigned disk=pkx_nav_mean(fill,n),back=pkx_nav_mean(base,n);
    if (slot==0 ? back<216 : back>55) {
        ++s->invalid;
        return;
    }
    if (!s->accepted || disk<s->min_fill) s->min_fill=disk;
    if (disk>s->max_fill) s->max_fill=disk;
    s->base_sum+=back;
    s->fill_sum+=disk;
    s->ink_sum+=pkx_nav_mean(ink,count);
#ifdef PKX_NAV_ARC
    /* Vertical 7px average at fixed offsets to the right of the chevron.
     * The interior, outline and shadow are kept distinct from the page. */
    static const unsigned right[16]={23,27,32,37,42,47,52,56,60,64,68,72,78,90,112,145};
    for (unsigned i=0;i<16;i++) {
        unsigned band=0;
        for (int y=-3;y<=3;y++) band+=pkx_y8(p+(cy+y)*4864+4*(cx+right[i]));
        s->arc[i]+=pkx_nav_mean(band,7);
    }
#ifdef PKX_NAV_RIM
    /* A thin specular border can fall between the fixed offsets. Search
     * the full profile on both axes. Average seven adjacent rows or
     * columns before reporting the extrema to resist single-pixel noise. */
    unsigned range[4]={255,0,255,0};
    for (unsigned r=50;r<=82;r++) {
        unsigned right_sum=0,top_sum=0;
        for (int i=-3;i<=3;i++) {
            right_sum+=pkx_y8(p+(cy+i)*4864+4*(cx+r));
            top_sum+=pkx_y8(p+(cy-r)*4864+4*(cx+i));
        }
        const unsigned a=pkx_nav_mean(right_sum,7),b=pkx_nav_mean(top_sum,7);
        if (a<range[0]) range[0]=a;
        if (a>range[1]) range[1]=a;
        if (b<range[2]) range[2]=b;
        if (b>range[3]) range[3]=b;
    }
    for (unsigned i=0;i<4;++i) s->rim[i]+=range[i];
#endif
#endif
    if (disk<back+4) ++s->flat;
    ++s->accepted;
}
#ifdef PKX_NAV_ARC
static inline unsigned pkx_nav_arc(const pkx_navbar *s,unsigned part)
{
    unsigned value=0;
#ifdef PKX_NAV_RIM
    if (part==4) {
        for (unsigned j=0;j<4;j++)
            value=(value<<8)|pkx_nav_mean(s->rim[j],s->accepted);
        return value;
    }
#endif
    if (part>=4) return 0;
    for (unsigned j=0;j<4;j++)
        value=(value<<8)|pkx_nav_mean(s->arc[4*part+j],s->accepted);
    return value;
}
#endif
