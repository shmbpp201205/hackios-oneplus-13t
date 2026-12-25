/* The second set needs a new, moving Home marker after the first gesture
 * set ended. Both rounds permanently cancel on a real contact or fault. */
#pragma once
#include "pagani_motion.h"
struct pkx_series {
    struct pkx_motion first,late;
    unsigned round;
};
static inline int pkx_repeat_tick(struct pkx_series *s,uint64_t now,uint64_t card,
                                  int physical,int healthy)
{
    if (s->first.stopped || s->late.stopped) return PKX_NONE;
    if (s->first.pass<6)
        return pkx_motion_tick(&s->first,now,card,physical,healthy);
    if (!s->round) {
        if (physical || !healthy || now<s->first.last || now>238000000) {
            s->late.stopped=1;
            return PKX_NONE;
        }
        if (card<175000000 || card>212000000 || card<=s->first.last || now<card) return PKX_NONE;
        s->round=1;
    }
    const uint64_t offset=76000000;
    if (now<offset || card<175000000 || card>212000000) {
        int lift=s->late.active;
        s->late.stopped=1;
        s->late.active=0;
        return lift ? PKX_LIFT : PKX_NONE;
    }
    return pkx_motion_tick(&s->late,now-offset,card-offset,physical,healthy);
}
