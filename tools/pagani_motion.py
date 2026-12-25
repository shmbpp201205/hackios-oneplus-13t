"""Guest-only repeatable Home gestures and actual update timing.

The driver never arms from real touch, a bare clock deadline, or a generic
screen. The paired markers of the generated Home-only UIKit chart and its
motion both have to be present on completed, native backboardd surfaces.
"""
import shutil
import subprocess
from pathlib import Path


def first_window(tree,edit):
    """The first composited picture precedes the fGraphics transition.
    Wait for it outside fLock as for all subsequent native swaps."""
    fb=tree/"iokit/Kernel/MiniIOMobileFramebuffer.cpp"
    edit(fb,'#define PKX_RETRY_WINDOW 1',
         '#define PKX_RETRY_WINDOW 1\n#define PKX_FIRST_WINDOW 1')
    edit(fb,'if (!gOnTheBeat && !gScan && !fFlipCount && fGraphics && surfaces[0] &&',
         'if (!gOnTheBeat && !gScan && !fFlipCount && (fGraphics || !pkx_native_count) && surfaces[0] &&')


def limit_poster_notes(tree,edit):
    """Protect the motion summaries from optional background poster previews.

    The retained journal is capped by the existing boot loader. A preview
    grid can describe hundreds of non-Home Metal objects before the final
    results arrive. Keep its first ID, while leaving error records intact.
    """
    f=tree/"loader_return.c"
    a='    pkx_trace_request(line);'
    edit(f,a,r'''    static unsigned pkx_prev,pkx_col,pkx_layers;
    if (!__builtin_strncmp(line,"PKX-WALL ",9)) {
        const char *s=line+9;
        if (!__builtin_strncmp(s,"format ",7) || !__builtin_strncmp(s,"used ",5) ||
            !__builtin_strncmp(s,"draw ",5)) return false;
        if (!__builtin_strncmp(s,"metal MercuryPosterExtension ",29) && pkx_prev++) return false;
        if (!__builtin_strncmp(s,"metal CollectionsPoster ",24) && pkx_col++) return false;
        if (!__builtin_strncmp(s,"ca ",3) && pkx_layers++>=2) return false;
    }
'''+a)
    # Keep the final maximum and all emergency returns. Release the space
    # occupied by an intermediate copy of the running high-water marks.
    edit(tree/"thermal.c","if (looks==100 || looks==275)","if (looks==275)")


def sample_home(tree,edit):
    """The loader can keep six complete render/present pairs, irrespective
    of frame rate. Reserve four of those for the late desktop. Preserve
    the original records, all error messages and the existing matcher."""
    f=tree/"loader_return.c"
    a='    pkx_trace_request(line);'
    edit(f,a,r'''    if (!__builtin_strncmp(line,"pagani: A830 render client=backboardd ",
            sizeof("pagani: A830 render client=backboardd ")-1)) {
        static unsigned pkx_boot_draws;
        uint64_t ns=0;
        absolutetime_to_nanoseconds(mach_absolute_time(),&ns);
        if (ns<103000000000ULL && pkx_boot_draws++>=2) return false;
    }
'''+a)


def live(tree,edit):
    """Count a physical drag only when a new compositor frame is ready.
    Leave the limited log space for touch data, not empty lab timings."""
    fb=tree/"iokit/Kernel/MiniIOMobileFramebuffer.cpp"
    a='    pkx_present_sample(&pkx_pace,pkx_last_us,'
    edit(fb,a,'''    static unsigned pkx_physical_fence;
    if (pkx_native && pkx_waited[0].fence &&
        pkx_waited[0].fence!=pkx_physical_fence &&
        !strcmp(pkx_waited[0].who,"backboardd")) {
        pkx_physical_fence=pkx_waited[0].fence;
'''+a)
    a='    if (!pkx_first_us) pkx_first_us=pkx_last_us;'
    edit(fb,a,'    }\n'+a)
    for key,field in (("pages","drag"),("coast","release")):
        a=f'    pkx_write_times("{key}",&pkx_lab.{field});'
        edit(fb,a,f'    if (pkx_lab.{field}.count) '+a.lstrip())
    a='    adreno8_say("PKX-PERF peak a='
    edit(fb,a,'    if (pkx_lab.drag.count || pkx_late.drag.count) '+a.lstrip())


