"""Match scheduled A830 execution to the fences of sampled Home frames."""
import shutil
import subprocess


def configure(root,tree,out,edit,physical=False):
    test=out/"retire-test"
    subprocess.run(["clang","-Wall","-Wextra","-Werror","-std=c11","-pthread","-O2",
                    root/"tools/pagani_retire_test.c","-o",test],check=True)
    subprocess.run([test],check=True)
    chip=tree/"bsd/dev/adreno8"
    hfi=chip/"adreno8_hfi.c"
    fb=tree/"iokit/Kernel/MiniIOMobileFramebuffer.cpp"
    for dest in (chip,fb.parent):
        shutil.copyfile(root/"tools/pagani_retire.h",dest/"pagani_retire.h")
    # Only the active, single-context device is supported. Consume the
    # notification already validated by the HFI pump, never poll or wait.
    for p,s in ((chip/"adreno8_context.c","s->id = slot + 1u;"),
                (chip/"adreno8_context.c","if (!adreno8_gpu8_preempt) return ts;"),
                (hfi,"if (queue != 1 || words != 15) return false;"),
                (hfi,"adreno8_retire_note(resp);"),
                (hfi,"msg[6] | (uint64_t)msg[7] << 32, eop = msg[8] | (uint64_t)msg[9] << 32;")):
        if s not in p.read_text():
            raise ValueError("Review retire packet ABI in "+p.name)
    a="static uint32_t retired_count, retired_by[7];"
    edit(hfi,a,a+'''
#include "pagani_retire.h"
static struct pkx_retire_history pkx_history;
uint32_t pkx_gpu_ticks(uint32_t);
uint32_t pkx_gpu_ticks(uint32_t fence)
{
    return pkx_retire_ticks(&pkx_history,fence);
}''')
    a="uint64_t ticks = eop > sop ? eop - sop : 0;"
    edit(hfi,a,a+'''
    pkx_remember_retire(&pkx_history,msg[1],msg[2],sop,eop,adreno8_gpu8_preempt);''')
    if physical:
        a="static pkx_wait_sum pkx_real_wait;"
        edit(fb,a,a+'''
#include "pagani_retire.h"
extern "C" uint32_t pkx_gpu_ticks(uint32_t);
static pkx_retire_list pkx_finger_jobs;''')
        a="        pkx_measure_wait(pkx_real_wait,pkx_marks,pkx_gpu_start,ready,micros);"
        edit(fb,a,a+"""
    if (pkx_pace.drag.count>pkx_sample_count)
        pkx_remember_frame(&pkx_finger_jobs,pkx_waited[0].fence);""")
        # Use the first 512 distinct display submissions, never treat an
        # evicted or late notification as a zero-duration draw. Emit the
        # actual match count so the offline report can reject any holes.
        a="        const auto &r=pkx_real_wait;"
        edit(fb,a,a+r'''
        pkx_retire_summary m=pkx_retire_collect(&pkx_finger_jobs,pkx_gpu_ticks);
        adreno8_say("PKX-PERF finger n=%u mean=%u peak=%u over=%u\n",
                    m.n,m.mean,m.peak,m.over);''')
        return
    a="static pkx_wait_sum pkx_wait_rows[2];"
    edit(fb,a,a+'''
#include "pagani_retire.h"
extern "C" uint32_t pkx_gpu_ticks(uint32_t);
static pkx_retire_list pkx_retire_home[2];''')
    for i,name in enumerate(("pkx_lab","pkx_late")):
        a=f"                if (pkx_count<{name}.drag.count)"
        edit(fb,a,a+f"""
                    pkx_remember_frame(&pkx_retire_home[{i}],pkx_waited[0].fence);
"""+a)
    # The dedicated timing profile trades the longest-interval split
    # for SOP/EOP data. Both groups still contain maxima and p95.
    source=fb.read_text()
    start=source.index("    const pkx_peak &a=pkx_top[0],&b=pkx_top[1];")
    end=source.index('    adreno8_say("PKX-CHART cross ',start)
    if source[start:end].count('adreno8_say(')!=1 or "PKX-PERF peak" not in source[start:end]:
        raise ValueError("unexpected reporting range")
    edit(fb,source[start:end],r'''    {
        pkx_retire_summary a=pkx_retire_collect(&pkx_retire_home[0],pkx_gpu_ticks);
        pkx_retire_summary b=pkx_retire_collect(&pkx_retire_home[1],pkx_gpu_ticks);
        adreno8_say("PKX-PERF chip a=%u,%u,%u,%u b=%u,%u,%u,%u\n",
            a.n,a.mean,a.peak,a.over,b.n,b.mean,b.peak,b.over);
    }
''')
