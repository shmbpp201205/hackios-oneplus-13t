"""Use elapsed time for the presenter's submission timeout. Keep queue's storage path."""
from pathlib import Path
import shutil


def configure(tree, edit):
    kit=tree/'iokit/Kernel'
    fb=kit/'MiniIOMobileFramebuffer.cpp'
    shutil.copyfile(Path(__file__).with_suffix('.h'),kit/'pagani_deadline.h')
    edit(fb,'static pkx_pacing pkx_pace,pkx_lab;', '''#include "pagani_deadline.h"
static uint64_t pkx_polls[4];
static pkx_pacing pkx_pace,pkx_lab;''')
    edit(fb,'''uint64_t waitedUs = 0;

\t\t\twhile (s->drawn == fShown[slot].drawn && waitedUs < SWAP_NEW_MS * 1000) {
\t\t\t\tdelay_for_interval(200, NSEC_PER_USEC);
\t\t\t\twaitedUs += 200;
\t\t\t}''','''const uint64_t waitStart = mach_absolute_time();
            unsigned polls = 0;
            while (__atomic_load_n(&s->drawn,__ATOMIC_ACQUIRE) == fShown[slot].drawn) {
                unsigned step = pkx_poll_us(micros(mach_absolute_time()-waitStart),polls,SWAP_NEW_MS*1000u);
                if (!step) break;
                delay_for_interval(step, NSEC_PER_USEC);
                ++polls;
            }
            uint64_t elapsed = micros(mach_absolute_time()-waitStart);
            __atomic_fetch_add(&pkx_polls[0],1,__ATOMIC_RELAXED);
            __atomic_fetch_add(&pkx_polls[1],elapsed,__ATOMIC_RELAXED);
            if (elapsed >= SWAP_NEW_MS*1000u)
                __atomic_fetch_add(&pkx_polls[2],1,__ATOMIC_RELAXED);
            if (s->drawn == fShown[slot].drawn)
                __atomic_fetch_add(&pkx_polls[3],1,__ATOMIC_RELAXED);''')
    anchor='    if (pkx_pace.sequence) pkx_write_times("drag",&pkx_pace.drag);'
    edit(fb,anchor,r'''    adreno8_say("PKX-PERF poll n=%llu us=%llu expired=%llu stale=%llu\n",
        __atomic_load_n(&pkx_polls[0],__ATOMIC_RELAXED),__atomic_load_n(&pkx_polls[1],__ATOMIC_RELAXED),
        __atomic_load_n(&pkx_polls[2],__ATOMIC_RELAXED),__atomic_load_n(&pkx_polls[3],__ATOMIC_RELAXED));
'''+anchor)
    # APFS already uses this XNU helper. Only the caller's own times, no target selection.
    rw=tree/'apfs_rw.c'
    anchor='static uint64_t pkx_queue[16];'
    edit(rw,anchor,'''extern void thread_runnable_and_run_self(uint64_t *, uint64_t *);
static int pkx_self_time(struct sysctl_oid *oidp, void *arg1, int arg2, struct sysctl_req *req)
{
    (void)oidp; (void)arg1; (void)arg2;
    uint64_t ticks[3];
    thread_runnable_and_run_self(&ticks[1],&ticks[2]);
    ticks[0]=mach_absolute_time();
    for (unsigned i=0;i<3;i++) {
        uint64_t ns;
        absolutetime_to_nanoseconds(ticks[i],&ns);
        ticks[i]=ns/1000;
    }
    return SYSCTL_OUT(req,ticks,sizeof(ticks));
}
SYSCTL_PROC(_kern, OID_AUTO, pkx_self_time, CTLTYPE_OPAQUE | CTLFLAG_RD | CTLFLAG_LOCKED,
            NULL, 0, pkx_self_time, "S,pkx_self_time", "Calling thread times in microseconds");
'''+anchor)