def panel_clock(root,tree,out,edit):
    """Phase the framebuffer notification with the AA594 counter wrap."""
    subprocess.run(["g++","-std=c++17","-O2","-Wall","-Wextra","-Werror",
                    root/"tools/pagani_vsync_test.cpp","-o",out/"vsync-test"],check=True)
    subprocess.run([out/"vsync-test"],check=True)
    kit=tree/"iokit/Kernel"
    shutil.copyfile(root/"tools/pagani_vsync.h",kit/"pagani_vsync.h")
    scan=kit/"pagani_scan.inc"
    fb=kit/"MiniIOMobileFramebuffer.cpp"
    a='static pkx_gap pkx_window;'
    edit(scan,a,a+'''
#include "pagani_vsync.h"
static unsigned pkx_can_phase,pkx_arms,pkx_fallback,pkx_skipped,pkx_near,pkx_offset;''')
    a='    if (pkx_hz==120) (void)pkx_gap_fit(&pkx_window);'
    edit(scan,a,a+'''
    if (pkx_hz==120 && pkx_window.span && d.ticks*1000000ULL>=118*d.us &&
        d.ticks*1000000ULL<=122*d.us) __atomic_store_n(&pkx_can_phase,1u,__ATOMIC_RELEASE);''')
    a='    pkx_scan d=pkx_elapsed(pkx_origin,pkx_scan_now());\n    adreno8_say("PKX-PERF scan_end '
    edit(scan,a,r'''    unsigned armed=__atomic_load_n(&pkx_arms,__ATOMIC_RELAXED);
    adreno8_say("PKX-PERF beat n=%u alt=%u skip=%u near=%u err=%u\n",
        armed,__atomic_load_n(&pkx_fallback,__ATOMIC_RELAXED),
        __atomic_load_n(&pkx_skipped,__ATOMIC_RELAXED),__atomic_load_n(&pkx_near,__ATOMIC_RELAXED),
        armed ? __atomic_load_n(&pkx_offset,__ATOMIC_RELAXED)/armed : 0);
'''+a)
    a='\tnanoseconds_to_absolutetime(NSEC_PER_SEC / refreshHz(), &period);\n\tfVSyncTime += period;'
    edit(fb,a,r'''    if (__atomic_load_n(&pkx_can_phase,__ATOMIC_ACQUIRE) && !gScan && !gPanel.ok &&
        pkx_hz==120 && pkx_intf && pkx_intf[0x2b4/4]==0x80000001u &&
        (pkx_intf[0x288/4]&(1u<<20))) {
        const uint64_t p=usToAbs(8308);
        uint64_t first=mach_absolute_time();
        unsigned line=pkx_intf[0x298/4]&65535u;
        now=mach_absolute_time();
        uint64_t next=pkx_next_refresh(first,now,fVSyncTime,line,p);
        if (next) {
            unsigned pos=line-PKX_FIRST;
            unsigned dist=pos>PKX_CYCLE/2 ? PKX_CYCLE-pos : pos;
            __atomic_fetch_add(&pkx_arms,1u,__ATOMIC_RELAXED);
            __atomic_fetch_add(&pkx_offset,dist,__ATOMIC_RELAXED);
            if (dist<100) __atomic_fetch_add(&pkx_near,1u,__ATOMIC_RELAXED);
            if (fVSyncTime && next>fVSyncTime+p+p/2)
                __atomic_fetch_add(&pkx_skipped,1u,__ATOMIC_RELAXED);
            fVSyncTime=next;
            thread_call_enter_delayed(fVSyncCall,fVSyncTime);
            return;
        }
        __atomic_fetch_add(&pkx_fallback,1u,__ATOMIC_RELAXED);
    }
'''+a)


def interactive(tree,edit,manual):
    """No marked frames or lab page turns on an interactive boot."""
    touch=tree/"pagani_touch.c"
    edit(touch,'    uint32_t guest=0;\n    int lab=exercise==1 && PE_parse_boot_argn("pkx_guest",&guest,sizeof guest) && guest==1;',
         '    const int lab=0;')
    if manual:
        edit(touch,'    PE_parse_boot_argn("pagani_swipe",&exercise,sizeof(exercise));',
             '    /* Physical touch only, even on an unexpected boot line. */')
    edit(touch,'    PE_parse_boot_argn("pagani_lang",&language,sizeof(language));',
         '    /* Never select a row during the interactive preview. */')


def pulse(root,tree,out,edit):
    subprocess.run(["g++","-std=c++17","-O2","-Wall","-Wextra","-Werror",
                    root/"tools/pagani_peak_test.cpp","-o",out/"peak-test"],check=True)
    subprocess.run([out/"peak-test"],check=True)
    fb=tree/"iokit/Kernel/MiniIOMobileFramebuffer.cpp"
    shutil.copyfile(root/"tools/pagani_peak.h",fb.parent/"pagani_peak.h")
    a='static pkx_pacing pkx_late;'
    edit(fb,a,a+'''
#include "pagani_peak.h"
static pkx_peak pkx_top[2];
static unsigned pkx_synced_rise,pkx_first_rise_ms,pkx_last_rise_ms,pkx_swipe_rise;''')
    a='    if (!gOnTheBeat && !gScan && !fFlipCount && fGraphics && surfaces[0] &&'
    edit(fb,a,'    const unsigned before_sync=pkx_in_gap;\n'+a)
    a='                pkx_copy_first+=!pkx_busy_before && pkx_busy_after;'
    edit(fb,a,a+'''
                if (!pkx_busy_before && pkx_busy_after) {
                    uint64_t now=micros(mach_absolute_time());
                    uint64_t down=__atomic_load_n(&pkx_lab_press,__ATOMIC_ACQUIRE);
                    if (!pkx_first_rise_ms) pkx_first_rise_ms=(unsigned)(now/1000);
                    pkx_last_rise_ms=(unsigned)(now/1000);
                    pkx_synced_rise+=before_sync!=pkx_in_gap;
                    pkx_swipe_rise+=down && now>=down && now-down<1000000;
                }''')
    for i,s in enumerate(("pkx_lab","pkx_late")):
        edit(fb,'pkx_present_sample(&'+s+',pkx_last_us,',
             f'pkx_sample_peak(&pkx_top[{i}],&{s},shown>=ready?micros(shown-ready):0,pkx_last_us,')
    a='    pkx_write_times("pages",&pkx_lab.drag);'
    edit(fb,a,r'''    const pkx_peak &a=pkx_top[0],&b=pkx_top[1];
    adreno8_say("PKX-PERF peak a=%u,%u,%u,%u,%u,%u b=%u,%u,%u,%u,%u,%u\n",
        a.elapsed,a.queue,a.setup,a.gpu,a.window,a.copy,b.elapsed,b.queue,b.setup,b.gpu,b.window,b.copy);
    adreno8_say("PKX-FX cross a=%u b=%u w=%u d=%u\n",
        pkx_first_rise_ms,pkx_last_rise_ms,pkx_synced_rise,pkx_swipe_rise);
'''+a)
    edit(fb,'    adreno8_say("PKX-PERF presses=', '    if (pkx_pace.sequence) adreno8_say("PKX-PERF presses=')


