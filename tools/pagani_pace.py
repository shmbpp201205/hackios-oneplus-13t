"""Instrument only the PKX110 development kernel. No register programming here."""
import shutil
import subprocess


def configure(root, tree, out, edit, profile):
    cpus, speed, depth=profile
    if not (cpus in (2,4) and speed in (1,6) and depth in (1,2)):
        raise ValueError("Unknown performance trial")
    kit=tree/"iokit/Kernel"
    head=root/"tools/pagani_frame_timing.h"
    shutil.copyfile(head,kit/head.name)
    subprocess.run(["g++","-std=c++17","-O2","-Wall","-Wextra","-Werror",
                    root/"tools/pagani_frame_test.cpp","-o",out/"frame-test"],check=True)
    subprocess.run([out/"frame-test"],check=True)
    log=tree/"loader_return.c"
    edit(log,'"PAGANI-HOME ", "PKX-EXIT ",',
         '"PAGANI-HOME ", "PKX-EXIT ", "PKX-VIEWS ", "PKX-PERF ", "pagani: USB report ", '
         '"pagani: USB monitor ", "hakios: audio: the speaker ", "hakios: audio: playing", '
         '"exec: abort by audiomxd[",')
    # Keep late presentation information even on long animated sessions. No
    # change to the underlying GPU work, process exit or fault journals.
    edit(log,"    pkx_trace_request(line);",r'''    pkx_trace_request(line);
    if (!__builtin_strncmp(line,"pagani: A830 ",13)) {
        const char *p=line+13;
        if (!__builtin_strncmp(p,"submit client=",14) ||
            !__builtin_strncmp(p,"done client=",12)) {
            if (!__builtin_strncmp(p,"submit client=pkx_draw ",23) ||
                !__builtin_strncmp(p,"done client=pkx_draw ",21)) return true;
            return false;
        }
    }''')
    fb=kit/"MiniIOMobileFramebuffer.cpp"
    edit(fb,"static uint32_t pkx_shown_count,pkx_native_count,pkx_restore_count;",r'''#include "pagani_frame_timing.h"
extern "C" uint64_t pkx_press_us, pkx_motion_us, pkx_release_us;
static pkx_pacing pkx_pace;
static uint64_t pkx_queued_at[2],pkx_present_at;
static uint32_t pkx_shown_count,pkx_native_count,pkx_restore_count;
static void pkx_write_times(const char *kind, const pkx_times *s)
{
    unsigned n=s->count ? s->count : 1;
    adreno8_say("PKX-PERF %s n=%u us=%llu p50=%u p95=%u max=%u l25=%u l50=%u q=%u w=%u g=%u c=%u\n",
        kind,s->count,(unsigned long long)s->sum,pkx_percentile(s,50),pkx_percentile(s,95),s->worst,
        s->late,s->very_late,(unsigned)(s->queued/n),(unsigned)(s->wait/n),
        (unsigned)(s->gpu/n),(unsigned)(s->copy/n));
}''')
    edit(fb,"    adreno8_say(\"pagani: A830 display shown=",r'''    pkx_write_times("drag",&pkx_pace.drag);
    pkx_write_times("release",&pkx_pace.release);
    adreno8_say("PKX-PERF presses=%u moving=%u first_sum=%llu first_max=%u\n",
        pkx_pace.sequence,pkx_pace.first_wait_n,(unsigned long long)pkx_pace.first_wait_sum,pkx_pace.first_wait_max);
    adreno8_say("pagani: A830 display shown=''')
    edit(fb,"\tmemcpy(fSwap[slot], swap, SWAP_SIZE);",
         "\tstatic_assert(SWAP_QUEUE==2,\"check timing array size\");\n\tpkx_queued_at[slot]=now;\n\tmemcpy(fSwap[slot], swap, SWAP_SIZE);")
    edit(fb,"\t\tfShowFresh = fSwapFresh[fSwapFirst];",
         "\t\tpkx_present_at=pkx_queued_at[fSwapFirst];\n\t\tfShowFresh = fSwapFresh[fSwapFirst];")
    edit(fb,"    pkx_client pkx_waited[SWAP_LAYERS]={};",
         "    uint64_t pkx_start=began, pkx_gpu_start=mach_absolute_time();\n    pkx_client pkx_waited[SWAP_LAYERS]={};")
    edit(fb,"    pkx_last_us=micros(drawn);",r'''    pkx_last_us=micros(drawn);
    pkx_present_sample(&pkx_pace,pkx_last_us,
        __atomic_load_n(&pkx_press_us,__ATOMIC_ACQUIRE),
        __atomic_load_n(&pkx_motion_us,__ATOMIC_ACQUIRE),
        __atomic_load_n(&pkx_release_us,__ATOMIC_ACQUIRE),
        micros(pkx_gpu_start-pkx_start),micros(ready-pkx_gpu_start),
        micros(drawn-shown),pkx_present_at<=pkx_start ? micros(pkx_start-pkx_present_at) : 0);''')
    touch=tree/"pagani_touch.c"
    edit(touch,"static unsigned publish(",r'''/* Only physical S3910 input, never the initial lab swipe or hardware keys.
 * No coordinates, touch contents or text are exported. */
uint64_t pkx_press_us, pkx_motion_us, pkx_release_us;
static unsigned publish(''')
    edit(touch,"    *prev=*frame;",r'''    unsigned old_mask=0, moved=0;
    for (unsigned j=0;j<S3910_CONTACTS;++j) {
        const struct s3910_contact *a=&prev->contact[j],*b=&frame->contact[j];
        if (a->active) old_mask|=1u<<j;
        if (a->active && b->active && (a->x!=b->x || a->y!=b->y)) moved=1;
    }
    if (!old_mask && mask) __atomic_store_n(&pkx_press_us,now_us(),__ATOMIC_RELEASE);
    if (moved) __atomic_store_n(&pkx_motion_us,now_us(),__ATOMIC_RELEASE);
    if (old_mask && !mask) __atomic_store_n(&pkx_release_us,now_us(),__ATOMIC_RELEASE);
    *prev=*frame;''')
    edit(touch,"uint64_t due=began+64000000;","uint64_t due=began+94000000;")
    hfi=tree/"bsd/dev/adreno8/adreno8_hfi.c"
    # Retain the stock speed/voltage table and GMU's queue-drain and ACK
    # requirements. Start reducing the ceiling before the board guard.
    for k,original,reduced in (("HOT",700,565),("COOL",600,515),("CUT",750,610)):
        line=next(s for s in hfi.read_text().splitlines() if s.startswith("#define SPEED_"+k+"_TENTHS"))
        assert line.endswith(str(original))
        edit(hfi,line,line.replace(str(original),str(reduced)))
    edit(hfi,"static uint32_t hfi_irqs;",r'''static uint32_t pkx_peak_mhz=160,pkx_touches,pkx_throttles,pkx_vote_errors,pkx_drains;
static void pkx_governor_stats(void);
static uint32_t hfi_irqs;''')
    edit(hfi,"    pkx_screen_report();","    pkx_governor_stats();\n    pkx_screen_report();")
    edit(hfi,"void\nadreno8_speed_tick(void)",r'''static void
pkx_governor_stats(void)
{
    uint32_t now=0,changes=0;
    adreno8_speed_state(&now,&changes);
    printf("PKX-PERF mhz=%u peak=%u changes=%u touch=%u limit=%u drain=%u errors=%u\n",
        now,pkx_peak_mhz,changes,pkx_touches,pkx_throttles,pkx_drains,pkx_vote_errors);
}

void
adreno8_speed_tick(void)''')
    edit(hfi,"if (want == adreno8_speed_now) {",
         "if (adreno8_speed_limit<adreno8_speed_asked || pkx_battery_limit) ++pkx_throttles;\n\tif (want == adreno8_speed_now) {")
    edit(hfi,'if (!adreno8_context_drained("GPU speed", SPEED_DRAIN_US)) {',
         'if (!adreno8_context_drained("GPU speed", SPEED_DRAIN_US)) {\n\t\t++pkx_drains;')
    edit(hfi,'if (!adreno8_hfi_send(30, msg, 3, "GPU speed")) {',
         'if (!adreno8_hfi_send(30, msg, 3, "GPU speed")) {\n\t\t++pkx_vote_errors;')
    edit(hfi,"adreno8_speed_now = want;",r'''adreno8_speed_now = want;
    if (touch_boost) ++pkx_touches;
    if (adreno8_gx_hz[want]/1000000u>pkx_peak_mhz) pkx_peak_mhz=adreno8_gx_hz[want]/1000000u;''')
    thermal=tree/"thermal.c"
    edit(thermal,"static volatile bool pagani_sample_ok;",r'''static volatile bool pagani_sample_ok;
extern void AnnibaleGPUIdleSpeed(void);
extern unsigned int vm_page_free_count,vm_page_wire_count,vm_page_active_count;
static unsigned pkx_min_free=~0u,pkx_max_wired,pkx_min_at,pkx_tmax;''')
    edit(thermal,"            loader_return();\n        }\n\t\tif (mode >= 2) {",r'''            loader_return();
        }
        AnnibaleGPUIdleSpeed();
        unsigned avail=vm_page_free_count, wired=vm_page_wire_count;
        if (avail<pkx_min_free) { pkx_min_free=avail; pkx_min_at=looks; }
        if (wired>pkx_max_wired) pkx_max_wired=wired;
        if (t>0 && (unsigned)t>pkx_tmax) pkx_tmax=(unsigned)t;
        if (looks==100 || looks==275)
            say("PKX-PERF sec=%u min_free=%u at=%u max_wire=%u active=%u tsens=%u\n",
                looks,pkx_min_free,pkx_min_at,pkx_max_wired,vm_page_active_count,pkx_tmax);
		if (mode >= 2) {''')


