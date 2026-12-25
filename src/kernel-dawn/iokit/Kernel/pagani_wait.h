/* Presenter-only breakdown. The original surface wait includes acquiring
 * the global GPU lock, waiting for completion and CPU cache maintenance.
 * Never use diagnostic timing to decide whether a frame can be shown. */
#pragma once
struct pkx_wait_marks {
    uint64_t locked, waited, unlocked, finished;
    bool sync;
};
struct pkx_wait_sum {
    unsigned n, synced;
    uint64_t lock, fence, cache;
};
template<typename Convert>
static inline void pkx_measure_wait(pkx_wait_sum &sum,const pkx_wait_marks &m,
                                    uint64_t start,uint64_t ready,Convert to_us)
{
    if (!start || start>m.locked || m.locked>m.waited || m.waited>m.unlocked ||
        m.unlocked>m.finished || m.finished>ready || sum.n>=1000000u) return;
    uint64_t lock=to_us(m.locked-start),fence=to_us(m.waited-m.locked);
    uint64_t cache=m.sync?to_us(m.finished-m.unlocked):0;
    uint64_t all=to_us(ready-start);
    if (all>300000000u || lock>all || fence>all-lock || cache>all-lock-fence) return;
    sum.n++;
    sum.synced+=m.sync;
    sum.lock+=lock;
    sum.fence+=fence;
    sum.cache+=cache;
}