def repeat(root,tree,out,edit):
    subprocess.run(["cc","-std=c11","-O2","-Wall","-Wextra","-Werror",
                    root/"tools/pagani_repeat_test.c","-o",out/"repeat-test"],check=True)
    subprocess.run([out/"repeat-test"],check=True)
    shutil.copyfile(root/"tools/pagani_repeat.h",tree/"pagani_repeat.h")
    touch=tree/"pagani_touch.c"
    edit(touch,'#include "pagani_motion.h"','#include "pagani_repeat.h"\nunsigned pkx_late_swipes;')
    edit(touch,"pkx_post_lab(struct pkx_motion *m,","pkx_post_lab(struct pkx_series *s,")
    edit(touch,"    int e=pkx_motion_tick(m,now,card,physical,healthy);",
         '''    int e=pkx_repeat_tick(s,now,card,physical,healthy);
    struct pkx_motion *m=s->round?&s->late:&s->first;''')
    edit(touch,"__atomic_store_n(&pkx_swipe_count,m->pass,__ATOMIC_RELEASE);",
         "__atomic_store_n(s->round?&pkx_late_swipes:&pkx_swipe_count,m->pass,__ATOMIC_RELEASE);")
    edit(touch,"    struct pkx_motion motion={0};","    struct pkx_series motion={0};")
    edit(touch,"!motion.stopped && motion.pass<6",
         "!motion.first.stopped && !motion.late.stopped && motion.late.pass<6")
    fb=tree/"iokit/Kernel/MiniIOMobileFramebuffer.cpp"
    edit(fb,'static pkx_dock pkx_bar;',r'''static pkx_dock pkx_bar,pkx_late_bar;
static pkx_pacing pkx_late;
extern "C" unsigned pkx_late_swipes;
static unsigned pkx_late_fence,pkx_late_n,pkx_late_same,pkx_late_temp,pkx_late_mhz,pkx_late_votes;''')
    edit(fb,'                if (sample>99000000 && sample<165000000 &&',
         '                if (sample>99000000 && sample<241000000 &&')
    edit(fb,'pkx_dock_sample(&pkx_bar,s->pixels()', 'pkx_dock_sample(down>175000000?&pkx_late_bar:&pkx_bar,s->pixels()')
    edit(fb,'if (!pkx_current && start && pkx_cards[0].changes>=8 &&',
         'if (start && pkx_cards[pkx_current].changes>=8 &&')
    a='        if (down && pkx_last_us>=down && pkx_last_us<down+1000000) {'
    edit(fb,a,'''        if (down>175000000 && pkx_last_us>=down && pkx_last_us<down+1000000) {
            if (pkx_waited[0].fence==pkx_late_fence) ++pkx_late_same;
            else {
                ++pkx_late_n;
                pkx_late_fence=pkx_waited[0].fence;
                uint32_t mhz=0,changes=0;
                int32_t t=0;
                adreno8_speed_state(&mhz,&changes);
                if (mhz && pagani_thermal_limit(&t) && t>0) {
                    ++pkx_late_votes;
                    pkx_late_mhz+=mhz;
                    if ((unsigned)t>pkx_late_temp) pkx_late_temp=(unsigned)t;
                }
                pkx_present_sample(&pkx_late,pkx_last_us,down,move,up,
                    micros(pkx_gpu_start-pkx_start),micros(ready-pkx_gpu_start),
                    micros(drawn-shown),pkx_present_at<=pkx_start ? micros(pkx_start-pkx_present_at) : 0);
            }
        } else if (down && pkx_last_us>=down && pkx_last_us<down+1000000) {''')
    a='    pkx_write_times("pages",&pkx_lab.drag);'
    edit(fb,a,r'''    const pkx_times &late=pkx_late.drag;
    adreno8_say("PKX-WALL late sw=%u got=%u f=%u same=%u n=%u us=%u p95=%u max=%u g=%u m=%u v=%u t=%u\n",
        __atomic_load_n(&pkx_late_swipes,__ATOMIC_ACQUIRE),pkx_late.first_wait_n,pkx_late_n,pkx_late_same,
        late.count,(unsigned)late.sum,pkx_percentile(&late,95),late.worst,
        late.count?(unsigned)(late.gpu/late.count):0,pkx_late_votes?pkx_late_mhz/pkx_late_votes:0,
        pkx_late_votes,pkx_late_temp);
    adreno8_say("PKX-FX later n=%u g=%u m=%u d=%u b=%u w=%u f=%u j=%u rep=%u lo=%u hi=%u dt=%u r=%u s=%u\n",
        pkx_late_bar.n,pkx_late_bar.gestures,pkx_late_bar.motion,pkx_late_bar.changed,
        pkx_late_bar.black,pkx_late_bar.white,pkx_late_bar.flat,pkx_late_bar.flash,
        pkx_late_bar.repeat,pkx_late_bar.min_mean,pkx_late_bar.max_mean,
        pkx_late_bar.max_jump,pkx_late_bar.min_range,pkx_late_bar.peak_range);
'''+a)


