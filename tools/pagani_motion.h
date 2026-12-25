/* Isolated guest only. Arm with a recent verified Home calibration marker.
 * Six horizontal drags follow K90's 0.85..0.15 trace at 55% of the height.
 * A controller IRQ or timeout cancels the rest of this boot's run. */
#pragma once
#include <stdint.h>
struct pkx_motion {
    uint64_t start,last,due;
    unsigned pass, x, active, stopped;
};
enum { PKX_NONE, PKX_PRESS, PKX_DRAG, PKX_LIFT };
static inline int pkx_motion_tick(struct pkx_motion *s,uint64_t stamp,uint64_t card,
                                  int physical,int healthy)
{
    if (s->stopped) return PKX_NONE;
    if (physical || !healthy || (s->last && (stamp<s->last ||
        (s->active && stamp-s->last>80000))) || stamp>164000000) {
        int lift=s->active;
        s->stopped=1;
        s->active=0;
        return lift ? PKX_LIFT : PKX_NONE;
    }
    if (!card || card<99000000 || card>136000000 || stamp<card+8500000) return PKX_NONE;
    if (stamp>card+22500000) {
        int lift=s->active;
        s->active=0; s->stopped=1;
        return lift ? PKX_LIFT : PKX_NONE;
    }
    if (stamp<s->due || s->pass>=6) return PKX_NONE;
    s->last=stamp;
    if (!s->active) {
        s->active=1; s->start=stamp;
        s->x=s->pass&1 ? 9830 : 55705;
        s->due=stamp+8000;
        return PKX_PRESS;
    }
    uint64_t elapsed=stamp-s->start;
    unsigned travelled=elapsed>=400000 ? 45875 : (unsigned)(45875*elapsed/400000);
    s->x=s->pass&1 ? 9830+travelled : 55705-travelled;
    if (elapsed>=400000) {
        s->pass++; s->active=0; s->due=stamp+1200000;
        return PKX_LIFT;
    }
    s->due=stamp+8000;
    return PKX_DRAG;
}
