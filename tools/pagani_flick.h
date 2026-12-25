/* Isolated PKX110 test. Two independently armed sets of alternating flicks.
 * No app launches, edge swipes, taps, or reads of the real user's gestures.
 * Releasing a cancelled contact never increments the completed count. */
#pragma once
#include "pagani_repeat.h"
enum { PKX_FLICKS=24 };
static inline int pkx_flick_stop(struct pkx_motion *m)
{
    int lift=m->active;
    m->active=0;
    m->stopped=1;
    return lift ? PKX_LIFT : PKX_NONE;
}
static inline int pkx_flick_tick(struct pkx_series *s,uint64_t now,uint64_t mark,
                                 int real_contact,int healthy)
{
    if (s->first.stopped || s->late.stopped || s->late.pass>=PKX_FLICKS)
        return PKX_NONE;
    struct pkx_motion *m=s->round?&s->late:&s->first;
    if (real_contact || !healthy || now>239000000 || now<m->last ||
        (m->active && now-m->last>80000)) return pkx_flick_stop(m);
    if (!s->round && s->first.pass==PKX_FLICKS) {
        if (mark<175000000 || mark<=s->first.last) return PKX_NONE;
        if (mark>212000000 || now<mark) return pkx_flick_stop(m);
        s->round=1;
        m=&s->late;
    }
    if (!mark || mark<(s->round?175000000u:99000000u) ||
        mark>(s->round?212000000u:136000000u) || now<mark+8500000) {
        if (m->pass || m->active || (!s->round && now>150000000)) return pkx_flick_stop(m);
        return PKX_NONE;
    }
    if (now>mark+16500000 || (m->due && now>m->due+200000))
        return pkx_flick_stop(m);
    if (now<m->due) return PKX_NONE;
    m->last=now;
    const unsigned duration=s->round?112000:156000;
    if (!m->active) {
        if (!m->pass && now>mark+9000000) return pkx_flick_stop(m);
        m->active=1;
        m->start=now;
        m->x=m->pass&1 ? 9830 : 55705;
        m->due=now+8000;
        return PKX_PRESS;
    }
    uint64_t t=now-m->start;
    unsigned delta=t>=duration?45875u:(unsigned)(45875ull*t/duration);
    m->x=m->pass&1 ? 9830+delta : 55705-delta;
    if (t>=duration) {
        m->active=0;
        ++m->pass;
        m->due=now+(s->round?52000:84000);
        return PKX_LIFT;
    }
    m->due=now+8000;
    return PKX_DRAG;
}
