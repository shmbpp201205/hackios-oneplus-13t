/* Only contact verified stock tiles when the compositor is displaying the
 * matching build's marker AND a steady first-page layout. No external inputs. */
#pragma once
#define PKX_FIRST_PAGE 1
#define PKX_CUT_EARLY 1
#define PKX_FIXED_CUT 1
#define PKX_CHAIN 1
#include <stdint.h>
#include <stddef.h>
#ifdef PKX_FIRST_PAGE
#include "pagani_first_page.h"
#endif
struct pkx_target {
    uint64_t last,first,stamp;
    unsigned prev,n,markers,away,black,peak,changed,seeded;
    uint8_t base[160];
#ifdef PKX_NEAR_TILE
    uint8_t surround[15*16];
    uint64_t zoom;
#endif
};
#ifdef PKX_NEAR_TILE
/* A zoom begins at the icon. The fixed Home-only strip must already be
 * missing. Ignore a pressed icon and the label directly underneath it.
 * A changed region on multiple sides must survive two different presents.
 * This can only qualify a bottom-edge swipe, never a tap or return. */
static inline int pkx_target_zoom(struct pkx_target *t,const uint8_t *p,
                                   uint64_t now,int tag)
{
    uint64_t before=t->zoom;
    t->zoom=0;
    if (tag || (!t->markers && t->seeded)) return 0;
    unsigned changed=0,lit=0,side[4]={0,0,0,0};
    for (unsigned i=0;i<15*16;i++) {
        unsigned x=297+(i%15)*24,y=1680+(i/15)*24;
        if (x>=355 && x<=575 && y>=1780 && y<=2040) continue;
        const uint8_t *v=p+4864*y+4*x;
        unsigned tone=(v[0]+2*v[1]+v[2])/4;
        if (!t->seeded) { t->surround[i]=(uint8_t)tone; continue; }
        unsigned old=t->surround[i];
        if (old>tone+32 || tone>old+32) {
            ++changed;
            lit+=tone>=75;
            ++side[(x>=465)+2*(y>=1890)];
        }
    }
    unsigned sides=0;
    for (unsigned j=0;j<4;j++) sides+=side[j]>=5;
    if (changed<28 || lit<14 || sides<3) return 0;
    t->zoom=now;
    return before && now>before && now-before<=50000;
}
#endif
static inline int pkx_target_marker(const uint8_t *p)
{
#ifdef PKX_FIRST_PAGE
    unsigned pat=PKX_FIRST_MARK;
#else
    unsigned pat=0xb2d5;
#endif
    for (unsigned k=0;k<16;k++) {
        for (unsigned j=0;j<2;j++) {
            const unsigned x=327+18*k+4*j-2,y=2077+4*j;
            const uint8_t *v=p+4864*y+4*x;
            for (unsigned c=0;c<3;c++)
                if ((pat&(1u<<k)) ? v[c]<236 : v[c]>19) return 0;
        }
    }
    return 1;
}
static inline uint64_t pkx_target_frame(struct pkx_target *t,const uint8_t *p,
                                        size_t bytes,uint64_t now,unsigned fence)
{
    if (!p || bytes!=4864u*2640u || !fence || now<t->last ||
        now<205000000 || now>=286000000 || fence==t->prev) return 0;
    unsigned changed=0,bright=0,green=0,blue=0;
#ifdef PKX_CUT_EARLY
    unsigned motion[8]={0};
#endif
    int tag=pkx_target_marker(p);
#ifdef PKX_NEAR_TILE
    int zoom=pkx_target_zoom(t,p,now,tag);
#else
    int zoom=0;
#endif
    for (unsigned i=0;i<160;i++) {
        unsigned x=182+(i%4)*284+((i/4)%5)*26-52;
        unsigned y=970+(i/80)*304+((i/20)%4)*34-51;
        const uint8_t *v=p+4864*y+x*4;
        unsigned tone=(v[0]+2*v[1]+v[2])/4;
        bright+=tone>30;
        green+=(i<80 && i%4==0 && v[1]>=135 && v[1]>v[2]+28);
        blue+=(i<80 && i%4==3 && v[0]>=150 && v[0]>v[2]+38);
        if (!t->seeded && !tag) t->base[i]=(uint8_t)tone;
        unsigned old=t->base[i];
        changed+=old>tone+19 || tone>old+19;
#ifdef PKX_CUT_EARLY
        motion[i%4+4*(i/80)]+=old>tone+12 || tone>old+12;
#endif
    }
    if (!tag && !t->seeded && now<216000000 && green>=4 && blue>=4 && bright>=104)
        t->seeded=1;
    int departed=changed>=30 || zoom;
#ifdef PKX_CUT_EARLY
    /* A pressed icon can change only its own tile. Trigger on movement
     * in two separate tiles as soon as the Home strip has disappeared.
     * A dark or repeated output cannot qualify. Never relax Home checks. */
    unsigned moving=0;
    for (unsigned i=0;i<8;++i) moving+=motion[i]>=3;
    departed|=!tag && t->markers && moving>=2;
#endif
    if (t->last && t->changed && departed && now-t->last>t->peak)
        t->peak=(unsigned)(now-t->last);
    t->changed=(unsigned)departed;
    t->prev=fence;
    t->last=now;
    ++t->n;
#ifdef PKX_FIXED_CUT
    /* FaceTime's dark first-run screen has no content in the icon strip.
     * Check a sparse, wider interior grid for text or UI, avoiding the
     * status bar and the Home indicator. Do not count blank output as UI. */
    unsigned lit=0;
    if (bright<30 && !tag) {
        for (unsigned y=220;y<2400;y+=72) for (unsigned x=52;x<1180;x+=54) {
            const uint8_t *v=p+4864*y+4*x;
            lit+=v[0]>65 || v[1]>65 || v[2]>65;
        }
    }
    if (bright<3 && lit<3) ++t->black;
#else
    if (bright<3) ++t->black;
#endif
    if (!t->seeded || now<216000000) return 0;
    if (tag && green>=4 && blue>=4 && bright>=104 && changed<=8) {
        if (!t->markers) t->first=now;
        t->markers++;
        return (now<<2)|1;
    }
#ifdef PKX_FIXED_CUT
    if (departed && (!tag || (changed>=12 && moving>=3)) &&
        (bright>=30 || lit>=3)) {
#else
    if (!tag && departed && bright>=30) {
#endif
        ++t->away;
        return (now<<2)|2;
    }
    return now<<2;
}
