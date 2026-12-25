"""Run only in the dual-marker lab profile, after both desktop tests.
The original Home grid, two gesture reports and a visible change must
agree before allowing another edge gesture. The final pull stays
open for the ordinary low-resolution end-of-guest preview.
"""
import shutil
import subprocess


def timing(tree,edit):
    fb=tree/"iokit/Kernel/MiniIOMobileFramebuffer.cpp"
    edit(fb,'pkx_waited[0].fence,ix,begin,finish);',
         'pkx_waited[0].fence,ix,begin,finish,micros(ready-pkx_gpu_start),micros(shown-ready));')
    a='    pkx_write_times("pages",&pkx_lab.drag);'
    edit(fb,a,r'''    const pkx_sheet &e=pkx_overlay;
    adreno8_say("PKX-PERF worst i=%u k=%u at=%u gpu=%u wait=%u\n",
        e.peak_number,e.peak_move,e.peak_start,e.peak_wait,e.peak_window);
    adreno8_say("PKX-PERF pulls n=%u,%u,%u,%u,%u,%u,%u ms=%u,%u,%u,%u,%u,%u,%u\n",
        e.intervals[0],e.intervals[1],e.intervals[2],e.intervals[3],e.intervals[4],e.intervals[5],e.intervals[6],
        e.total[0]/1000,e.total[1]/1000,e.total[2]/1000,e.total[3]/1000,e.total[4]/1000,e.total[5]/1000,e.total[6]/1000);
    adreno8_say("PKX-CHART pulls gpu=%u,%u,%u,%u,%u,%u,%u top=%u,%u,%u,%u,%u,%u,%u\n",
        e.gpu[0]/1000,e.gpu[1]/1000,e.gpu[2]/1000,e.gpu[3]/1000,e.gpu[4]/1000,e.gpu[5]/1000,e.gpu[6]/1000,
        e.stall[0]/1000,e.stall[1]/1000,e.stall[2]/1000,e.stall[3]/1000,e.stall[4]/1000,e.stall[5]/1000,e.stall[6]/1000);
'''+a)


def configure(root, tree, out, edit):
    kit=tree/"iokit/Kernel"
    for name,cc,standard,destination in (("pull","cc","c11",tree),("sheet","g++","c++17",kit)):
        ext="c" if cc=="cc" else "cpp"
        binary=out/(name+"-test")
        subprocess.run([cc,"-std="+standard,"-Wall","-Wextra","-Werror","-O2",
                        root/f"tools/pagani_{name}_test.{ext}","-o",binary],check=True)
        subprocess.run([binary],check=True)
        shutil.copyfile(root/f"tools/pagani_{name}.h",destination/f"pagani_{name}.h")
    touch=tree/"pagani_touch.c"
    a='static void pkx_post_lab(struct pkx_series *s,uint64_t now,int physical,int healthy)'
    edit(touch,a,r'''#include "pagani_pull.h"
static struct pkx_pull pkx_pulls;
unsigned pkx_permit,pkx_edge_index,pkx_edge_done;
uint64_t pkx_edge_begin,pkx_edge_end;
static void pkx_post_edge(uint64_t now,uint64_t card,int physical,int healthy)
{
    struct pkx_pull *p=&pkx_pulls;
    int e=pkx_pull_tick(p,now,card,__atomic_load_n(&pkx_permit,__ATOMIC_ACQUIRE),physical,healthy);
    if(e==PKX_NONE) return;
    if(e==PKX_PRESS) {
        __atomic_store_n(&pkx_edge_begin,now,__ATOMIC_RELEASE);
        __atomic_store_n(&pkx_edge_index,p->index+1,__ATOMIC_RELEASE);
    }
    if(e==PKX_LIFT) {
        __atomic_store_n(&pkx_edge_end,now,__ATOMIC_RELEASE);
        __atomic_store_n(&pkx_edge_done,p->index,__ATOMIC_RELEASE);
    }
    hakios_touch_post(e==PKX_PRESS?HAKIOS_TOUCH_DOWN:
        e==PKX_LIFT?HAKIOS_TOUCH_UP:HAKIOS_TOUCH_MOVE,9,p->x,p->y);
}
'''+a)
    a='    int e=pkx_repeat_tick(s,now,card,physical,healthy);'
    edit(touch,a,r'''    if (s->late.pass==6 && !s->late.stopped && !s->first.stopped) {
        pkx_post_edge(now,card,physical,healthy);
        return;
    }
'''+a)
    edit(touch,'!motion.late.stopped && motion.late.pass<6)',
        '!motion.late.stopped && !pkx_pulls.stop && pkx_pulls.index<7)')
    # The language demo belongs to the first boot test, never the graphics tour.
    edit(touch,'    PE_parse_boot_argn("pagani_lang",&language,sizeof(language));',
         '    /* An edge pull is the only extra gesture in this profile. */')
    fb=kit/"MiniIOMobileFramebuffer.cpp"
    a='static pkx_dock pkx_bar,pkx_late_bar;'
    edit(fb,a,a+r'''
#include "pagani_sheet.h"
static pkx_sheet pkx_overlay;
extern "C" unsigned pkx_permit,pkx_edge_index,pkx_edge_done;
extern "C" uint64_t pkx_edge_begin,pkx_edge_end;''')
    a='                static const unsigned marks[]={58,118,211};'
    edit(fb,a,r'''                if (sample>=212000000 && sample<295000000 && pkx_margin_step==3 &&
                    pkx_bar.motion==6 && pkx_late_bar.motion==6 &&
                    !strcmp(pkx_waited[0].who,"backboardd") && pkx_waited[0].fence &&
                    pkx_waited[0].fence==__atomic_load_n(&s->drawn,__ATOMIC_ACQUIRE)) {
                    unsigned ix=__atomic_load_n(&pkx_edge_index,__ATOMIC_ACQUIRE);
                    uint64_t begin=__atomic_load_n(&pkx_edge_begin,__ATOMIC_ACQUIRE);
                    uint64_t finish=__atomic_load_n(&pkx_edge_end,__ATOMIC_ACQUIRE);
                    unsigned observed=pkx_sheet_sample(&pkx_overlay,&pkx_late_bar,s->pixels(),sample,
                        pkx_waited[0].fence,ix,begin,finish);
                    if (observed) __atomic_store_n(&pkx_permit,observed,__ATOMIC_RELEASE);
                }
'''+a)
    a='    pkx_write_times("pages",&pkx_lab.drag);'
    edit(fb,a,r'''    adreno8_say("PKX-WALL pull n=%u f=%u open=%u back=%u mask=%u bad=%u rep=%u jump=%u last=%u\n",
        __atomic_load_n(&pkx_edge_done,__ATOMIC_ACQUIRE),pkx_overlay.seen,pkx_overlay.far,
        pkx_overlay.back,pkx_overlay.mask,pkx_overlay.bad,pkx_overlay.repeat,pkx_overlay.peak,pkx_overlay.distance);
    adreno8_say("PKX-CHART sheet n=%u us=%u p95=%u max=%u a=%u b=%u\n",
        pkx_overlay.drag.count,(unsigned)pkx_overlay.drag.sum,pkx_percentile(&pkx_overlay.drag,95),
        pkx_overlay.drag.worst,pkx_overlay.first_detail,pkx_overlay.last_detail);
'''+a)