def recover(tree,edit):
    fb=tree/"iokit/Kernel/MiniIOMobileFramebuffer.cpp"
    edit(fb,'#define PKX_QUIET 1','#define PKX_QUIET 1\n#define PKX_RETRY_WINDOW 1')


def temperatures(tree,edit):
    """Log the existing hottest channel, without touching any clock or trip."""
    edit(tree/"thermal.c","        AnnibaleGPUIdleSpeed();",r'''        AnnibaleGPUIdleSpeed();
        static unsigned profile[11],peak_at,peak_channel;
        if (t>0 && (unsigned)t>pkx_tmax) { peak_at=looks; peak_channel=which; }
        static const unsigned moments[11]={15,25,35,45,55,65,75,85,95,135,235};
        for (unsigned j=0;j<11;++j)
            if (looks==moments[j]) profile[j]=100u*(unsigned)t+which;
        if (looks==245)
            say("PKX-FX heat at=%u ch=%u v=%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u\n",
                peak_at,peak_channel,profile[0],profile[1],profile[2],profile[3],profile[4],
                profile[5],profile[6],profile[7],profile[8],profile[9],profile[10]);''')


def load(tree,edit):
    """Read the existing governor state once per distinct Home present."""
    fb=tree/"iokit/Kernel/MiniIOMobileFramebuffer.cpp"
    a='static pkx_dawn pkx_opening;'
    edit(fb,a,a+'''
extern "C" void adreno8_speed_state(uint32_t *,uint32_t *);
extern "C" bool pagani_thermal_limit(int32_t *);
static unsigned pkx_votes,pkx_low_mhz,pkx_high_mhz,pkx_vote_sum,pkx_cold,pkx_hot;
static void pkx_load_sample()
{
    uint32_t mhz=0,changes=0;
    int32_t t=0;
    adreno8_speed_state(&mhz,&changes);
    if (!mhz || !pagani_thermal_limit(&t) || t<=0) return;
    if (!pkx_votes || mhz<pkx_low_mhz) pkx_low_mhz=mhz;
    if (mhz>pkx_high_mhz) pkx_high_mhz=mhz;
    if (!pkx_votes || (unsigned)t<pkx_cold) pkx_cold=(unsigned)t;
    if ((unsigned)t>pkx_hot) pkx_hot=(unsigned)t;
    ++pkx_votes;
    pkx_vote_sum+=mhz;
}''')
    a='                ++pkx_lab_changed;'
    edit(fb,a,a+'\n                pkx_load_sample();')
    a='    pkx_write_times("pages",&pkx_lab.drag);'
    edit(fb,a,r'''    adreno8_say("PKX-FX load n=%u lo=%u hi=%u avg=%u min=%u max=%u\n",
        pkx_votes,pkx_low_mhz,pkx_high_mhz,pkx_votes?pkx_vote_sum/pkx_votes:0,pkx_cold,pkx_hot);
'''+a)


def dawn(root,tree,out,edit):
    subprocess.run(["g++","-std=c++17","-O2","-Wall","-Wextra","-Werror",
                    root/"tools/pagani_dawn_test.cpp","-o",out/"dawn-test"],check=True)
    subprocess.run([out/"dawn-test"],check=True)
    fb=tree/"iokit/Kernel/MiniIOMobileFramebuffer.cpp"
    touch=tree/"pagani_touch.c"
    shutil.copyfile(root/"tools/pagani_dawn.h",fb.parent/"pagani_dawn.h")
    edit(touch,"unsigned pkx_swipe_count;","unsigned pkx_swipe_count,pkx_start_ms,pkx_up_ms;")
    edit(touch,"    uint64_t due=began+55000000;",'''    uint64_t due=began+55000000;
    __atomic_store_n(&pkx_start_ms,(unsigned)(began/1000),__ATOMIC_RELEASE);''')
    a='            if (!step) adreno8_say("pagani: S3910 synthetic begin\\n");'
    edit(touch,a,a+'''
            if (!step) __atomic_store_n(&pkx_up_ms,(unsigned)(now/1000),__ATOMIC_RELEASE);''')
    edit(fb,"static pkx_dock pkx_bar;",'''static pkx_dock pkx_bar;
#include "pagani_dawn.h"
static pkx_dawn pkx_opening;
extern "C" unsigned pkx_start_ms,pkx_up_ms;''')
    a='                uint64_t sample=micros(mach_absolute_time());'
    edit(fb,a,a+'''
                if (sample>=48000000 && sample<96000000 && sample>=pkx_opening.next &&
                    !strcmp(pkx_waited[0].who,"backboardd") && pkx_waited[0].fence &&
                    pkx_waited[0].fence==__atomic_load_n(&s->drawn,__ATOMIC_ACQUIRE))
                    pkx_dawn_observe(&pkx_opening,sample,s->pixels());''')
    a='    pkx_write_times("pages",&pkx_lab.drag);'
    edit(fb,a,r'''    adreno8_say("PKX-FX start t=%u up=%u n=%u first=%u last=%u seen=%llx good=%llx dark=%llx\n",
        __atomic_load_n(&pkx_start_ms,__ATOMIC_ACQUIRE),__atomic_load_n(&pkx_up_ms,__ATOMIC_ACQUIRE),
        pkx_opening.n,pkx_opening.first_ms,pkx_opening.last_ms,pkx_opening.seen,
        pkx_opening.color,pkx_opening.dark);
'''+a)


