"""Exercise the frame ABI, asynchronous export, report and actual packed payload."""
from pathlib import Path
import subprocess
import tempfile
import pagani_frames_report as trace
from pagani_gallery_test import check
from pagani_stride_test import readback, should_fail

TOOLS=Path(__file__).resolve().parent
MOCK=r'''
#include <assert.h>
#include <stdbool.h>
#include <fcntl.h>
#include <unistd.h>
#include <string.h>
#include "pagani_frames.h"
#include "pagani_retire.h"
static struct pkx_frame_log logbuf;
static struct pkx_retire_history gpu, queue;
static uint32_t lookup(uint32_t id) {return pkx_retire_ticks(&gpu,id);}
static uint32_t delay(uint32_t id) {return pkx_retire_ticks(&queue,id);}
static int sysctlbyname(const char *key,void *dest,size_t *size,void *arg,size_t n)
{
    assert(!arg && !n && !strcmp(key,"kern.pkx_frame_times"));
    size_t bytes=logbuf.count*sizeof(logbuf.rows[0]);
    assert(*size>=bytes);
    memcpy(dest,logbuf.rows,bytes);
    *size=bytes;
    for(unsigned i=0;i<logbuf.count;i++)
        pkx_frame_resolve((struct pkx_frame_row *)dest+i,lookup,delay);
    return 0;
}
#define PKX_TRIAL_CACHE "test"
'''
REPLAY=r'''
int main(void)
{
    _Static_assert(sizeof(struct pkx_frame_row)==100,"frame ABI");
    struct pkx_frame_row r={
        .gesture=1,.flags=PKX_DRAG|PKX_TRANSFER|PKX_DETAIL|PKX_WINDOW|PKX_WRITE|PKX_CACHE_SYNC,
        .prev=1000000,.entry=999200,.start=1000100,.wait_start=1000200,.ready=1004200,
        .shown=1007200,.done=1008333,.lock_us=10,.fence_us=2800,.cache_us=1100,
        .submit_start=998000,.submitted=1000180,.vote_mhz=525,.prior=7,.fence=9,
        .transfers=1,.vsync=1,.copy_end=1008300
    };
    struct pkx_frame_row invalid=r;
    invalid.shown=r.ready-1;
    pkx_frame_publish(&logbuf,&invalid);
    assert(!logbuf.count);
    pkx_frame_publish(&logbuf,&r);
    pkxSaveFrames(1500);
    assert(access("test-motion-v1.bin",F_OK)!=0);
    pkx_remember_retire(&gpu,1,9,1000,49000,false);
    pkx_remember_retire(&queue,1,9,1000,1001,false);
    struct pkx_frame_row sample=r;
    pkx_frame_resolve(&sample,lookup,delay);
    assert(sample.ticks==48000 && !sample.span_ticks && sample.queue_plus_one==1);
    pkx_remember_retire(&gpu,1,8,100,9700,false);
    pkxSaveFrames(2100);
    assert(logbuf.rows[0].ticks==0);
    pkx_remember_retire(&gpu,1,9+PKX_RETIRE_SLOTS,10,99,false);
    pkx_frame_resolve(&sample,lookup,delay);
    assert(!sample.ticks && !sample.queue_plus_one && !sample.span_ticks);
    r.prev=r.done; r.entry=r.prev+300; r.start=r.entry+50; r.wait_start=r.start+33000;
    r.ready=r.wait_start+4000; r.shown=r.ready+3000; r.copy_end=r.shown+1000;
    r.done=r.prev+41500; r.flags|=PKX_STALE; r.prior=9; r.fence=6; r.poll_us=33000;
    r.transfers=5;
    pkx_frame_publish(&logbuf,&r);
    pkxSaveFrames(285000);
    for(unsigned i=0;i<PKX_FRAME_LIMIT+5;++i) pkx_frame_publish(&logbuf,&r);
    assert(logbuf.count==PKX_FRAME_LIMIT);
    return 0;
}
'''


