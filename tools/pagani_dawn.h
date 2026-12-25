/* The lock screen animates in before the first Home gesture. Record only
 * aggregate margin statistics from completed native presents, never pixels.
 * Missing time buckets are unknown, not evidence of a black frame. */
#pragma once
#include "pagani_material.h"

struct pkx_dawn {
    uint64_t seen, color, dark, next;
    unsigned first_ms, last_ms, n;
};
static inline void pkx_dawn_observe(pkx_dawn *m, uint64_t us, const uint8_t *p)
{
    if (!p || us<48000000 || us>=96000000 || us<m->next) return;
    m->next=us+40000;
    const uint64_t bit=1ULL<<(us/1000000-48);
    const auto o=pkx_background(p);
    m->seen|=bit;
    ++m->n;
    if (o.n==168 && o.black<16 && o.lit>90 && o.chroma>60 && o.bins>=4 && o.range>=32) {
        if (!m->first_ms) m->first_ms=(unsigned)(us/1000);
        m->last_ms=(unsigned)(us/1000);
        m->color|=bit;
    }
    if (o.n==168 && o.black>=160) m->dark|=bit;
}
