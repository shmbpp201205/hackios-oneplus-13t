/* One presenter writes. The clock is in microseconds of mach_absolute_time.
 * These are framebuffer completion times, never panel vsync measurements. */
#ifndef PKX_FRAME_TIMING_H
#define PKX_FRAME_TIMING_H
struct pkx_times {
    unsigned count, late, very_late, bins[102], worst;
    uint64_t sum, wait, gpu, copy, queued;
};
struct pkx_pacing {
    struct pkx_times drag, release;
    uint64_t prev, first, moved, last, first_wait_sum;
    unsigned fingers, sequence, entered, first_wait_n, first_wait_max;
};
static inline void pkx_add_interval(struct pkx_times *s,uint64_t us,
    uint64_t wait,uint64_t gpu,uint64_t copy,uint64_t queued)
{
    if (!us || us>300000000ull) return;
    s->count++;
    s->sum+=us;
    s->wait+=wait;
    s->gpu+=gpu;
    s->copy+=copy;
    s->queued+=queued;
    s->late+=us>=25000;
    s->very_late+=us>=50000;
    s->bins[us>100000 ? 101 : (unsigned)((us+999)/1000)]++;
    if (us>s->worst) s->worst=(unsigned)us;
}
static inline unsigned pkx_percentile(const struct pkx_times *s,unsigned pc)
{
    if (!s->count || !pc || pc>100) return 0;
    unsigned rank=(s->count*pc+99)/100,seen=0;
    for (unsigned i=0;i<=101;i++) {
        seen+=s->bins[i];
        if (seen>=rank) return i; /* 101 is the overflow bucket */
    }
    return 0;
}
/* Avoid mixing two gestures and don't count a tap or a static long press.
 * A slow frame during an ongoing movement stays in the denominator. */
static inline void pkx_present_sample(struct pkx_pacing *p,uint64_t stamp,uint64_t down,
    uint64_t move,uint64_t up,uint64_t wait,uint64_t gpu,uint64_t copy,uint64_t queued)
{
    if (!down || stamp<down || stamp<=p->prev || move>stamp || up>stamp) return;
    if (p->first!=down) {
        p->first=down;
        p->sequence++;
        p->entered=0;
        p->prev=0;
    }
    if (move<=down) return;
    if (up<down && stamp-move<=80000) {
        if (!p->entered) {
            p->entered=1;
            unsigned us=(unsigned)(stamp-down);
            p->first_wait_sum+=us;
            p->first_wait_n++;
            if (us>p->first_wait_max) p->first_wait_max=us;
        }
        if (p->prev && (p->moved!=move || stamp-p->prev<80000))
            pkx_add_interval(&p->drag,stamp-p->prev,wait,gpu,copy,queued);
        p->prev=stamp;
        p->moved=move;
    } else if (up>=move && stamp-up<=600000 && p->entered && p->prev && stamp-p->prev<90000) {
        pkx_add_interval(&p->release,stamp-p->prev,wait,gpu,copy,queued);
        p->prev=stamp;
    } else {
        p->prev=0;
    }
}
#endif
