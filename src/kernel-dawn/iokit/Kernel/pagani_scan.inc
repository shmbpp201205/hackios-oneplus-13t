/* PKX110 only. Both resources are in the live panel's mdss_dsi_ctrl0 reg
 * list. All accesses are reads. Do not send commands intended for AA569. */
#include "pagani_panel.h"
static void *mapPhysical(uint64_t, uint64_t, IOOptionBits);
static volatile const uint32_t *pkx_intf, *pkx_dsi;
static pkx_scan pkx_origin;
static unsigned pkx_hz;
#ifdef PKX_QUIET
#include "pagani_gap.h"
static pkx_gap pkx_window;
static unsigned pkx_in_gap,pkx_no_gap;
static uint64_t pkx_sync_us;
#ifdef PKX_EARLY_WINDOW
static unsigned pkx_bad_line,pkx_recheck,pkx_timed_out,pkx_max_sync;
#ifdef PKX_NARROW
static unsigned pkx_copy_peak_us,pkx_copy_after_entry,pkx_copy_elapsed_max;
static uint64_t pkx_admission_us;
#ifdef PKX_WAKE_LEAD
static unsigned pkx_latest_entry;
#ifdef PKX_LINE_RESAMPLE
static unsigned pkx_reread,pkx_valid_reread;
#endif
#endif
#endif
#endif
#endif

static pkx_scan pkx_scan_now()
{
    return {micros(mach_absolute_time()),pkx_intf[0xac/4],pkx_intf[0xa4/4],
            pkx_intf[0x298/4]>>16};
}

