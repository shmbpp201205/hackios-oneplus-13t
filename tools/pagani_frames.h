/* One writer in show(). A reader takes an immutable prefix and resolves
 * hardware timings on a private copy, never on the presentation path. */
#pragma once
#include <stdint.h>

enum {
    PKX_FRAME_LIMIT=6144, PKX_DRAG=1, PKX_DETAIL=2, PKX_WINDOW=4,
    PKX_BUSY_START=8, PKX_BUSY_END=16, PKX_TRANSFER=32, PKX_WRITE=64,
    PKX_CHANGED=128, PKX_CACHE_SYNC=256, PKX_STALE=512, PKX_OLD_PREV=1024
};
struct pkx_frame_row {
    uint32_t gesture, flags, prev, entry, start, wait_start, ready, shown, done;
    uint32_t lock_us, fence_us, cache_us, submit_start, submitted, vote_mhz;
    uint32_t prior, fence, ticks, span_ticks, transfers, vsync, late, poll_us, copy_end;
    uint32_t queue_plus_one;
};
struct pkx_frame_log {
    unsigned count;
    struct pkx_frame_row rows[PKX_FRAME_LIMIT];
};
static inline void pkx_frame_publish(struct pkx_frame_log *log, const struct pkx_frame_row *r)
{
    unsigned n=__atomic_load_n(&log->count,__ATOMIC_RELAXED);
    if (n>=PKX_FRAME_LIMIT || !r->gesture || !r->fence || !r->prev || !r->entry ||
        r->prev>r->start || r->entry>r->start || r->start>r->wait_start ||
        r->wait_start>r->ready || r->ready>r->shown || r->shown>r->copy_end ||
        r->copy_end>r->done || r->done<=r->prev || r->done>360000000u) return;
    log->rows[n]=*r;
    __atomic_store_n(&log->count,n+1,__ATOMIC_RELEASE);
}

/* Context 1 only. A complete range can include other clients and work
 * scheduled before the preceding copy. Do not add it to wall-clock waits. */
static inline void pkx_frame_resolve(struct pkx_frame_row *r,uint32_t (*lookup)(uint32_t),
                                     uint32_t (*queued)(uint32_t))
{
    r->ticks=lookup(r->fence);
    r->queue_plus_one=r->ticks ? queued(r->fence) : 0;
    r->span_ticks=0;
    if (!r->ticks || !r->prior || r->prior>=r->fence || r->fence-r->prior>32) return;
    uint64_t total=r->ticks;
    for (uint32_t i=r->prior+1;i<r->fence;i++) {
        uint32_t t=lookup(i);
        if (!t) return;
        total+=t;
    }
    if (total<=0xffffffffu) r->span_ticks=(uint32_t)total;
}
