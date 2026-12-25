/* Adreno backing owned by one fd_device. A cache entry has no active
 * references. Imported surfaces and heap slices do not own new storage.
 * Transfer only at new, final unref and cache reactivation. Cache admission
 * itself is serialized by the existing fd_bo_cache lock. */
#pragma once
#include <stdint.h>
#include <stdbool.h>

struct pkx_backing {
    uint64_t active,images,spares;
    unsigned peak;
};
struct pkx_charge {
    bool owned,image,spare;
};
static inline uint64_t pkx_used(const struct pkx_backing *s)
{
    return __atomic_load_n(&s->active,__ATOMIC_RELAXED);
}
static inline bool pkx_acquire(struct pkx_backing *s,struct pkx_charge *b,uint64_t bytes,bool image)
{
    if (b->owned || b->spare || !bytes) return false;
    b->owned=true;
    b->image=image;
    if (image) __atomic_fetch_add(&s->images,bytes,__ATOMIC_RELAXED);
    uint64_t held=__atomic_add_fetch(&s->active,bytes,__ATOMIC_RELAXED);
    /* One report per new order of magnitude, starting at 512 MiB. */
    if (held<(512ull<<20)) return false;
    unsigned level=held>=(8ull<<30)?5:held>=(4ull<<30)?4:held>=(2ull<<30)?3:held>=(1ull<<30)?2:1;
    unsigned prev=__atomic_load_n(&s->peak,__ATOMIC_RELAXED);
    while (prev<level) {
        if (__atomic_compare_exchange_n(&s->peak,&prev,level,false,
                                        __ATOMIC_RELAXED,__ATOMIC_RELAXED)) return true;
    }
    return false;
}
static inline void pkx_release(struct pkx_backing *s,struct pkx_charge *b,uint64_t bytes)
{
    if (!b->owned) return;
    b->owned=false;
    if (b->image) __atomic_fetch_sub(&s->images,bytes,__ATOMIC_RELAXED);
    __atomic_fetch_sub(&s->active,bytes,__ATOMIC_RELAXED);
}
static inline bool pkx_park(struct pkx_backing *s,struct pkx_charge *b,uint64_t bytes,uint64_t limit)
{
    if (!bytes || !b->image || b->owned || b->spare) return false;
    uint64_t spare=__atomic_load_n(&s->spares,__ATOMIC_RELAXED);
    if (bytes>limit || spare>limit-bytes) return false;
    b->spare=true;
    __atomic_fetch_add(&s->spares,bytes,__ATOMIC_RELAXED);
    return true;
}
static inline void pkx_unpark(struct pkx_backing *s,struct pkx_charge *b,uint64_t bytes)
{
    if (!b->spare) return;
    b->spare=false;
    __atomic_fetch_sub(&s->spares,bytes,__ATOMIC_RELAXED);
}
