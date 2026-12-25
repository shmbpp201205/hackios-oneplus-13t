"""Timestamp existing frame hand-offs without changing swap, wait or scanout decisions."""
from pathlib import Path
import shutil


def configure(tree, edit):
    kit=tree/'iokit/Kernel'
    fb=kit/'MiniIOMobileFramebuffer.cpp'
    hdr=Path(__file__).with_suffix('.h')
    for target in (tree,kit):
        shutil.copyfile(hdr,target/hdr.name)
    # Both endpoints use the same GMU counter. Keep real zero-length queue
    # delays distinct from missing reports. Never use a timestamp as a fence.
    hfi=tree/'bsd/dev/adreno8/adreno8_hfi.c'
    anchor='static struct pkx_retire_history pkx_history;'
    edit(hfi,anchor,anchor+'''
static struct pkx_retire_history pkx_pending;
uint32_t pkx_gpu_queued(uint32_t);
uint32_t pkx_gpu_queued(uint32_t fence)
{
    return pkx_retire_ticks(&pkx_pending,fence);
}''')
    anchor='pkx_remember_retire(&pkx_history,msg[1],msg[2],sop,eop,adreno8_gpu8_preempt);'
    edit(hfi,anchor,anchor+'''
    uint64_t arrival=msg[4] | (uint64_t)msg[5] << 32;
    if (arrival && arrival<=sop && sop-arrival<192000000u && eop>sop)
        pkx_remember_retire(&pkx_pending,msg[1],msg[2],arrival,sop+1,adreno8_gpu8_preempt);''')
    # Sealed under the same GPU lock as the existing fence/owner record.
    owner='struct pkx_client { uint32_t fence; int pid; char who[24]; uint32_t n, writes[12]; };'
    for path in (fb,kit/'AnnibaleGPU.cpp'):
        edit(path,owner,owner[:-2]+'uint64_t entered, submitted; };')
    anchor='owner.pid=(int)fPid;'
    edit(kit/'AnnibaleGPUSubmit.inc',anchor,anchor+'''
                    owner.entered=entered;
                    owner.submitted=seg_sub;''')
    anchor='static unsigned pkx_logo_checks;'
    edit(fb,anchor,anchor+'''
#include "pagani_frames.h"
extern "C" struct pkx_frame_log pkx_frames;
static unsigned pkx_vsync_sent, pkx_vsync_late;''')
    anchor='if (gTouchLat && late > NSEC_PER_MSEC) {'
    edit(fb,anchor,'''/* All framebuffer clients, including droppable notifications. */
        __atomic_fetch_add(&pkx_vsync_sent,1,__ATOMIC_RELAXED);
        if (late>NSEC_PER_MSEC) __atomic_fetch_add(&pkx_vsync_late,1,__ATOMIC_RELAXED);
        '''+anchor)
    anchor='bool pkx_native=false;'
    edit(fb,anchor,anchor+'''
    uint32_t pkx_copy_flags=0, pkx_copy_stamp=0;''')
    anchor='static uint32_t lastSid, lastFence;'
    edit(fb,anchor,anchor+'''
    uint32_t pkx_old_primary=0;''')
    anchor='if (slot == SHOWN_SLOTS) {'
    edit(fb,anchor,'''if (!layer && slot<SHOWN_SLOTS) pkx_old_primary=fShown[slot].drawn;
        '''+anchor)
    anchor='const uint64_t pkx_copy_end=micros(mach_absolute_time());'
    edit(fb,anchor,anchor+'''
                pkx_copy_stamp=(uint32_t)pkx_copy_end;
                if (pkx_busy_before) pkx_copy_flags|=PKX_BUSY_START;
                if (pkx_busy_after) pkx_copy_flags|=PKX_BUSY_END;
                if (pkx_src_before!=pkx_waited[0].fence ||
                    __atomic_load_n(&s->drawn,__ATOMIC_ACQUIRE)!=pkx_src_before)
                    pkx_copy_flags|=PKX_CHANGED;''')
    anchor='    if (pkx_pace.drag.count+pkx_pace.release.count>before) {'
    edit(fb,anchor,'''    if (pkx_pace.prev!=prev && pkx_pace.prev==pkx_last_us) {
        static uint32_t old_fence, old_transfer, old_vsync, old_late, old_poll;
        static bool measured, old_stale;
        bool valid=pkx_intf && pkx_hz==120 && before_sync!=pkx_in_gap;
        uint32_t xfer=valid ? pkx_intf[0xa4/4] : 0;
        uint32_t vs=__atomic_load_n(&pkx_vsync_sent,__ATOMIC_RELAXED);
        uint32_t late=__atomic_load_n(&pkx_vsync_late,__ATOMIC_RELAXED);
        uint32_t polls=(uint32_t)__atomic_load_n(&pkx_polls[1],__ATOMIC_RELAXED);
        const pkx_client &client=pkx_waited[0];
        bool stale=client.fence==pkx_old_primary;
        if (prev && pkx_pace.drag.count+pkx_pace.release.count>before) {
            pkx_wait_sum m={};
            pkx_measure_wait(m,pkx_marks,pkx_gpu_start,ready,micros);
            uint32_t flags=pkx_copy_flags, changes=0;
            if (pkx_pace.drag.count>previous_drag) flags|=PKX_DRAG;
            if (m.n) flags|=PKX_DETAIL;
            if (m.synced) flags|=PKX_CACHE_SYNC;
            if (before_sync!=pkx_in_gap) flags|=PKX_WINDOW;
            if (valid && measured) flags|=PKX_TRANSFER;
            if (stale) flags|=PKX_STALE;
            if (old_stale) flags|=PKX_OLD_PREV;
            for (unsigned i=0;i<client.n && i<12;++i)
                if (client.writes[i]==surfaces[0]->sid) flags|=PKX_WRITE;
            pkx_frame_row row={};
            row.gesture=pkx_pace.sequence;
            row.flags=flags;
            row.prev=(uint32_t)prev;
            row.entry=(uint32_t)micros(pkx_present_at);
            row.start=(uint32_t)micros(pkx_start);
            row.wait_start=(uint32_t)micros(pkx_gpu_start);
            row.ready=(uint32_t)micros(ready);
            row.shown=(uint32_t)micros(shown);
            row.done=(uint32_t)pkx_last_us;
            row.lock_us=(uint32_t)m.lock;
            row.fence_us=(uint32_t)m.fence;
            row.cache_us=(uint32_t)m.cache;
            row.submit_start=(uint32_t)micros(client.entered);
            row.submitted=(uint32_t)micros(client.submitted);
            adreno8_speed_state(&row.vote_mhz,&changes);
            row.prior=old_fence;
            row.fence=client.fence;
            row.transfers=(flags&PKX_TRANSFER) ? xfer-old_transfer : 0;
            row.vsync=vs-old_vsync;
            row.late=late-old_late;
            row.poll_us=polls-old_poll;
            row.copy_end=pkx_copy_stamp;
            pkx_frame_publish(&pkx_frames,&row);
        }
        old_fence=client.fence;
        old_transfer=xfer;
        measured=valid;
        old_stale=stale;
        old_vsync=vs;
        old_late=late;
        old_poll=polls;
    }
'''+anchor)
    ap=tree/'apfs_rw.c'
    anchor='static int pkx_events('
    edit(ap,anchor,'''#include "pagani_frames.h"
struct pkx_frame_log pkx_frames;
extern uint32_t pkx_gpu_ticks(uint32_t);
extern uint32_t pkx_gpu_queued(uint32_t);
static int pkx_frame_info(struct sysctl_oid *oidp, void *arg1, int arg2, struct sysctl_req *req)
{
    (void)oidp; (void)arg1; (void)arg2;
    unsigned n=__atomic_load_n(&pkx_frames.count,__ATOMIC_ACQUIRE);
    if (n>PKX_FRAME_LIMIT) return EINVAL;
    struct pkx_frame_row chunk[8];
    for (unsigned i=0;i<n;i+=8) {
        unsigned size=n-i>8 ? 8 : n-i;
        __builtin_memcpy(chunk,pkx_frames.rows+i,size*sizeof(chunk[0]));
        for (unsigned j=0;j<size;j++) pkx_frame_resolve(&chunk[j],pkx_gpu_ticks,pkx_gpu_queued);
        int error=SYSCTL_OUT(req,chunk,size*sizeof(chunk[0]));
        if (error) return error;
    }
    return 0;
}
SYSCTL_PROC(_kern, OID_AUTO, pkx_frame_times, CTLTYPE_OPAQUE | CTLFLAG_RD | CTLFLAG_LOCKED,
    NULL, 0, pkx_frame_info, "S,pkx_frame_times", "Frame completion and GPU timing samples");
'''+anchor)