def chart(root,tree,out,edit):
    kit=tree/"iokit/Kernel"
    head=root/"tools/pagani_chart.h"
    shutil.copyfile(head,kit/head.name)
    subprocess.run(["g++","-std=c++17","-O2","-Wall","-Wextra","-Werror",
                    root/"tools/pagani_chart_test.cpp","-o",out/"chart-test"],check=True)
    subprocess.run([out/"chart-test"],check=True)
    edit(tree/"loader_return.c",'"PKX-VIEWS ", "PKX-PERF ",',
         '"PKX-CHART ", "PKX-FX ", "PKX-BAND ", "PKX-CARD ", "PKX-VIEWS ", "PKX-PERF ",')
    fb=kit/"MiniIOMobileFramebuffer.cpp"
    edit(fb,'#include "pagani_frame_timing.h"',r'''#include "pagani_frame_timing.h"
#include "pagani_chart.h"
static pkx_card pkx_cards[2];
static unsigned pkx_current;
static void pkx_card_report()
{
    for (unsigned i=0;i<2;i++) {
        const pkx_card *c=&pkx_cards[i];
        const pkx_times *a=&c->animation;
        unsigned n=a->count ? a->count : 1;
        adreno8_say("PKX-CARD i=%u t=%llu f=%u seen=%u n=%u move=%u us=%llu p=%u,%u l=%u,%u g=%u q=%u\n",
            i+1,(unsigned long long)c->first,c->fence,c->seen,a->count,c->changes,
            (unsigned long long)a->sum,pkx_percentile(a,50),pkx_percentile(a,95),
            a->late,a->very_late,(unsigned)(a->gpu/n),(unsigned)(a->queued/n));
        if (!c->seen) continue;
        for (unsigned j=0;j<4;j++) {
            const pkx_band *b=&c->rows[j];
            adreno8_say("PKX-BAND i=%u r=%u s=%u a=%u b=%u w=%u m=%u x=%u\n",
                i+1,j,b->stripe,b->low,b->high,b->width,b->center,b->reversals);
        }
    }
}''')
    edit(fb,'    pkx_write_times("drag",&pkx_pace.drag);',
         '    pkx_card_report();\n    pkx_write_times("drag",&pkx_pace.drag);')
    edit(fb,"                pkx_native=true;",r'''                pkx_native=true;
                uint64_t sample=micros(mach_absolute_time());
                if (sample>=98500000 && sample<=269000000 &&
                    !strcmp(pkx_waited[0].who,"backboardd") && pkx_waited[0].fence &&
                    pkx_marked(s->pixels())) {
                    if (!pkx_current && pkx_cards[0].first && sample>pkx_cards[0].first+20000000)
                        pkx_current=1;
                    pkx_card_sample(&pkx_cards[pkx_current],s->pixels(),sample,pkx_waited[0].fence,
                        micros(pkx_gpu_start-pkx_start),micros(ready-pkx_gpu_start),
                        pkx_present_at<=pkx_start ? micros(pkx_start-pkx_present_at) : 0);
                }''')
