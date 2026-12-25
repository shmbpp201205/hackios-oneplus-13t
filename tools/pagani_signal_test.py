"""Host lock races, SID tracking and end-to-end offline dual-signal readback."""
from pathlib import Path
import hashlib
import json
import shutil
import subprocess
import tempfile

from pagani_driver_manifest import FILES,load
from pagani_gallery_test import check
from pagani_graphics_report import preview_flow
from pagani_signal import metal
from pagani_stride_report import events,launch_report,callback_report,ROW
from pagani_stride_test import project,readback,milestones,should_fail

HOST=r'''
#include <cassert>
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <cstdint>
#include <mutex>
#include <thread>
#include <vector>
#include "pagani_signal_surface.h"
using namespace std::chrono;
static std::mutex lock;
static auto *gGPULock=&lock;
static std::condition_variable wake;
static std::atomic<unsigned> armed;
static void *key;
struct MiniIOSurface { volatile uint32_t drawn; };
static const int THREAD_UNINT=0;
static uint64_t mach_absolute_time(){
    return duration_cast<microseconds>(steady_clock::now().time_since_epoch()).count();
}
static bool IOLockTryLock(std::mutex *p){return p->try_lock();}
static void IOLockUnlock(std::mutex *p){p->unlock();}
static void IOLockWakeup(std::mutex *,void *event,bool one){
    assert(!one);
    if (event==key) wake.notify_all();
}
static void IOLockSleepDeadline(std::mutex *p,void *event,uint64_t end,int){
    std::unique_lock<std::mutex> guard(*p,std::adopt_lock);
    key=event;
    armed++;
    wake.wait_until(guard,steady_clock::time_point(microseconds(end)));
    key=nullptr;
    guard.release();
}
#include "pagani_signal_wait.h"
static void waiters(){
    MiniIOSurface a{1},b{1};
    assert(pkx_wait_submission(&a,2,mach_absolute_time()+100000));
    assert(pkx_wait_submission(&a,1,mach_absolute_time()));
    assert(!armed);
    lock.lock();
    std::thread busy([&]{assert(!pkx_wait_submission(&a,1,mach_absolute_time()+100000));});
    busy.join();
    lock.unlock();
    std::thread submit([&]{
        while (!armed.load()) std::this_thread::yield();
        std::lock_guard<std::mutex> guard(lock);
        assert(pkx_draw_waiters==1 && key==(void*)&a.drawn);
        pkx_draw_publish(&b,2);
        pkx_draw_publish(&a,2);
    });
    const auto limit=mach_absolute_time()+2000000;
    while (__atomic_load_n(&a.drawn,__ATOMIC_ACQUIRE)==1 && mach_absolute_time()<limit)
        pkx_wait_submission(&a,1,limit);
    submit.join();
    assert(a.drawn==2 && mach_absolute_time()<limit && !pkx_draw_waiters);
    assert(pkx_wait_submission(&a,2,mach_absolute_time()+1000));
    assert(a.drawn==2 && !pkx_draw_waiters);
    for (uint32_t i=3;i<=203;i++){
        std::thread race([&]{std::lock_guard<std::mutex> guard(lock);pkx_draw_publish(&a,i);});
        const auto end=mach_absolute_time()+500000;
        while (__atomic_load_n(&a.drawn,__ATOMIC_ACQUIRE)==i-1 && mach_absolute_time()<end)
            pkx_wait_submission(&a,i-1,end);
        race.join();
        assert(a.drawn==i && !pkx_draw_waiters && mach_absolute_time()<end);
    }
}
static void surfaces(){
    pkx_sid_table t={};
    assert(!pkx_sid_target(&t,0));
    for (unsigned i=1;i<=4096;i++) pkx_sid_mark(&t,i,1,0);
    assert(t.peak>256 && t.spills);
    for (unsigned i=1;i<=4096;i++) assert(pkx_sid_target(&t,i)==1);
    // Force many collisions with earlier work outstanding. A fallback may
    // wait longer but it must never release the actual buffer prematurely.
    t={};
    std::vector<uint64_t> ref(8193);
    uint32_t rng=32;
    for (uint64_t serial=0xffffffe0u;serial<0x100000100ull;serial++){
        uint64_t done=serial-9;
        assert(pkx_sid_serial(done,(uint32_t)serial)==serial);
        for (int j=0;j<300;j++){
            rng=rng*1664525u+1013904223u;
            unsigned sid=1+(rng>>19);
            pkx_sid_mark(&t,sid,serial,done);
            ref[sid]=serial;
        }
        for (unsigned i=1;i<ref.size();i++){
            uint64_t target=pkx_sid_target(&t,i);
            assert(target<=serial);
            if (ref[i]>done) assert(target>=ref[i]);
        }
    }
    assert(t.spills>0);
}
int main(){waiters();surfaces();}
'''


