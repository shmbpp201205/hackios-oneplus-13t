/* Read timing from the existing GMU retire notification for context 1.
 * Keep a complete sequence number with every 19.2 MHz time delta. Late
 * and missing packets cannot be used to declare an older frame complete.
 * EOP memory and the original device wait remain the only completion path. */
#pragma once
enum { PKX_RETIRE_SLOTS=16384,PKX_RETIRE_SAMPLES=512 };
struct pkx_retire_history { uint64_t sample[PKX_RETIRE_SLOTS]; };
struct pkx_retire_list { unsigned n,seq[PKX_RETIRE_SAMPLES]; };
struct pkx_retire_summary { unsigned n,mean,peak,over; };

static inline void pkx_remember_retire(struct pkx_retire_history *h,
    uint32_t ctx,uint32_t seq,uint64_t start,uint64_t end,bool preempt)
{
    if (preempt || ctx!=1 || !seq || !start || end<=start ||
        end-start>192000000u) return;
    uint64_t v=((uint64_t)seq<<32)|(end-start);
    __atomic_store_n(&h->sample[seq%PKX_RETIRE_SLOTS],v,__ATOMIC_RELEASE);
}
static inline uint32_t pkx_retire_ticks(const struct pkx_retire_history *h,uint32_t seq)
{
    uint64_t v=__atomic_load_n(&h->sample[seq%PKX_RETIRE_SLOTS],__ATOMIC_ACQUIRE);
    return seq && v>>32==seq ? (uint32_t)v:0u;
}
static inline void pkx_remember_frame(struct pkx_retire_list *l,unsigned fence)
{
    unsigned n=__atomic_load_n(&l->n,__ATOMIC_RELAXED);
    if (!fence || n>=PKX_RETIRE_SAMPLES || (n && l->seq[n-1]>=fence)) return;
    l->seq[n]=fence;
    __atomic_store_n(&l->n,n+1,__ATOMIC_RELEASE);
}
static inline struct pkx_retire_summary pkx_retire_collect(const struct pkx_retire_list *l,
                                                          uint32_t (*read_ticks)(uint32_t))
{
    struct pkx_retire_summary s={0,0,0,0};
    uint64_t total=0;
    uint32_t maximum=0;
    unsigned count=__atomic_load_n(&l->n,__ATOMIC_ACQUIRE);
    if (count>PKX_RETIRE_SAMPLES) return s;
    for (unsigned i=0;i<count;i++) {
        uint32_t t=read_ticks(l->seq[i]);
        if (!t || t>192000000u) continue;
        s.n++;
        total+=t;
        s.over+=t>160000u; /* more than one nominal 120 Hz interval */
        if (maximum<t) maximum=t;
    }
    if (s.n) {
        s.mean=(unsigned)((total*10+96u*s.n)/(192u*s.n));
        s.peak=(unsigned)(((uint64_t)maximum*10+96)/192);
    }
    return s;
}