def narrow(tree,edit,probes,lead=False,scope=False,resample=False,planes=False):
    """Observe scheduling and copy time separately, with the original fence
    and lifetime checks. Admission remains outside the framebuffer lock."""
    fb=tree/"iokit/Kernel/MiniIOMobileFramebuffer.cpp"
    a='#define PKX_EARLY_WINDOW 1'
    if resample and not lead:
        raise ValueError("Line resampling requires measured early wake")
    edit(fb,a,a+'\n#define PKX_NARROW 1'+('\n#define PKX_WAKE_LEAD 1' if lead else '')+
         ('\n#define PKX_LINE_RESAMPLE 1' if resample else ''))
    a='                const bool pkx_busy_before=pkx_link_busy();'
    edit(fb,a,'''                const uint64_t pkx_copy_begin=micros(mach_absolute_time());
'''+a)
    a='                const bool pkx_busy_after=pkx_link_busy();'
    edit(fb,a,a+'''
                const uint64_t pkx_copy_end=micros(mach_absolute_time());
                if (pkx_copy_end>=pkx_copy_begin && pkx_copy_end-pkx_copy_begin>pkx_copy_peak_us)
                    pkx_copy_peak_us=(unsigned)(pkx_copy_end-pkx_copy_begin);
                if (pkx_admission_us && pkx_admission_us<=pkx_copy_begin && pkx_copy_end>=pkx_copy_begin) {
                    if (pkx_copy_begin-pkx_admission_us>pkx_copy_after_entry)
                        pkx_copy_after_entry=(unsigned)(pkx_copy_begin-pkx_admission_us);
                    if (pkx_copy_end-pkx_admission_us>pkx_copy_elapsed_max)
                        pkx_copy_elapsed_max=(unsigned)(pkx_copy_end-pkx_admission_us);
                }
                pkx_admission_us=0;''')
    if resample:
        # The extension may be started more than once. Do not let a second
        # t=2 report consume the journal slot reserved for a later sample.
        observer=tree/"loader_return.c"
        decl='    static unsigned pkx_prev,pkx_col,pkx_layers;'
        edit(observer,decl,decl+'\n    static unsigned pkx_seen_offsets;')
        anchor='        if (!__builtin_strncmp(s,"ca ",3) && pkx_layers++>=2) return false;'
        block=(Path(__file__).parent/"pagani_layer_log.inc").read_text().rstrip()
        edit(observer,anchor,block)
        # The loader allows twelve FX entries. Keep all four transfer
        # counters in a chart slot, preserving room for the AIR summary.
        if scope:
            edit(fb,'adreno8_say("PKX-FX cross ','adreno8_say("PKX-CHART cross ')
            if planes:
                # Allow space for the two render stage counters even with
                # large timing sums. Preserve every original vote field.
                edit(fb,'adreno8_say("PKX-FX load ','adreno8_say("PKX-WALL load ')
    if not (probes or scope):
        return
    if lead:
        # The native Home check uses two 1216-wide scene observations and
        # the actual CollectionsPoster. A 1080-wide preview asset and an
        # unrelated Mercury preview cannot prove it and crowd out timing.
        a='        const char *s=line+9;'
        edit(tree/"loader_return.c",a,a+'''
        if (!__builtin_strncmp(s,"asset ",6) ||
            !__builtin_strncmp(s,"metal MercuryPosterExtension ",29)) return false;''')
    if scope:
        # Retain errors, GPU transfers, control-center stage costs and the
        # activity of the first pull. Omit unrelated periodic summaries.
        a='    pkx_trace_request(line);'
        edit(tree/"loader_return.c",a,'''    if (!__builtin_strncmp(line,"PKX-FX t=",9) ||
        !__builtin_strncmp(line,"PKX-FX held=",12) ||
        !__builtin_strncmp(line,"PKX-WALL cost ",14)) return false;
'''+a)
        a='#include "pagani_sheet.h"'
        edit(fb,a,'#define PKX_LIFT_TIMING 1\n'+a)
        a='    const pkx_sheet &e=pkx_overlay;'
        edit(fb,a,a+r'''
    adreno8_say("PKX-WALL lift us=%u,%u,%u,%u,%u,%u,%u\n",
        e.across[0],e.across[1],e.across[2],e.across[3],e.across[4],e.across[5],e.across[6]);''')
        return
    a='#include "pagani_navbar.h"'
    edit(fb,a,'#define PKX_NAV_ARC 1\n'+('#define PKX_NAV_RIM 1\n' if lead else '')+a)
    a='#include "pagani_sheet.h"'
    edit(fb,a,'#define PKX_LIFT_TIMING 1\n'+a)
    edit(fb,r'PKX-FX back i=%u n=%u lost=%u bad=%u ok=%u flat=%u bg=%u disk=%u ink=%u lo=%u hi=%u at=%u,%u sz=%u,%u\n',
         r'PKX-FX ring %u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u %08x%08x%08x%08x\n')
    edit(fb,'            nav.left,nav.top,nav.width,nav.height);',
         '''            nav.left,nav.top,nav.width,nav.height,
            pkx_nav_arc(&nav,0),pkx_nav_arc(&nav,1),pkx_nav_arc(&nav,2),pkx_nav_arc(&nav,3));''')
    if lead:
        edit(fb,'PKX-FX ring ','PKX-FX rim ')
        edit(fb,r'%08x%08x%08x%08x\n",',r'%08x%08x%08x%08x%08x\n",')
        edit(fb,'pkx_nav_arc(&nav,3));','pkx_nav_arc(&nav,3),pkx_nav_arc(&nav,4));')
    a='    const pkx_sheet &e=pkx_overlay;'
    report=r'''
    adreno8_say("PKX-CHART lift us=%u,%u,%u,%u,%u,%u,%u\n",
        e.across[0],e.across[1],e.across[2],e.across[3],e.across[4],e.across[5],e.across[6]);'''
    edit(fb,a,a+(report.replace("PKX-CHART","PKX-FX") if lead else report))