def exercise(tmp):
    code=(TOOLS/'pagani_latency.m').read_text()
    saver=code[code.index('static void pkxSaveFrames'):code.index('#elif defined(PKX_RELAY)')]
    subprocess.run(['cc','-std=gnu11','-Wall','-Wextra','-Werror','-fsanitize=address,undefined',
                    '-I',TOOLS,'-x','c','-','-o',tmp/'replay'],input=(MOCK+saver+REPLAY).encode(),check=True)
    subprocess.run([tmp/'replay'],cwd=tmp,check=True)
    data=(tmp/'test-motion-v1.bin').read_bytes()
    a,b=trace.parse(data)
    assert a.ticks==48000 and a.span_ticks==57600 and a.queue_plus_one==1
    assert all(sum(trace.phases(x))==x.done-x.prev for x in (a,b))
    assert trace.phases(a)[:2]==(0,100) and trace.phases(b)[:2]==(300,50)
    m=trace.metrics([a,b])
    assert m['fps']==20.07 and m['new']==m['poll_30ms']==m['stale']==1
    assert m['gpu']==(1,2500,0) and m['queue']==(1,0,0) and m['span']==(1,3000,0)
    assert m['dsi']==(2,6,1) and m['p95']==41500
    unknown=a._replace(ticks=0,span_ticks=0,queue_plus_one=0)
    assert trace.metrics([unknown])['gpu']==(0,None,0)
    late=a._replace(ticks=160001,span_ticks=0)
    assert trace.metrics([late])['gpu'][2]==1
    release=b._replace(flags=b.flags&~trace.DRAG)
    report='\n'.join(trace.report([a,release],[(1009,'PKX-ART load 33 1009')]))
    assert 'before Preferences load / drag' in report and 'boundary / release' in report
    # Copy admissions two periods apart. This test never infers a window
    # across two gestures or a replayed surface.
    r=a._replace(prev=a.done,prior=a.fence,fence=10,entry=1009000,start=1009100,
                 wait_start=1009200,ready=1018800,shown=a.shown+16614,
                 copy_end=1024800,done=1024900,transfers=2,fence_us=8310)
    assert trace.first_window(a,r)=='completion_wait'
    assert trace.first_window(a,r._replace(ready=1015000,fence_us=4000))=='already_ready'
    assert trace.first_window(a,r._replace(fence_us=5500))=='after_completion'
    assert trace.first_window(a,r._replace(ready=1015600,fence_us=5300))=='near_ready_boundary'
    assert trace.first_window(a,r._replace(entry=1017000,start=1018000,wait_start=1018100,
                                           fence_us=400,cache_us=100))=='before_present'
    assert trace.first_window(a,r._replace(gesture=2))=='unpaired_or_unstable'
    assert trace.first_window(a,r._replace(flags=r.flags|trace.STALE))=='unpaired_or_unstable'
    assert trace.first_window(a,r._replace(transfers=3))=='counter_mismatch'
    assert trace.first_window(a,r._replace(transfers=1)) is None
    assert trace.submission_window(a,r)=='submit_stamp_before'
    assert trace.submission_window(a,r._replace(submit_start=1016900,submitted=1017900))=='not_entered'
    assert trace.submission_window(a,r._replace(submit_start=1010000,submitted=1017900))=='in_submit'
    assert trace.submission_window(a,r._replace(submitted=a.shown+8307))=='near_boundary'
    assert trace.submission_window(a,r._replace(flags=r.flags&~trace.WRITE))=='unknown_target'
    assert trace.submission_window(None,r)=='unpaired_or_unstable'
    assert trace.submission_window(a,r._replace(transfers=1)) is None
    nxt=a._replace(prev=a.done,done=a.done+8307,shown=a.shown+8307,prior=a.fence,fence=10)
    assert trace.longest_run([a,nxt])==[a,nxt]
    for split in (nxt._replace(gesture=2),nxt._replace(flags=nxt.flags^trace.DRAG),
                  nxt._replace(prev=nxt.prev+1),nxt._replace(prior=3),
                  nxt._replace(shown=nxt.shown+501),nxt._replace(transfers=2)):
        assert trace.longest_run([a,split])==[a]
    for flag in (trace.OLD_PREV,trace.STALE,trace.CHANGED,trace.BUSY_START,trace.BUSY_END):
        assert not trace.longest_run([a._replace(flags=a.flags|flag)])
    assert not trace.longest_run([b]) and not trace.longest_run([])
    for bad in (b'',bytes(100),data[:-1],data*3073,data+data,
                trace.ROW.pack(*a._replace(lock_us=101)),
                trace.ROW.pack(*a._replace(copy_end=a.done+1)),
                trace.ROW.pack(*a._replace(ticks=0)),
                trace.ROW.pack(*a._replace(flags=2048))):
        should_fail(trace.parse,bad)
    print('PASS delayed retire, ring overwrite, missing and zero ticks, stale frame, overlap and ABI')


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as name:
        exercise(Path(name))
    assert readback('frames')==readback('relay')
    check('frames')
    print('PASS motion export paths, kernel, loader, packed libraries and unchanged boot arguments')
