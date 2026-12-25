/* One table per Metal client. Access only under rw_completion_lock.
 * Four exact entries per bucket. Overflow keeps a conservative watermark
 * for misses in that bucket. Never wait for a commit we are still encoding. */
#pragma once
#include <stdint.h>
struct pkx_sid_bucket {
    uint32_t sid[4];
    uint64_t end[4], overflow;
};
struct pkx_sid_table {
    struct pkx_sid_bucket buckets[256];
    uint64_t current;
    unsigned unique, peak, spills;
};

static inline struct pkx_sid_bucket *pkx_sid_slot(struct pkx_sid_table *t, uint32_t sid)
{
    return &t->buckets[(sid*2654435761u)>>24];
}

/* Commit IDs on the Metal interface are 32 bit. Expand against the in-order
 * completion cursor. Only outstanding submissions may be marked here. */
static inline uint64_t pkx_sid_serial(uint64_t done, uint32_t commit)
{
    return done+(uint32_t)(commit-(uint32_t)done);
}

static inline void pkx_sid_mark(struct pkx_sid_table *t, uint32_t sid,
                                uint64_t end, uint64_t done)
{
    if (!sid) return;
    struct pkx_sid_bucket *b=pkx_sid_slot(t,sid);
    unsigned vacant=4;
    for (unsigned i=0;i<4;i++) {
        if (b->sid[i]==sid) {
            if (b->end[i]==end) return;
            vacant=i;
            break;
        }
        if (b->end[i]<=done) vacant=i;
    }
    if (vacant==4) {
        b->overflow=end;
        ++t->spills;
        return;
    }
    b->sid[vacant]=sid;
    b->end[vacant]=end;
    if (t->current!=end) {
        t->current=end;
        t->unique=0;
    }
    if (++t->unique>t->peak) t->peak=t->unique;
}

static inline uint64_t pkx_sid_target(struct pkx_sid_table *t, uint32_t sid)
{
    if (!sid) return 0;
    const struct pkx_sid_bucket *b=pkx_sid_slot(t,sid);
    for (unsigned i=0;i<4;i++)
        if (b->sid[i]==sid) return b->end[i];
    return b->overflow;
}
