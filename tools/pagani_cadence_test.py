"""Replay the display IRQ fallback and manual-only timing records."""
from pathlib import Path
import subprocess
import tempfile

from pagani_graphics_report import inspect, storage_intervals
from pagani_cadence import presenter
from pagani_demand import display_wait
from pagani_governor_integration_test import replace_once


def test_wait():
    with tempfile.TemporaryDirectory() as directory:
        kit=Path(directory)
        wait=kit/'AnnibaleGPUWait.inc'
        gpu=kit/'AnnibaleGPU.cpp'
        wait.write_text('gpuWait(uint32_t fence, uint64_t milliseconds)\n{\n'
                        'while (!done(fence) && now<milliseconds*1000) {\n'
                        'annibale_gpu_pause(seen, GPU_ASK_AGAIN_US, GPU_ASK_LONGEST_US);\n'
                        '} return done(fence);\n}\n')
        gpu.write_text('gpuWait(fence, milliseconds)')
        presenter(kit,replace_once)
        assert 'marks != nullptr && client != nullptr' in gpu.read_text()
        gpu.write_text(r'''
#include <cassert>
#include <cstdint>
constexpr unsigned GPU_ASK_AGAIN_US=200, GPU_ASK_LONGEST_US=2000;
static unsigned now,seen,ready,checks,irq;
static bool done(unsigned fence) { assert(fence==8);return now>=ready; }
static void annibale_gpu_pause(unsigned,unsigned poll,unsigned limit) {
    assert(poll==200 && (limit==500 || limit==2000));
    ++checks;
    now+=irq>now && irq-now<limit ? irq-now : limit;
}
static bool
#include "AnnibaleGPUWait.inc"
int main() {
    for (ready=0;ready<=4000;ready++) {
        now=0;assert(gpuWait(8,500));unsigned baseline=now;
        now=0;assert(gpuWait(8,500,true));
        assert(now>=ready && now-ready<500 && now<=baseline);
    }
    now=0;irq=100;ready=900;assert(gpuWait(8,500,true) && now==1100);
    now=0;irq=ready=271;assert(gpuWait(8,500,true) && now==271);
    now=irq=checks=0;ready=600000;
    assert(!gpuWait(8,500,true) && checks==256 && now==500000);
    now=checks=0;assert(!gpuWait(8,500) && checks==250);
}
''')
        subprocess.run(['g++','-std=c++17','-Wall','-Wextra','-Werror',gpu,'-o',kit/'test'],check=True)
        subprocess.run([kit/'test'],check=True)
        display_wait(kit,replace_once)
        # 32 short sleeps then 246 ordinary ones to the same 500 ms deadline.
        demand=gpu.read_text().replace('limit==500','limit==250').replace('ready<=4000','ready<=8000')
        demand=demand.replace('now-ready<500','now-ready<250').replace('checks==256','checks==278')
        gpu.write_text(demand)
        subprocess.run(['g++','-std=c++17','-Wall','-Wextra','-Werror',gpu,'-o',kit/'demand'],check=True)
        subprocess.run([kit/'demand'],check=True)


def test_log():
    log='''cmdline: pkx_guest=1 pagani_swipe=0 pagani_survey=1
PKX-PERF scan us=1000000 f=120 m=120 t=0 mode=18003a r=120 q=2 hz=120
PKX-PERF lines lo=2640 hi=5388 reset=120
PKX-PERF scan_end us=300000000 f=36000 m=36000 t=0 hz=120
PKX-WALL fps=120 scale=300 native=1216,2640
PKX-WALL pages sw=0 got=0 f=0 same=0 lag=0 n=3500 busy=0 cross=3 rise=3 race=0
PKX-WALL late sw=0 got=0 f=0 same=0 n=0 us=0 p95=0 max=0 g=0 m=0 v=0 t=0
PKX-WALL turns 0,0,0,0,0,0,0,0,0
PKX-PERF presses=10 moving=9 first_sum=300000 first_max=50000
PKX-PERF drag n=120 us=2000000 p50=17 p95=25 max=33000 l25=6 l50=0 q=1500 w=0 g=5000 c=900
PKX-PERF touchwait n=120 sync=120 lock=500 done=2200 cache=2250 extra=0,0,0,0,0
PKX-PERF finger n=120 mean=2100 peak=5100 over=0 extra=0,0,0,0
'''
    def report(text):
        r=inspect(text,True,True,[],cadence=True)
        assert not r['physical_drag'] and not r['interactive_profile']
        return r['touch_diagnostics']
    row=report(log)
    assert not row['eligible'] and row['gpu_batch']['matched_fences']==120
    assert row['surface_wait']['cache_us']==2250
    partial=report('\n'.join(x for x in log.splitlines() if 'presses=' not in x))
    assert partial['presses'] is None and partial['intervals']==120 and not partial['eligible']
    assert not report(log.replace('swipe=0','swipe=1'))
    assert not report(log.replace('turns 0','turns 1'))
    assert 'gpu_batch' not in report(log.replace('finger n=120','finger n=119'))
    assert not inspect(log,True,True,[])['touch_diagnostics']
    manual=log.replace('PKX-WALL fps=120 scale=300 native=1216,2640\n','')
    assert report(manual)['intervals']==120
    assert not report(manual.replace('reset=120','reset=1'))
    assert not report(log.replace('fps=120','fps=60'))
    assert report(manual.replace('finger n=120','finger n=119'))['partial_gpu_sample']['matched_fences']==119
    read_log=manual+'PKX-PERF release n=30 us=510000 l25=4 l50=0\nPKX-ART warm io 400,12,11,90,2,50,8\n'
    bins=storage_intervals(read_log)
    assert bins['with_completion']['intervals']==58 and bins['without_completion']['ge_25_ms']==2
    assert not storage_intervals(read_log+read_log)
    assert not storage_intervals(read_log.replace('400,12','2,12'))
    assert 'with_completion' not in storage_intervals(read_log.replace('l25=4','l25=5'))
    assert 'with_completion' not in storage_intervals(read_log.replace('release n=30','release n=31'))


if __name__=='__main__':
    test_wait()
    test_log()
    print('PASS bounded display rechecks, unrelated wakeup, timeout and manual-only diagnostics')
