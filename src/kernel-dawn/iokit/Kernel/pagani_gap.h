/* Match the DSI quiet interval to the line counter on AA594. No fixed phase
 * assumption. No panel programming. Units are scan counter ticks, not rows
 * of the image. Use only after the independent 120 Hz qualification. */
#pragma once
#include <stdint.h>
/* AA594's line counter has reached 5389 inclusive on two independent
 * 120 Hz handoffs. These are counter ticks, not the DSI porch totals. */
enum { PKX_FIRST=2640, PKX_CYCLE=2750, PKX_BUCKETS=48, PKX_COPY_GUARD=528 };
struct pkx_gap {
    unsigned on[PKX_BUCKETS],off[PKX_BUCKETS];
    unsigned start,span,bad,seen;
};
static inline void pkx_gap_observe(pkx_gap *g,unsigned line,bool busy)
{
    if (line<PKX_FIRST || line>=PKX_FIRST+PKX_CYCLE) {
        ++g->bad;
        return;
    }
    unsigned b=(line-PKX_FIRST)*PKX_BUCKETS/PKX_CYCLE;
    ++(busy ? g->on : g->off)[b];
    ++g->seen;
}
static inline bool pkx_gap_fit(pkx_gap *g)
{
    g->span=0;
    if (g->bad || g->seen<500) return false;
    unsigned best=0,at=0;
    for (unsigned i=0;i<PKX_BUCKETS;i++) {
        unsigned len=0;
        while (len<PKX_BUCKETS) {
            unsigned b=(i+len)%PKX_BUCKETS;
            if (g->on[b] || g->off[b]<3) break;
            ++len;
        }
        if (len>best) { best=len; at=i; }
    }
    if (best<10 || best>19) return false;
    /* Exclude both boundaries. The old presenter needed 0.9 ms on average
     * for a complete copy. Reserve 1.59 ms even at the last admission. */
    unsigned span=best*PKX_CYCLE/PKX_BUCKETS-64;
    if (span<PKX_COPY_GUARD+15) return false;
    g->start=(at*PKX_CYCLE/PKX_BUCKETS+32)%PKX_CYCLE;
    g->span=span;
    return true;
}
/* A delayed wake should still leave the full copy guard. Aim for the
 * first quarter on sufficiently wide windows. A contradictory busy bit
 * can only defer to the next cycle, never admit a transfer. The caller
 * must bound the total wait and recheck both signals on each iteration. */
static inline int pkx_gap_target(const pkx_gap *g,unsigned line,bool busy,bool early)
{
    if (g->span<=PKX_COPY_GUARD || line<PKX_FIRST || line>=PKX_FIRST+PKX_CYCLE) return -1;
    unsigned pos=(line-PKX_FIRST+PKX_CYCLE-g->start)%PKX_CYCLE;
    unsigned open=g->span-PKX_COPY_GUARD;
    if (pos<=open) {
        if (!busy) return 0;
        if (!early) return -1;
    }
    unsigned delay=PKX_CYCLE-pos+open/(early && open>=100 ? 4 : 2);
    return (int)((delay*8307u+PKX_CYCLE/2)/PKX_CYCLE);
}
static inline int pkx_gap_wait(const pkx_gap *g,unsigned line,bool busy)
{
    return pkx_gap_target(g,line,busy,false);
}
/* Accept only the first 32 ticks (about 97 us) of the measured entry
 * range on AA594. Never move the measured start, reduce the original
 * guard, or accept a contradictory busy bit. No fixed phase or MMIO. */
static inline unsigned pkx_gap_entry(const pkx_gap *g)
{
    if (g->span<=PKX_COPY_GUARD || g->span>PKX_CYCLE || g->start>=PKX_CYCLE)
        return 0;
    const unsigned available=g->span-PKX_COPY_GUARD;
    return available>32 ? 32 : available;
}
static inline int pkx_gap_narrow(const pkx_gap *g,unsigned line,bool busy)
{
    const unsigned open=pkx_gap_entry(g);
    if (!open || line<PKX_FIRST || line>=PKX_FIRST+PKX_CYCLE) return -1;
    const unsigned pos=(line-PKX_FIRST+PKX_CYCLE-g->start)%PKX_CYCLE;
    if (pos<=open && !busy) return 0;
    const unsigned delay=PKX_CYCLE-pos+open/4;
    return (int)((delay*8307u+PKX_CYCLE/2)/PKX_CYCLE);
}

/* The scheduler can overshoot a sub-ms sleep by more than the entire
 * 32-tick aperture. Wake early for one bounded last check. At no time
 * does a predicted deadline stand in for observing BOTH hardware signals. */
enum { PKX_EARLY_US=160, PKX_LAST_US=192, PKX_ENTRY_CAP=64 };
static inline unsigned pkx_gap_lead_entry(const pkx_gap *g)
{
    if (!pkx_gap_entry(g)) return 0;
    const unsigned available=g->span-PKX_COPY_GUARD;
    return available>PKX_ENTRY_CAP ? (unsigned)PKX_ENTRY_CAP : available;
}
/* A single invalid scan counter is not a phase. Only a newly observed
 * (line,busy) pair can be admitted. Never infer a line by wrapping an
 * out-of-range register or extend the presenter's existing deadline. */
static inline bool pkx_gap_resample(const pkx_gap *g,unsigned line,bool tried,
                                    uint64_t before,uint64_t now,unsigned limit)
{
    return !tried && (line<PKX_FIRST || line>=PKX_FIRST+PKX_CYCLE) &&
           pkx_gap_lead_entry(g) && now>=before && now-before<limit;
}
static inline int pkx_gap_lead(const pkx_gap *g,unsigned line,bool busy,unsigned *entered)
{
    const unsigned open=pkx_gap_lead_entry(g);
    if (!open || line<PKX_FIRST || line>=PKX_FIRST+PKX_CYCLE) return -1;
    const unsigned pos=(line-PKX_FIRST+PKX_CYCLE-g->start)%PKX_CYCLE;
    if (pos<=open && !busy) {
        *entered=pos;
        return 0;
    }
    const unsigned goal=open<32 ? open/4 : 8;
    return (int)(((PKX_CYCLE-pos+goal)*8307u+PKX_CYCLE/2)/PKX_CYCLE);
}
static inline unsigned pkx_sleep_part(unsigned wait)
{
    return wait>PKX_LAST_US ? wait-PKX_EARLY_US : 0;
}