def navbar(root,tree,out,edit):
    subprocess.run(["g++","-std=c++17","-O2","-Wall","-Wextra","-Werror",
                    root/"tools/pagani_navbar_test.cpp","-o",out/"navbar-test"],check=True)
    subprocess.run([out/"navbar-test"],check=True)
    # The WALL loader gives VIEWS zero bytes. Spend the two aggregate
    # submission-timing lines on the navigation test, without touching
    # failure, temperature, read-retry or display timing records.
    a='    pkx_trace_request(line);'
    edit(tree/"loader_return.c",a,r'''    if (!__builtin_strncmp(line,"PKX-FX t=",9) ||
        !__builtin_strncmp(line,"PKX-FX cc ",10)) return false;
'''+a)
    fb=tree/"iokit/Kernel/MiniIOMobileFramebuffer.cpp"
    shutil.copyfile(root/"tools/pagani_navbar.h",fb.parent/"pagani_navbar.h")
    a="static pkx_material_motion pkx_results[2];"
    edit(fb,a,a+'\n#include "pagani_navbar.h"\nstatic pkx_navbar pkx_nav[2];')
    a="                        pkx_motion_check(&pkx_results[pkx_current],s->pixels());"
    edit(fb,a,"                    {\n"+a+"""
                        pkx_nav_observe(&pkx_nav[pkx_current],s->pixels(),pkx_current);
                    }""")
    a="        const pkx_material_motion *z=&pkx_results[i];"
    edit(fb,a,a+r'''
        const pkx_navbar &nav=pkx_nav[i];
        adreno8_say("PKX-FX back i=%u n=%u lost=%u bad=%u ok=%u flat=%u bg=%u disk=%u ink=%u lo=%u hi=%u at=%u,%u sz=%u,%u\n",
            i+1,nav.seen,nav.missing,nav.invalid,nav.accepted,nav.flat,
            pkx_nav_mean(nav.base_sum,nav.accepted),pkx_nav_mean(nav.fill_sum,nav.accepted),
            pkx_nav_mean(nav.ink_sum,nav.accepted),nav.min_fill,nav.max_fill,
            nav.left,nav.top,nav.width,nav.height);''')


def follow(root,tree,out,edit):
    subprocess.run(["g++","-std=c++17","-O2","-Wall","-Wextra","-Werror",
                    root/"tools/pagani_follow_test.cpp","-o",out/"follow-test"],check=True)
    subprocess.run([out/"follow-test"],check=True)
    fb=tree/"iokit/Kernel/MiniIOMobileFramebuffer.cpp"
    shutil.copyfile(root/"tools/pagani_follow.h",fb.parent/"pagani_follow.h")
    a='#include "pagani_material.h"'
    edit(fb,a,'#define PKX_FOLLOW 1\n'+a)
    a='        const pkx_material_motion *z=&pkx_results[i];'
    edit(fb,a,a+r'''
        const pkx_follow &o=z->follow;
        adreno8_say("PKX-FX follow i=%u n=%u bad=%u x=%u y=%u,%u,%u span=%u,%u,%u abs=%u,%u,%u\n",
            i+1,o.n,o.invalid,o.xmax-o.xmin,o.ymax[0]-o.ymin[0],o.ymax[1]-o.ymin[1],
            o.ymax[2]-o.ymin[2],o.emax[0]-o.emin[0],o.emax[1]-o.emin[1],o.emax[2]-o.emin[2],
            o.absolute[0],o.absolute[1],o.absolute[2]);''')


