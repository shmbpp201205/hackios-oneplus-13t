"""Opt-in first automatic unlock observation for a new disposable profile.

observer(source, root) patches a copied pagani_home.m before its compilation.
configure(root, tree, out, edit) runs after the ordinary GPU/gesture helpers.
The original 31 input events and their scheduling are retained unchanged.
Any touch-controller IRQ cancels this first-auto-only measurement, matching the
original input cancellation. No other cycle is inferred. There is no producer
for manually repeated unlocks in this version.
"""
import shutil
import subprocess


def observer(source,root):
    """Patch only an isolated source copy; compile with PKX_PACE/OFFLINE_SHELL."""
    if source.resolve()==(root/"tools/pagani_home.m").resolve():
        raise ValueError("Copy the Home observer before enabling unlock markers")
    source_text=source.read_text()
    anchor="#ifdef PKX_BLUR\n#include \"pagani_chart.m\""
    block=(root/"tools/pagani_unlock.m").read_text()
    if source_text.count(anchor)!=1 or "pkxUnlockPoll" in source_text:
        raise ValueError("Review the Home observer before enabling unlock markers")
    source_text=source_text.replace(anchor,block+"\n"+anchor)
    anchor="    const unsigned seconds[]={40,75,110,150,195,235,270};"
    if source_text.count(anchor)!=1:
        raise ValueError("Review Home observer scheduling")
    source_text=source_text.replace(anchor,
        "    if (offlineShell) dispatch_async_f(dispatch_get_main_queue(),NULL,pkxUnlockPoll);\n"+anchor)
    source.write_text(source_text)


def configure(root,tree,out,edit):
    """Observe completed native output; never alter, issue, or repeat input."""
    test=out/"unlock-test"
    subprocess.run(["cc","-std=c11","-Wall","-Wextra","-Werror","-O2",
                    root/"tools/pagani_unlock_test.c","-o",test],check=True)
    subprocess.run([test],check=True)
    kit=tree/"iokit/Kernel"
    shutil.copyfile(root/"tools/pagani_unlock.h",kit/"pagani_unlock.h")
    touch=tree/"pagani_touch.c"
    anchor='    PE_parse_boot_argn("pagani_swipe",&exercise,sizeof(exercise));'
    # This anchor is intentionally absent from physical-only profiles.
    automatic=touch.read_text().count(anchor)==1
    include='#include "S3910.h"'
    if include not in touch.read_text():
        include='#include <dev/board/time.h>'
    edit(touch,include,include+"""
uint64_t pkx_unlock_down,pkx_unlock_up;
unsigned pkx_unlock_events,pkx_unlock_cancel;
""")
    anchor="        if (!get(ATTN)) {"
    edit(touch,anchor,anchor+"""
            if (now<96000000)
                __atomic_store_n(&pkx_unlock_cancel,1u,__ATOMIC_RELEASE);""")
    anchor="            hakios_touch_post(step==0?HAKIOS_TOUCH_DOWN:step==30?HAKIOS_TOUCH_UP:HAKIOS_TOUCH_MOVE,"
    edit(touch,anchor,"""            uint64_t pkx_event_us=now_us();
            if (!step) __atomic_store_n(&pkx_unlock_down,pkx_event_us,__ATOMIC_RELEASE);
"""+anchor)
    anchor="                9,32768,65000-step*800);"
    edit(touch,anchor,anchor+"""
            __atomic_store_n(&pkx_unlock_events,step+1,__ATOMIC_RELEASE);
            if (step==30) __atomic_store_n(&pkx_unlock_up,pkx_event_us,__ATOMIC_RELEASE);""")
    fb=kit/"MiniIOMobileFramebuffer.cpp"
    anchor="static pkx_dawn pkx_opening;"
    edit(fb,anchor,anchor+"""
#include "pagani_unlock.h"
static pkx_unlock pkx_unlock_timing;
extern "C" uint64_t pkx_unlock_down,pkx_unlock_up;
extern "C" unsigned pkx_unlock_events,pkx_unlock_cancel;
""")
    anchor="                uint64_t sample=micros(mach_absolute_time());"
    edit(fb,anchor,anchor+r'''
                if (sample>=70000000 && sample<96000000) {
                    bool eligible=fWidth==1216 && fHeight==2640 && fRowBytes==4864 &&
                        !strcmp(pkx_waited[0].who,"backboardd") && pkx_waited[0].fence &&
                        pkx_src_before==pkx_waited[0].fence &&
                        pkx_waited[0].fence==__atomic_load_n(&s->drawn,__ATOMIC_ACQUIRE);
                    for (unsigned j=1;j<SWAP_LAYERS;++j)
                        if (surfaces[j] || swapWord(swap,SWAP_SURFACE(j))) eligible=false;
                    /* Acquiring up first also observes all 31 posted events.
                     * Keep loads sequenced: argument evaluation order is not
                     * sufficient for a consistent completion snapshot. */
                    uint64_t unlock_up=__atomic_load_n(&pkx_unlock_up,__ATOMIC_ACQUIRE);
                    uint64_t unlock_down=__atomic_load_n(&pkx_unlock_down,__ATOMIC_ACQUIRE);
                    unsigned unlock_events=__atomic_load_n(&pkx_unlock_events,__ATOMIC_ACQUIRE);
                    pkx_unlock_sample(&pkx_unlock_timing,sample,
                        unlock_down,unlock_up,unlock_events,
                        __atomic_load_n(&pkx_unlock_cancel,__ATOMIC_ACQUIRE),
                        pkx_waited[0].fence,
                        eligible ? pkx_unlock_marker(s->pixels(),(size_t)fRowBytes*fPanelHeight):0,
                        eligible);
                }
''')
    anchor='    adreno8_say("pagani: A830 display shown='
    edit(fb,anchor,r'''    const pkx_unlock &u=pkx_unlock_timing;
    adreno8_say("PKX-ART unlockdiag %llu,%llu,%llu,%llu,%u,%u\n",
        (unsigned long long)__atomic_load_n(&pkx_unlock_down,__ATOMIC_ACQUIRE),
        (unsigned long long)__atomic_load_n(&pkx_unlock_up,__ATOMIC_ACQUIRE),
        (unsigned long long)u.locked,(unsigned long long)u.home,u.frames,
        u.complete ? 0u : u.stop ? u.stop : 7u);
    if (u.complete)
        adreno8_say("PKX-ART unlock 1,1,%u,%u,%u,%u,%u,%u,%u,%u,%u,1\n",
            u.frames,u.n,u.us,pkx_unlock_p95(&u),u.peak,u.late,u.severe,u.delay,u.delay);
'''+anchor)
    log=tree/"loader_return.c"
    anchor="    pkx_trace_request(line);"
    edit(log,anchor,'''    if (!__builtin_strncmp(line,"PKX-ART unlock",14)) return true;
'''+anchor)
    print("PKX110 first unlock observation: "+("automatic event source" if automatic else
          "physical-only guest; no automatic sample will be inferred"))


if __name__=="__main__":
    import argparse
    from pathlib import Path
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--observer",nargs=2,required=True,
                        metavar=("COPIED_SOURCE","PROJECT_ROOT"))
    arguments=parser.parse_args()
    observer(*(Path(p) for p in arguments.observer))
