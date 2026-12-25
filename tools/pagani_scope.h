/* Anonymous Metal CPU-side timings around the first Control Center pull.
 * Keep only call counts, wall durations and maxima. Work can overlap.
 * No library contents, names, runtime addresses or persistent cache. */
#pragma once
#include <stdint.h>
#include <stdbool.h>
struct pkx_scope_stat {
    uint64_t count,total,peak;
};
struct pkx_scope {
    struct pkx_scope_stat stat[3][3];
};
static inline int pkx_scope_bin(uint64_t us)
{
    if (us<270000000 || us>=283000000) return -1;
    if (us<270450000) return 0;
    return us<271500000 ? 1 : 2;
}
static inline void pkx_scope_add(struct pkx_scope *s,unsigned kind,uint64_t begin,uint64_t end)
{
    int index=pkx_scope_bin(begin);
    if (!s || kind>=3 || index<0 || end<begin || end>300000000) return;
    uint64_t dt=end-begin;
    struct pkx_scope_stat *c=&s->stat[index][kind];
    __atomic_fetch_add(&c->count,1,__ATOMIC_RELAXED);
    __atomic_fetch_add(&c->total,dt,__ATOMIC_RELAXED);
    uint64_t p=__atomic_load_n(&c->peak,__ATOMIC_RELAXED);
    while (p<dt && !__atomic_compare_exchange_n(&c->peak,&p,dt,false,
                __ATOMIC_RELAXED,__ATOMIC_RELAXED)) {}
}
static inline struct pkx_scope_stat pkx_scope_get(const struct pkx_scope *s,unsigned bin,unsigned kind)
{
    if (!s || bin>=3 || kind>=3) return (struct pkx_scope_stat){0};
    const struct pkx_scope_stat *c=&s->stat[bin][kind];
    return (struct pkx_scope_stat){
        __atomic_load_n(&c->count,__ATOMIC_RELAXED),
        __atomic_load_n(&c->total,__ATOMIC_RELAXED),
        __atomic_load_n(&c->peak,__ATOMIC_RELAXED)};
}
