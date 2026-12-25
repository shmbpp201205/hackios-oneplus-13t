/* Split the protected comparisons of independent, read-only Metal inputs.
 * Caller owns the AIR lock through collection, both reads and the join.
 * Workers have no AIR pointers, never upload or write client memory, and
 * take no locks belonging to a device, command buffer, or application. */
#pragma once
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#define PKX_JOB_LIMIT 512u
#ifndef PKX_LANES
#define PKX_LANES 2
#endif
struct pkx_job {
    const char *from;
    size_t size;
    uint64_t previous;
    unsigned slot;
    bool same;
};
struct pkx_batch {
    struct pkx_reader reader[PKX_LANES];
    struct pkx_job job[PKX_JOB_LIMIT];
    unsigned order[PKX_JOB_LIMIT],n,next;
    uint64_t bytes;
};
static inline void pkx_begin_jobs(struct pkx_batch *b)
{
    b->n=b->next=0;
    b->bytes=0;
    for (unsigned i=0;i<PKX_LANES;i++) {
        struct pkx_reader *r=&b->reader[i];
        r->calls=r->ticks=r->retry=r->fail=0;
    }
}

static inline bool pkx_add_job(struct pkx_batch *b,unsigned slot,const char *p,
                               size_t size,uint64_t previous)
{
    if (slot>=PKX_JOB_LIMIT || !p || !size || size>UINT32_MAX ||
        (uintptr_t)p>UINTPTR_MAX-size || b->n>=PKX_JOB_LIMIT ||
        (b->n && slot<=b->job[b->n-1].slot)) return false;
    /* Largest first so a large wallpaper is not left for a single late
     * worker. Keep the results themselves in pin order for serial commit. */
    unsigned k=b->n;
    while (k && b->job[b->order[k-1]].size<size) {
        b->order[k]=b->order[k-1];
        --k;
    }
    b->order[k]=b->n;
    b->job[b->n++]=(struct pkx_job){p,size,previous,slot,false};
    b->bytes+=size;
    return true;
}
static void pkx_batch_worker(void *ctx,size_t lane)
{
    struct pkx_batch *b=ctx;
    if (lane>=PKX_LANES) return;
    for (;;) {
        unsigned at=__atomic_fetch_add(&b->next,1u,__ATOMIC_RELAXED);
        if (at>=b->n) return;
        struct pkx_job *j=&b->job[b->order[at]];
        uint64_t stamp=0;
        j->same=pkx_read_checked(&b->reader[lane],j->from,j->size,&stamp,NULL) &&
                stamp==j->previous;
    }
}
static inline void pkx_end_jobs(struct pkx_batch *b,struct pkx_reader *parent)
{
    for (unsigned i=0;i<PKX_LANES;i++) {
        const struct pkx_reader *r=&b->reader[i];
        parent->calls+=r->calls;
        parent->ticks+=r->ticks;
        parent->retry+=r->retry;
        parent->fail+=r->fail;
    }
    for (unsigned i=0;i<b->n;i++) b->job[i].from=NULL;
}
