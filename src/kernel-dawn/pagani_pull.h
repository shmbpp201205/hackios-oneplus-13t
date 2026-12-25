/* One disposable graphics test only. No taps, no repeated opening if
 * the previous return to the same desktop was not observed. */
#pragma once
#include "pagani_motion.h"
struct pkx_pull {
    uint64_t began,last,due;
    unsigned index,x,y,active,stop;
};

static inline int pkx_pull_cancel(struct pkx_pull *p)
{
    int was=p->active;
    p->stop=1;
    p->active=0;
    return was ? PKX_LIFT : PKX_NONE;
}
static inline int pkx_pull_tick(struct pkx_pull *p,uint64_t now,uint64_t marker,
                                 unsigned approved,int contact,int healthy)
{
    if (p->stop || p->index>=7) return PKX_NONE;
    if (!healthy || contact || (p->last && now<p->last) ||
        (p->active && now-p->last>80000) || now>=292000000 ||
        marker<175000000 || marker>212000000 || now<marker)
        return pkx_pull_cancel(p);
    if (now<270000000 || now<p->due) return PKX_NONE;
    if (!p->active) {
        if (p->due && now>p->due+1500000) return pkx_pull_cancel(p);
        if (!p->due && now>272000000) return pkx_pull_cancel(p);
        if (approved!=p->index+1) return PKX_NONE;
    }
    int close=p->index&1u;
    p->last=now;
    p->due=now+8000;
    if (!p->active) {
        p->active=1;
        p->began=now;
        p->x=close?32768:58982;
        p->y=close?65207:328;
        return PKX_PRESS;
    }
    uint64_t len=close?250000:450000,elapsed=now-p->began;
    if (elapsed>len) elapsed=len;
    p->y=close?65207u-(unsigned)(35716u*elapsed/len):
               328u+(unsigned)(45547u*elapsed/len);
    if (elapsed==len) {
        p->active=0;
        ++p->index;
        p->due=now+1600000;
        return PKX_LIFT;
    }
    return PKX_DRAG;
}