def dock(root,tree,out,edit):
    subprocess.run(["g++","-std=c++17","-O2","-Wall","-Wextra","-Werror",
                    root/"tools/pagani_dock_test.cpp","-o",out/"dock-test"],check=True)
    subprocess.run([out/"dock-test"],check=True)
    fb=tree/"iokit/Kernel/MiniIOMobileFramebuffer.cpp"
    shutil.copyfile(root/"tools/pagani_dock.h",fb.parent/"pagani_dock.h")
    edit(fb,"static unsigned pkx_margin_step;",'''static unsigned pkx_margin_step;
#include "pagani_dock.h"
static pkx_dock pkx_bar;''')
    a="                static const unsigned marks[]={58,118,211};"
    edit(fb,a,r'''                if (sample>99000000 && sample<165000000 &&
                    !strcmp(pkx_waited[0].who,"backboardd") && pkx_waited[0].fence &&
                    pkx_waited[0].fence==__atomic_load_n(&s->drawn,__ATOMIC_ACQUIRE)) {
                    const uint64_t down=__atomic_load_n(&pkx_lab_press,__ATOMIC_ACQUIRE);
                    if (down && sample>=down && sample-down<1000000 && !pkx_marked(s->pixels()))
                        pkx_dock_sample(&pkx_bar,s->pixels(),sample,down,pkx_waited[0].fence);
                }
'''+a)
    a='    pkx_write_times("pages",&pkx_lab.drag);'
    edit(fb,a,r'''    adreno8_say("PKX-FX dock n=%u g=%u m=%u d=%u b=%u w=%u f=%u j=%u rep=%u lo=%u hi=%u dt=%u r=%u s=%u\n",
        pkx_bar.n,pkx_bar.gestures,pkx_bar.motion,pkx_bar.changed,pkx_bar.black,
        pkx_bar.white,pkx_bar.flat,pkx_bar.flash,pkx_bar.repeat,pkx_bar.min_mean,
        pkx_bar.max_mean,pkx_bar.max_jump,pkx_bar.min_range,pkx_bar.peak_range);
'''+a)


def quiet(root,tree,out,edit):
    subprocess.run(["g++","-std=c++17","-O2","-Wall","-Wextra","-Werror",
                    root/"tools/pagani_gap_test.cpp","-o",out/"gap-test"],check=True)
    subprocess.run([out/"gap-test"],check=True)
    fb=tree/"iokit/Kernel/MiniIOMobileFramebuffer.cpp"
    shutil.copyfile(root/"tools/pagani_gap.h",fb.parent/"pagani_gap.h")
    edit(fb,'#include "pagani_scan.inc"','#define PKX_QUIET 1\n#include "pagani_scan.inc"')
    edit(fb,"\tshown = began;",r'''    if (!gOnTheBeat && !gScan && !fFlipCount && fGraphics && surfaces[0] &&
        pkx_waited[0].fence && !strcmp(pkx_waited[0].who,"backboardd") &&
        pkx_waited[0].fence==__atomic_load_n(&surfaces[0]->drawn,__ATOMIC_ACQUIRE) &&
        fWidth==1216 && fHeight==2640 && fRowBytes==4864) {
        bool single=true;
        for (unsigned j=1;j<SWAP_LAYERS;++j)
            if (surfaces[j] || swapWord(swap,SWAP_SURFACE(j))) single=false;
        if (single) {
            pkx_quiet_start();
            began=mach_absolute_time();
        }
    }
    shown = began;''')


