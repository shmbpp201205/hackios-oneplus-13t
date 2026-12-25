/* Timings on unique, completed backboardd output fences only. Keep the
 * first (cold) launch separate and never join two different gestures. */
#pragma once
#include <stdint.h>
struct pkx_launch_window {
    uint64_t last;
    unsigned epoch,fence,runs,count,elapsed,peak,late,severe;
    unsigned first_total,first_peak,timed_runs,epoch_intervals;
    unsigned hist[128];
};
static inline void pkx_launch_present(struct pkx_launch_window *w,unsigned turn,
                                      uint64_t start,uint64_t now,unsigned fence)
{
    if (!turn || turn>32 || !fence || !start || start>now || now<=w->last ||
        start<217000000 || now>=286000000 || now-start>5400000 ||
        turn<w->epoch || w->fence==fence) return;
    if (turn!=w->epoch) {
        if (start<=w->last) return;
        w->epoch=turn;
        ++w->runs;
        w->epoch_intervals=0;
        unsigned first=(unsigned)(now-start);
        w->first_total+=first;
        if (first>w->first_peak) w->first_peak=first;
    } else {
        if (w->last<start) return;
        unsigned dt=(unsigned)(now-w->last);
        if (!w->epoch_intervals++) ++w->timed_runs;
        w->elapsed+=dt;
        ++w->count;
        if (dt>w->peak) w->peak=dt;
        w->late+=dt>=25000;
        w->severe+=dt>=50000;
        unsigned bin=(dt-1)/1000;
        ++w->hist[bin>=127?127:bin];
    }
    w->fence=fence;
    w->last=now;
}
/* The legacy warm series keeps its original record format. Cold launches
 * must use a separate object: mixing them hides first-use stalls. */
static inline void pkx_launch_sample(struct pkx_launch_window *warm,
                                     struct pkx_launch_window *cold,unsigned turn,
                                     uint64_t start,uint64_t now,unsigned fence)
{
    pkx_launch_present(turn==1 ? cold : warm,turn,start,now,fence);
}
static inline unsigned pkx_launch_p95(const struct pkx_launch_window *w)
{
    if (!w->count) return 0;
    unsigned need=w->count-w->count/20;
    for (unsigned i=0;i<127;i++) {
        if (w->hist[i]>=need) return (i+1)*1000;
        need-=w->hist[i];
    }
    return w->peak;
}
