"""Break down the existing wait without changing its lock or cache policy."""
import shutil
import subprocess


def configure(root,tree,out,edit,physical=False):
    subprocess.run(["g++","-std=c++17","-Wall","-Wextra","-Werror","-O2",
                    root/"tools/pagani_wait_test.cpp","-o",out/"test-wait"],check=True)
    subprocess.run([out/"test-wait"],check=True)
    kit=tree/"iokit/Kernel"
    shutil.copyfile(root/"tools/pagani_wait.h",kit/"pagani_wait.h")
    fb=kit/"MiniIOMobileFramebuffer.cpp"
    gpu=kit/"AnnibaleGPU.cpp"
    a="struct pkx_client { uint32_t fence; int pid; char who[24]; uint32_t n, writes[12]; };"
    for f in (fb,gpu):
        edit(f,a,'#include "pagani_wait.h"\n'+a)
    edit(gpu,"pkx_wait_surface(MiniIOSurface * surface, uint64_t milliseconds, pkx_client *client)",
         "pkx_wait_surface(MiniIOSurface * surface, uint64_t milliseconds, pkx_client *client,pkx_wait_marks *marks)")
    edit(gpu,"return pkx_wait_surface(surface,milliseconds,nullptr);",
         "return pkx_wait_surface(surface,milliseconds,nullptr,nullptr);")
    a="\t\tdone = !gGPUReported && (fence == 0 || (annibale_gpu_ready() && gpuWait(fence, milliseconds)));"
    edit(gpu,a,"        if (marks) marks->locked=mach_absolute_time();\n"+a+
         "\n        if (marks) marks->waited=mach_absolute_time();")
    a="\t\tif (syncCache) {"
    edit(gpu,a,"        if (marks) { marks->unlocked=mach_absolute_time(); marks->sync=syncCache; }\n"+a)
    a="\t\t\tannibale_gpu_to_memory(surface->kbase + PAGE_SIZE, round_page_64(surface->info.allocSize));\n\t\t}"
    edit(gpu,a,a+"\n        if (marks) marks->finished=mach_absolute_time();")
    edit(fb,"extern bool pkx_wait_surface(MiniIOSurface *, uint64_t, pkx_client *);",
         "extern bool pkx_wait_surface(MiniIOSurface *, uint64_t, pkx_client *,pkx_wait_marks *);")
    edit(fb,"    pkx_client pkx_waited[SWAP_LAYERS]={};",
         "    pkx_client pkx_waited[SWAP_LAYERS]={};\n    pkx_wait_marks pkx_marks={};")
    edit(fb,"pkx_wait_surface(surfaces[layer], SWAP_GPU_MS, &pkx_waited[layer])",
         "pkx_wait_surface(surfaces[layer], SWAP_GPU_MS, &pkx_waited[layer],layer==0?&pkx_marks:nullptr)")
    a="static pkx_peak pkx_top[2];"
    if physical:
        # Counts only actual contacts and new native compositor fences.
        edit(fb,a,a+"\nstatic pkx_wait_sum pkx_real_wait;")
        text=fb.read_text()
        start=text.index("    pkx_present_sample(&pkx_pace,pkx_last_us,",
                         text.index("static unsigned pkx_physical_fence;"))
        sample=text[start:text.index(";",start)+1]
        if "micros(ready-pkx_gpu_start)" not in sample:
            raise ValueError("Unknown physical presentation timing")
        edit(fb,sample,"    unsigned pkx_sample_count=pkx_pace.drag.count;\n"+sample+"""
    if (pkx_pace.drag.count>pkx_sample_count)
        pkx_measure_wait(pkx_real_wait,pkx_marks,pkx_gpu_start,ready,micros);""")
        a='    if (pkx_pace.sequence) pkx_write_times("drag",&pkx_pace.drag);'
        edit(fb,a,a+r'''
    if (pkx_real_wait.n) {
        const auto &r=pkx_real_wait;
        adreno8_say("PKX-PERF touchwait n=%u sync=%u lock=%u done=%u cache=%u\n",
            r.n,r.synced,(unsigned)(r.lock/r.n),(unsigned)(r.fence/r.n),(unsigned)(r.cache/r.n));
    }''')
        return
    edit(fb,a,a+"\nstatic pkx_wait_sum pkx_wait_rows[2];")
    for i,name in enumerate(("pkx_lab","pkx_late")):
        source=fb.read_text()
        start=source.index(f"                pkx_sample_peak(&pkx_top[{i}],&{name},")
        call=source[start:source.index(";",start)+1]
        if not "micros(ready-pkx_gpu_start)" in call:
            raise ValueError("Unknown desktop presentation timing")
        edit(fb,call,f"                unsigned pkx_count={name}.drag.count;\n"+call+
             f"\n                if (pkx_count<{name}.drag.count)\n"
             f"                    pkx_measure_wait(pkx_wait_rows[{i}],pkx_marks,pkx_gpu_start,ready,micros);")
    # Trade only the optional post-release histogram for the wait timings.
    # Keep both moving interval reports and all error and thermal counters.
    edit(fb,'    pkx_write_times("coast",&pkx_lab.release);',r'''    {
        const auto &a=pkx_wait_rows[0], &b=pkx_wait_rows[1];
        const unsigned na=a.n?a.n:1,nb=b.n?b.n:1;
        adreno8_say("PKX-PERF waits a=%u,%u,%u,%u,%u b=%u,%u,%u,%u,%u\n",
            a.n,a.synced,(unsigned)(a.lock/na),(unsigned)(a.fence/na),(unsigned)(a.cache/na),
            b.n,b.synced,(unsigned)(b.lock/nb),(unsigned)(b.fence/nb),(unsigned)(b.cache/nb));
    }''')
