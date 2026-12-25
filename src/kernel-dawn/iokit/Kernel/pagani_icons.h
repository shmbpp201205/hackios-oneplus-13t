/* Probe only fixed stock icon interiors in the RAM-only test layout.
 * No image or label leaves the guest. One six-character summary per tile.
 * A small spread cannot identify a missing layer without a reference. */
#pragma once
#include <stdint.h>
#include <stddef.h>
enum { PKX_TILES=14, PKX_TILE_CHARS=6 };
struct pkx_tile_sample {
    char text[PKX_TILES*PKX_TILE_CHARS+1];
    unsigned ms;
};
static inline int pkx_tiles(struct pkx_tile_sample *out,const uint8_t *bgra,
                           size_t bytes,uint64_t now)
{
    if (!out || out->ms || !bgra || bytes!=4864u*2640u ||
        !now || now>330000000 || now<99000000) return 0;
    static const char lut[]="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_";
    const unsigned cx[4]={182,466,750,1034},cy[4]={970,1274,1578,1882};
    for (unsigned i=0;i<PKX_TILES;++i) {
        unsigned x=cx[i%4],y=cy[i/4],sum[3]={0,0,0};
        unsigned low[3]={255,255,255},high[3]={0,0,0},pale=0;
        for (unsigned v=y-72;v<y+72;v+=4) {
            for (unsigned u=x-72;u<x+72;u+=4) {
                const uint8_t *q=bgra+4864u*v+u*4;
                for (unsigned j=0;j<3;j++) {
                    sum[j]+=q[j];
                    if (q[j]<low[j]) low[j]=q[j];
                    if (q[j]>high[j]) high[j]=q[j];
                }
                pale+=q[0]>=228 && q[1]>=228 && q[2]>=228;
            }
        }
        unsigned spread=0;
        for (unsigned j=0;j<3;j++) {
            if (high[j]-low[j]>spread) spread=high[j]-low[j];
        }
        uint64_t value=0;
        for (unsigned j=3;j>0;j--) value=(value<<8)|((sum[j-1]+648)/1296);
        value=(value<<8)|spread;
        value=(value<<4)|((15*pale+648)/1296);
        for (unsigned j=0;j<PKX_TILE_CHARS;j++)
            out->text[PKX_TILE_CHARS*i+j]=lut[(value>>(30-j*6))&63u];
    }
    out->text[PKX_TILES*PKX_TILE_CHARS]=0;
    out->ms=(unsigned)(now/1000);
    return 1;
}
/* Consecutive new display targets across each whole burst, including the
 * short gaps between fingers, until the final lift. Not active-drag FPS. */
struct pkx_run_gap {
    uint64_t start,last;
    unsigned prev,n,worst,over25,over50,repeats;
};
static inline void pkx_run_gap_add(struct pkx_run_gap *r,uint64_t now,
                                   uint64_t start,unsigned fence,unsigned done)
{
    if (!start || !fence || now<start || done>=24 || now<=r->last) return;
    if (fence==r->prev) { ++r->repeats; return; }
    if (!r->start) r->start=now;
    if (r->last) {
        unsigned gap=(unsigned)(now-r->last);
        if (gap>r->worst) r->worst=gap;
        r->over25+=gap>=25000;
        r->over50+=gap>=50000;
        ++r->n;
    }
    r->last=now;
    r->prev=fence;
}