static void pkx_measure_panel()
{
    unsigned guest=0;
    if (!PE_parse_boot_argn("pkx_guest",&guest,sizeof guest) || guest!=1 ||
        gFlip || vinfo.v_width!=1216 || vinfo.v_height!=2640 ||
        vinfo.v_rowbytes!=4864 || vinfo.v_depth!=32 || pkx_intf) return;
    pkx_intf=(volatile const uint32_t *)mapPhysical(0x0ae36000,0x300,kIOMapInhibitCache);
    if (!pkx_intf || pkx_intf[0x2b4/4]!=0x80000001u) return;
    pkx_dsi=(volatile const uint32_t *)mapPhysical(0x0ae94000,0x1000,kIOMapInhibitCache);
    if (!pkx_dsi) return;
    pkx_origin=pkx_scan_now();
    bool stable=true;
    unsigned ok=0, rises=0, active=0, measurements=0;
#ifdef PKX_LINE_PROBE
    unsigned resets=0, lo=65535, hi=0;
#endif
    const uint32_t mode=pkx_intf[0x288/4];
#ifdef PKX_WINDOW_RETRY
    for (unsigned i=0;i<3 && ok<2;i++) {
#else
    for (unsigned i=0;i<2;i++) {
#endif
        pkx_scan begin=pkx_scan_now(),end=begin;
        unsigned busy=0,rising=0,n=0;
        bool prev=(pkx_dsi[2]&4)!=0;
#ifdef PKX_LINE_PROBE
        unsigned wraps=0, line=pkx_intf[0x298/4]&65535;
#endif
        do {
            IOSleep(1);
            const bool bit=(pkx_dsi[2]&4)!=0;
#ifdef PKX_LINE_PROBE
            unsigned next=pkx_intf[0x298/4]&65535;
#ifdef PKX_QUIET
            pkx_gap_observe(&pkx_window,next,bit);
#endif
            if (next<lo) lo=next;
            if (next>hi) hi=next;
            wraps+=pkx_line_wrap(line,next);
            line=next;
#endif
            busy+=bit;
            rising+=bit && !prev;
            prev=bit;
            ++n;
            end=pkx_scan_now();
        } while(n<480 && end.us>=begin.us && end.us-begin.us<400000);
        stable=stable && pkx_intf[0x2b4/4]==0x80000001u && pkx_intf[0x288/4]==mode;
#ifdef PKX_LINE_PROBE
        resets+=wraps;
        ok+=pkx_120_command(pkx_elapsed(begin,end),n,busy,rising,wraps,(mode&(1u<<20))!=0,stable);
#else
        ok+=pkx_120_probe(pkx_elapsed(begin,end),n,busy,rising,(mode&(1u<<20))!=0,stable);
#endif
        rises+=rising; active+=busy; measurements+=n;
    }
    pkx_scan d=pkx_elapsed(pkx_origin,pkx_scan_now());
#ifdef PKX_WINDOW_RETRY
    if (pkx_120_confirmed(d,ok,measurements,active,rises,resets,(mode&(1u<<20))!=0,stable))
        pkx_hz=120;
#else
    if (ok==2) pkx_hz=120;
#endif
#ifdef PKX_LINE_PROBE
    adreno8_say("PKX-PERF lines lo=%u hi=%u reset=%u\n",lo,hi,resets);
#endif
#ifdef PKX_QUIET
    if (pkx_hz==120) (void)pkx_gap_fit(&pkx_window);
#endif
    adreno8_say("PKX-PERF scan us=%u f=%u m=%u t=%u mode=%x b=%u/%u r=%u q=%u hz=%u\n",
        (unsigned)d.us,d.ticks,d.transfers,d.te,mode,active,measurements,rises,ok,pkx_hz);
}
static void pkx_end_panel()
{
    if (!pkx_dsi || !pkx_origin.us) return;
    pkx_scan d=pkx_elapsed(pkx_origin,pkx_scan_now());
    adreno8_say("PKX-PERF scan_end us=%llu f=%u m=%u t=%u hz=%u\n",
        (unsigned long long)d.us,d.ticks,d.transfers,d.te,pkx_hz);
#ifdef PKX_QUIET
    adreno8_say("PKX-PERF gap at=%u len=%u ok=%u miss=%u avg=%u\n",
        pkx_window.start,pkx_window.span,pkx_in_gap,pkx_no_gap,
        (unsigned)(pkx_sync_us/(pkx_in_gap+pkx_no_gap+1)));
#ifdef PKX_EARLY_WINDOW
#ifdef PKX_LINE_RESAMPLE
    adreno8_say("PKX-WALL wake bad=%u again=%u out=%u max=%u rr=%u rv=%u\n",
        pkx_bad_line,pkx_recheck,pkx_timed_out,pkx_max_sync,pkx_reread,pkx_valid_reread);
#else
    adreno8_say("PKX-WALL wake bad=%u again=%u out=%u max=%u\n",
        pkx_bad_line,pkx_recheck,pkx_timed_out,pkx_max_sync);
#endif
#ifdef PKX_NARROW
#ifdef PKX_WAKE_LEAD
    adreno8_say("PKX-WALL lead n=%u c=%u a=%u t=%u p=%u\n",pkx_gap_lead_entry(&pkx_window),
                pkx_copy_peak_us,pkx_copy_after_entry,pkx_copy_elapsed_max,pkx_latest_entry);
#else
    adreno8_say("PKX-WALL guard n=%u c=%u a=%u t=%u\n",pkx_gap_entry(&pkx_window),
                pkx_copy_peak_us,pkx_copy_after_entry,pkx_copy_elapsed_max);
#endif
#endif
#endif
#endif
}
#ifdef PKX_QUIET
/* Called only by the presenter after completion, before fLock, and while
 * the swap still owns its surfaces. Never write to a display register.
 * Try for one 120 Hz interval, optionally two if a wakeup was late.
 * If the link drifts or the scheduler
 * runs late, the normal presenter retains the frame and its fence checks. */
static void pkx_quiet_start()
{
#ifdef PKX_NARROW
    pkx_admission_us=0;
#endif
    if (!pkx_dsi || pkx_hz!=120 || !pkx_window.span ||
        pkx_intf[0x2b4/4]!=0x80000001u || !(pkx_intf[0x288/4]&(1u<<20))) return;
    uint64_t before=micros(mach_absolute_time()),now=before;
    bool ok=false;
#ifdef PKX_LINE_RESAMPLE
    bool reread=false;
#endif
#ifdef PKX_RETRY_WINDOW
    const unsigned attempts=10,limit=16800;
#else
    const unsigned attempts=6,limit=8550;
#endif
    for (unsigned attempt=0;attempt<attempts;attempt++) {
        unsigned line=pkx_intf[0x298/4]&65535u;
#ifdef PKX_EARLY_WINDOW
        bool busy=(pkx_dsi[2]&4u)!=0;
#ifdef PKX_NARROW
#ifdef PKX_WAKE_LEAD
        unsigned entered=0;
        int wait=pkx_gap_lead(&pkx_window,line,busy,&entered);
#ifdef PKX_LINE_RESAMPLE
        if (wait<0 && pkx_gap_resample(&pkx_window,line,reread,before,now,limit) &&
            pkx_intf[0x2b4/4]==0x80000001u && (pkx_intf[0x288/4]&(1u<<20))) {
            reread=true;
            ++pkx_reread;
            line=pkx_intf[0x298/4]&65535u;
            busy=(pkx_dsi[2]&4u)!=0;
            now=micros(mach_absolute_time());
            if (now<before || now-before>=limit) break;
            wait=pkx_gap_lead(&pkx_window,line,busy,&entered);
            if (wait>=0) ++pkx_valid_reread;
        }
#endif
        if (!wait && entered>pkx_latest_entry) pkx_latest_entry=entered;
#else
        int wait=pkx_gap_narrow(&pkx_window,line,busy);
#endif
        if (!wait) pkx_admission_us=micros(mach_absolute_time());
#else
        int wait=pkx_gap_target(&pkx_window,line,busy,true);
#endif
        if (wait<0) ++pkx_bad_line;
        if (wait>0 && busy && pkx_gap_wait(&pkx_window,line,busy)<0) ++pkx_recheck;
#else
        int wait=pkx_gap_wait(&pkx_window,line,(pkx_dsi[2]&4u)!=0);
#endif
        if (!wait) { ok=true; break; }
        if (wait<0 || now<before || now-before+(unsigned)wait>limit || attempt+1==attempts) break;
#ifdef PKX_FIRST_WINDOW
        /* Wake a little earlier for the last check. A transient busy read
         * still rejects the entire window. No thread sleeps under fLock. */
        if (wait>=1800) IOSleep((wait-800)/1000);
#else
        if (wait>=1600) IOSleep((wait-600)/1000);
#endif
#ifdef PKX_WAKE_LEAD
        else if (unsigned sleep=pkx_sleep_part((unsigned)wait))
            delay_for_interval(sleep,NSEC_PER_USEC);
        else {
            /* No lock, no interrupt masking, no repeated MMIO polling.
             * Cap both clock time and iterations even if the timer stalls. */
            const uint64_t begin=micros(mach_absolute_time());
            for (unsigned i=0;i<32768;i++) {
                const uint64_t stamp=micros(mach_absolute_time());
                if (stamp<begin || stamp-begin>=(unsigned)wait) break;
                __asm__ volatile("yield");
            }
        }
#else
        else delay_for_interval((unsigned)wait,NSEC_PER_USEC);
#endif
        now=micros(mach_absolute_time());
#ifdef PKX_WAKE_LEAD
        if (now<before || now-before>limit) break;
#endif
    }
#ifdef PKX_EARLY_WINDOW
    if (!ok) ++pkx_timed_out;
    if (now>=before && now-before>pkx_max_sync) pkx_max_sync=(unsigned)(now-before);
#endif
    if (ok) ++pkx_in_gap;
    else ++pkx_no_gap;
    if (now>=before) pkx_sync_us+=now-before;
    if (pkx_in_gap+pkx_no_gap>=96 && pkx_no_gap>pkx_in_gap/4) pkx_window.span=0;
}
#endif