def configure(root,tree,out,edit):
    subprocess.run(["cc","-std=c11","-O2","-Wall","-Wextra","-Werror",
                    root/"tools/pagani_motion_test.c","-o",out/"motion-test"],check=True)
    subprocess.run([out/"motion-test"],check=True)
    shutil.copyfile(root/"tools/pagani_motion.h",tree/"pagani_motion.h")
    touch=tree/"pagani_touch.c"
    edit(touch,'#include <dev/board/time.h>',r'''#include <dev/board/time.h>
#include "pagani_motion.h"
uint64_t pkx_card_clock,pkx_lab_press,pkx_lab_move,pkx_lab_lift;
unsigned pkx_swipe_count;
static void pkx_post_lab(struct pkx_motion *m,uint64_t now,int physical,int healthy)
{
    uint64_t card=__atomic_load_n(&pkx_card_clock,__ATOMIC_ACQUIRE);
    int e=pkx_motion_tick(m,now,card,physical,healthy);
    if(e==PKX_NONE) return;
    if(e==PKX_PRESS) __atomic_store_n(&pkx_lab_press,now,__ATOMIC_RELEASE);
    if(e==PKX_DRAG) __atomic_store_n(&pkx_lab_move,now,__ATOMIC_RELEASE);
    if(e==PKX_LIFT) {
        __atomic_store_n(&pkx_lab_lift,now,__ATOMIC_RELEASE);
        __atomic_store_n(&pkx_swipe_count,m->pass,__ATOMIC_RELEASE);
    }
    hakios_touch_post(e==PKX_PRESS ? HAKIOS_TOUCH_DOWN :
        e==PKX_LIFT ? HAKIOS_TOUCH_UP : HAKIOS_TOUCH_MOVE,9,m->x,36044);
}''')
    edit(touch,'    unsigned step=0;',r'''    unsigned step=0;
    struct pkx_motion motion={0};
    uint32_t guest=0;
    int lab=exercise==1 && PE_parse_boot_argn("pkx_guest",&guest,sizeof guest) && guest==1;''')
    edit(touch,'        if (!get(ATTN)) {',r'''        if (!get(ATTN)) {
            if (lab) pkx_post_lab(&motion,now,1,0);''')
    edit(touch,'        sleep_ms(active?2:4);',r'''        if (lab && step==31 && !motion.stopped && motion.pass<6)
            pkx_post_lab(&motion,now,contacts||active||!get(ATTN),!errors);
        sleep_ms(active?2:4);''')
    fb=tree/"iokit/Kernel/MiniIOMobileFramebuffer.cpp"
    edit(fb,'static pkx_pacing pkx_pace;',r'''static pkx_pacing pkx_pace,pkx_lab;
extern "C" uint64_t pkx_card_clock,pkx_lab_press,pkx_lab_move,pkx_lab_lift;
extern "C" unsigned pkx_swipe_count;
static unsigned pkx_copy_changes,pkx_copy_busy,pkx_copy_edges,pkx_copy_n,pkx_copy_first;
static unsigned pkx_lab_same,pkx_lab_changed,pkx_lab_fence;
static bool pkx_link_busy();''')
    edit(fb,'#include "pagani_scan.inc"',r'''#include "pagani_scan.inc"
static bool pkx_link_busy() { return pkx_dsi && (pkx_dsi[2]&4u); }''')
    edit(fb,'                toPanel(fBase,s->pixels(),(size_t)fRowBytes*fPanelHeight);',r'''                const bool pkx_busy_before=pkx_link_busy();
                const uint32_t pkx_src_before=__atomic_load_n(&s->drawn,__ATOMIC_ACQUIRE);
                toPanel(fBase,s->pixels(),(size_t)fRowBytes*fPanelHeight);
                const bool pkx_busy_after=pkx_link_busy();
                ++pkx_copy_n;
                pkx_copy_busy+=pkx_busy_before;
                pkx_copy_edges+=pkx_busy_before!=pkx_busy_after;
                pkx_copy_first+=!pkx_busy_before && pkx_busy_after;
                pkx_copy_changes+=pkx_src_before!=pkx_waited[0].fence ||
                    pkx_src_before!=__atomic_load_n(&s->drawn,__ATOMIC_ACQUIRE);''')
    edit(fb,'                    const uint64_t start=pkx_cards[pkx_current].first;',r'''                    const uint64_t start=pkx_cards[pkx_current].first;
                    if (!pkx_current && start && pkx_cards[0].changes>=8 &&
                        sample>=start+3500000 && sample<start+6000000)
                        __atomic_store_n(&pkx_card_clock,start,__ATOMIC_RELEASE);''')
    edit(fb,'    pkx_present_sample(&pkx_pace,pkx_last_us,',r'''    if (pkx_native && pkx_waited[0].fence && !strcmp(pkx_waited[0].who,"backboardd")) {
        const uint64_t down=__atomic_load_n(&pkx_lab_press,__ATOMIC_ACQUIRE);
        const uint64_t move=__atomic_load_n(&pkx_lab_move,__ATOMIC_ACQUIRE);
        const uint64_t up=__atomic_load_n(&pkx_lab_lift,__ATOMIC_ACQUIRE);
        if (down && pkx_last_us>=down && pkx_last_us<down+1000000) {
            if (pkx_waited[0].fence==pkx_lab_fence) ++pkx_lab_same;
            else {
                ++pkx_lab_changed;
                pkx_lab_fence=pkx_waited[0].fence;
                pkx_present_sample(&pkx_lab,pkx_last_us,down,move,up,
                    micros(pkx_gpu_start-pkx_start),micros(ready-pkx_gpu_start),
                    micros(drawn-shown),pkx_present_at<=pkx_start ? micros(pkx_start-pkx_present_at) : 0);
            }
        }
    }
    pkx_present_sample(&pkx_pace,pkx_last_us,''')
    edit(fb,'    pkx_write_times("drag",&pkx_pace.drag);',r'''    adreno8_say("PKX-WALL pages sw=%u got=%u f=%u same=%u lag=%u n=%u busy=%u cross=%u rise=%u race=%u\n",
        __atomic_load_n(&pkx_swipe_count,__ATOMIC_ACQUIRE),pkx_lab.first_wait_n,pkx_lab_changed,
        pkx_lab_same,pkx_lab.first_wait_max,pkx_copy_n,pkx_copy_busy,pkx_copy_edges,pkx_copy_first,pkx_copy_changes);
    pkx_write_times("pages",&pkx_lab.drag);
    pkx_write_times("coast",&pkx_lab.release);
    if (pkx_pace.sequence) pkx_write_times("drag",&pkx_pace.drag);''')
    edit(fb,'    pkx_write_times("release",&pkx_pace.release);',
         '    if (pkx_pace.sequence) pkx_write_times("release",&pkx_pace.release);')
