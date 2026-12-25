"""AA594 final copy measurements. Keep the GPU rendering path unchanged."""
import shutil
import subprocess


def reserve(tree,edit):
    # Interactive boots cannot run page, dock or control-center exercises.
    # Do not consume FX bytes with the empty swipe summaries. The separate
    # BAND quota is free here. Preserve the original counter fields.
    fb=tree/"iokit/Kernel/MiniIOMobileFramebuffer.cpp"
    for label,count in (("dock","pkx_bar.n"),("later","pkx_late_bar.n"),("load","pkx_votes")):
        a='    adreno8_say("PKX-FX '+label+' '
        edit(fb,a,'    if ('+count+') '+a.strip()+' ')
    for name in ("cross","finger"):
        old="PKX-FX " if name=="cross" else "PKX-PERF "
        edit(fb,'adreno8_say("'+old+name+' ','adreno8_say("PKX-BAND '+name+' ')


def configure(root,tree,out,edit,adaptive=False,lab=False):
    if lab and not adaptive:
        raise ValueError("Lab copy measurement requires adaptive selection")
    test=out/"transfer-test"
    subprocess.run(["g++","-std=c++17","-O2","-Wall","-Wextra","-Werror",
                    root/"tools/pagani_transfer_test.cpp","-o",test],check=True)
    subprocess.run([test],check=True)
    subprocess.run(["bash",root/"tools/pagani_transfer_arm.sh"],check=True)
    fb=tree/"iokit/Kernel/MiniIOMobileFramebuffer.cpp"
    shutil.copyfile(root/"tools/pagani_transfer.h",fb.parent/"pagani_transfer.h")
    a='static void pkx_end_panel();'
    edit(fb,a,a+'''
#include "pagani_transfer.h"
static pkx_transfer pkx_transfer_test;''')
    a='                toPanel(fBase,s->pixels(),(size_t)fRowBytes*fPanelHeight);'
    edit(fb,a,'''                const size_t bytes=(size_t)fRowBytes*fPanelHeight;
                const uint8_t *pixels=s->pixels();
                const bool compare=pkx_transfer_allowed((uintptr_t)fBase,(uintptr_t)pixels,
                    bytes,hakios_backlight_dim(),pkx_src_before==pkx_waited[0].fence &&
                    pkx_src_before!=0 && !strcmp(pkx_waited[0].who,"backboardd"),
                    pkx_admission_us!=0 && !pkx_busy_before && pkx_hz==120);
                const unsigned method=pkx_transfer_plan(&pkx_transfer_test,compare);
                if (method==2) pkx_transfer_stream(fBase,pixels);
                else toPanel(fBase,pixels,bytes);''')
    a='                const uint64_t pkx_copy_end=micros(mach_absolute_time());'
    edit(fb,a,a+'''
                pkx_transfer_finish(&pkx_transfer_test,method,compare,pkx_copy_begin,
                                    pkx_copy_end,pkx_busy_after);''')
    if not lab:
        a='    adreno8_say("PKX-BAND cross '
        edit(fb,a,r'''    adreno8_say("PKX-BAND test warm=%u skip=%u stop=%u\n",
                pkx_transfer_test.warm,pkx_transfer_test.excluded,pkx_transfer_test.stopped);
    for (unsigned which=0;which<2;which++) {
        const pkx_transfer_bin &bucket=pkx_transfer_test.bin[which];
        adreno8_say("PKX-BAND copy method=%u n=%u us=%llu upper=%u peak=%u slow=%u cross=%u\n",
                    which,bucket.n,(unsigned long long)bucket.us,pkx_transfer_p95(bucket),
                    bucket.peak,bucket.slow,bucket.cross);
    }
'''+a)
    if not adaptive:
        return
    a='static pkx_transfer pkx_transfer_test;'
    edit(fb,a,a+'\nstatic pkx_transfer_run pkx_after;')
    edit(fb,'pkx_transfer_plan(&pkx_transfer_test,compare);',
         'pkx_transfer_pick(&pkx_transfer_test,&pkx_after,compare);')
    edit(fb,'if (method==2) pkx_transfer_stream(',
         'if (method==2 || method==3) pkx_transfer_stream(')
    edit(fb,'pkx_transfer_finish(&pkx_transfer_test,method,compare,pkx_copy_begin,',
         'pkx_transfer_done(&pkx_transfer_test,&pkx_after,method,compare,pkx_copy_begin,')
    if lab:
        # The two moving cards already use the BAND budget. Use one fixed
        # line instead of the optional CC submit breakdown in this profile.
        # Every field of the interactive measurement is retained, in order.
        a='    pkx_trace_request(line);'
        edit(tree/"loader_return.c",a,
             '    if (!__builtin_strncmp(line,"PKX-FX cc ",10)) return false;\n'+a)
        a='    adreno8_say("PKX-CHART cross '
        edit(fb,a,r'''    {
        const auto &x=pkx_transfer_test.bin[0], &y=pkx_transfer_test.bin[1];
        adreno8_say("PKX-FX tx %u,%u,%u %u,%llu,%u,%u,%u,%u %u,%llu,%u,%u,%u,%u %u,%u,%llu,%u,%u,%u\n",
            pkx_transfer_test.warm,pkx_transfer_test.excluded,pkx_transfer_test.stopped,
            x.n,(unsigned long long)x.us,pkx_transfer_p95(x),x.peak,x.slow,x.cross,
            y.n,(unsigned long long)y.us,pkx_transfer_p95(y),y.peak,y.slow,y.cross,
            pkx_after.decision,pkx_after.n,(unsigned long long)pkx_after.us,
            pkx_after.peak,pkx_after.slow,pkx_after.stop);
    }
'''+a)
        return
    a='    adreno8_say("PKX-BAND cross '
    edit(fb,a,r'''    adreno8_say("PKX-BAND chosen how=%u n=%u us=%llu peak=%u slow=%u stop=%u\n",
                pkx_after.decision,pkx_after.n,(unsigned long long)pkx_after.us,
                pkx_after.peak,pkx_after.slow,pkx_after.stop);
'''+a)
    a='static pkx_peak pkx_top[2];'
    edit(fb,a,a+'\nstatic pkx_peak pkx_finger_peak;')
    edit(fb,'    pkx_present_sample(&pkx_pace,pkx_last_us,',
            '    pkx_sample_peak(&pkx_finger_peak,&pkx_pace,shown>=ready?micros(shown-ready):0,pkx_last_us,')
    a='        const auto &r=pkx_real_wait;'
    edit(fb,a,a+r'''
        const auto &x=pkx_finger_peak;
        adreno8_say("PKX-BAND touchpeak n=%u worst=%u q=%u setup=%u wait=%u window=%u copy=%u\n",
                    r.n,x.elapsed,x.queue,x.setup,x.gpu,x.window,x.copy);''')