def host(tmp):
    exe=tmp/'signal'
    subprocess.run(['clang++','-std=c++17','-pthread','-Wall','-Wextra','-Werror','-O2',
                    '-fsanitize=address,undefined','-I',project/'tools','-x','c++','-','-o',exe],
                   input=HOST,text=True,check=True)
    subprocess.run([exe],timeout=12,check=True)
    print('PASS submission wake, race, deadline, wrong target, 4096 surfaces, collisions and wrap')
    milestones(tmp)
    flow='PKX-WALL flow 195 139850 1280 1277 22 3 4 5 1200 77'
    good=['PKX-GAL stop 2 195 9 10 2343432205 1','PKX-WALL sid 195 331 22 6 1 4000022',
          flow,'PKX-GAL wait 2 195 139246 2 17 905','PKX-WALL pipe 195 28 24 0']
    bad=[flow+' 1',flow[:-4],flow.replace(' 3 4 ',' 1024 4 '),'PKX-GAL stop 8 195 9 10 0 0',
         'PKX-GAL wait 2 195 139246 2 128 50','PKX-WALL sid 0 1 2 3 4 5','PKX-WALL pipe 1 2 3']
    raw=subprocess.check_output([tmp/'probe'],input=('\n'.join(good+bad)+'\n').encode())
    rows=events(raw,signal=True)
    assert len(rows)==5 and rows[0][1]==f'PKX-GAL stop PosterBoard 195 9 10 {2**32+2343432205:#x}'
    assert rows[2][1]=='PKX-WALL lane 195 139850 1280 1277 22 3 4 5'
    report=list(launch_report(rows))
    assert len(report)==4 and '3/4/5' in report[1] and 'sync receive' in report[2]
    history=[
        (43000,'PKX-GAL wait 2 195 40000 10 1 3030'),
        (45000,'PKX-GAL done 2 195 40000 44950'),
        (140151,rows[3][1]),(141400,'PKX-GAL wait 2 195 139246 2 17 2200'),
        (146000,'PKX-GAL stop PosterBoard 195 9 10 0x8badf00d'),
        (150900,'PKX-GAL wait 2 382 150000 10 1 900'),
        (152000,'PKX-GAL stop Preferences 382 9 10 0x8badf00d')]
    summaries=list(callback_report(history))
    assert len(summaries)==3 and summaries[0].endswith('acknowledged at +4950 ms')
    assert '2 probes through +2154 ms, observed sync port receive' in summaries[1]
    assert summaries[1].endswith('exit at 146000 ms, signal 9 namespace 10 code 0x8badf00d')
    assert summaries[2].endswith('observed user lock, acknowledgement absent')
    assert len(events(raw[:ROW.size]*320,signal=True))==320
    should_fail(lambda blob:events(blob,signal=True),raw[:ROW.size]*321)
    marker='PAGANI-TRIAL pkx-signal-128\n'
    assert preview_flow(marker+flow)[0]['submit_end']==1277
    assert not preview_flow(marker+'PAGANI-TRIAL pkx-flow-128\n'+flow)
    print('PASS milestone roundtrip, invalid records, 320-row limit and mixed-run rejection')


def packed(tmp):
    folder=project/'private/ios27-24B119/build/full-128/dual-signal'
    stage=Path('/tmp/ios27-24B119/graphics-k90')
    record=json.loads((folder/'flow-driver.json').read_bytes())
    lib,files=load(record['receipt'],stage)
    flow=json.loads((folder.parent/'dual-flow/flow-driver.json').read_bytes())
    old,oldfiles=load(flow['receipt'],stage)
    assert files==record['files'] and files[FILES[-1]]!=oldfiles[FILES[-1]]
    assert all(files[k]==oldfiles[k] for k in FILES[:-1])
    src=tmp/'src'
    shutil.copytree(old.parent/'src',src)
    metal(src)
    def manifest(folder):
        return {p.name:hashlib.sha256(p.read_bytes()).digest() for p in folder.iterdir() if p.is_file()}
    assert manifest(src)==manifest(lib.parent/'src')
    c=(src/'annibalemetal_completion.inc').read_text()
    mark=c[c.index('rw_surface_commit_mark'):c.index('annibale_surface_writes_wait(uint32_t')]
    assert 'pkx_sid_mark(' in mark and 'pthread_cond_' not in mark
    assert 'target>rw_completed_commit' in c and 'while (rw_completed_commit < target)' in c
    assert 'free(item)' not in c and 'item = &_pkxItem' in c
    assert c.index('struct rw_completion *next = item->next;')<c.index('[item->buffer release];')
    assert c.index('mesa.fence_wait(device, fence)')<c.index('rw_completed_commit = pkx_sid_serial(')
    drv=(src/'annibalemetal_device.inc').read_text()
    assert drv.count('pkx_pipeline_snapshot(descriptor)')==drv.count('pkx_pipeline_finished();')==2
    assert drv.count('dispatch_async(pkx_pipeline_queue,')==drv.count('[snapshot release];')==2
    assert 'snapshot options:options reflection:&reflection error:&error' in drv
    mesh=drv[drv.index('- (void)newRenderPipelineStateWithMeshDescriptor:'):]
    assert 'pkx_pipeline_snapshot' not in mesh
    def read(name):
        return subprocess.check_output(['/tmp/ios27-24B119/bin/apfs-tool','cat',
                                        folder/'root-phone.apfs','/lib/'+name])
    for key,digest in files.items():
        data=read(key)
        assert hashlib.sha256(data).hexdigest()==digest
        if key==FILES[-1]:
            for tag in (b'PKX-WALL sid ',b'PKX-WALL pipe ',b'annibale.metal.pipeline.signal',b'pkxCommitDeferred:'):
                assert tag in data
    poster=read('libpagani-poster.dylib')
    assert b'PKX-WALL ca ' not in poster and b'allContexts' not in poster and b'defaultATX' in poster
    for binary in [poster,read('libpagani-home.dylib')]:
        assert b'kern.pkx_main_detail' in binary and b'PKX-GAL wait ' in binary
    kernel=(folder.parents[1]/'driver-check/gx-adaptive-signal/xnu-pagani-a830.kernel').read_bytes()
    assert b'pkx_main_detail' in kernel and b'PKX-GAL stop ' in kernel
    args=readback('signal')
    assert args==readback('flow')
    assert {'cpus=4','thermal=1','bootcpu=2','loader_return_after=300'}<=set(args)
    check('signal')
    print('PASS Metal replay, async forms, ownership, kernel and APFS, 4 CPUs and 300s return')


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        host(Path(tmp))
        packed(Path(tmp))
