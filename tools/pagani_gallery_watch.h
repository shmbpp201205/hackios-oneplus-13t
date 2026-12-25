/* One outstanding callback per process. Do not suspend threads or inspect UI data. */
#include <sys/sysctl.h>
#include <mach/mach_time.h>
#include <dispatch/dispatch.h>
static unsigned pkxGalleryApp, pkxGalleryPending, pkxGalleryLogged;
#ifdef PKX_PULSE
#include "pagani_pulse_sample.h"
#endif
static unsigned pkxGalleryNow(void)
{
    mach_timebase_info_data_t tb;
    if (mach_timebase_info(&tb) || !tb.denom) return 0;
    return (unsigned)(mach_absolute_time()*tb.numer/tb.denom/1000000ull);
}
static void pkxGalleryNote(unsigned start, unsigned hint, unsigned end)
{
    char line[88];
    int n=snprintf(line,sizeof(line),"PKX-GAL beat %u %d %u %u %u\n",
        pkxGalleryApp,getpid(),start,hint,end);
    if (n<=0 || n>=(int)sizeof(line)) return;
    int fd=open("/dev/console",O_WRONLY|O_NOCTTY);
    if (fd>=0) { (void)write(fd,line,(size_t)n); close(fd); }
}
#ifdef PKX_EARLY
/* Recheck one delayed dispatch without adding any further work to the main queue.
 * A suspended application can remain pending too. Keep the timestamp and PID. */
static unsigned pkxSlowLogged;
#ifdef PKX_SIGNAL
#define PKX_SLOW_LIMIT 10
#else
#define PKX_SLOW_LIMIT 6
#endif
static int pkxGalleryObserve(unsigned start)
{
#ifdef PKX_DAWN
    /* Follow an existing SpringBoard callback only during startup. The
     * regular checks for Settings and wallpaper extensions are unchanged. */
    if (!pkxGalleryApp) return start>=45000 && start<=90000;
#else
    (void)start;
#endif
    return pkxGalleryApp>=1;
}
static void pkxSlowCheck(void *ctx)
{
    unsigned start=(unsigned)(uintptr_t)ctx;
    if (__atomic_load_n(&pkxGalleryPending,__ATOMIC_ACQUIRE)!=start) return;
    unsigned hint=255;
    size_t n=sizeof(hint);
    if (sysctlbyname("kern.pkx_main_hint",&hint,&n,NULL,0) || n!=sizeof(hint)) hint=255;
    unsigned end=pkxGalleryNow();
    if (__atomic_load_n(&pkxGalleryPending,__ATOMIC_ACQUIRE)!=start ||
        end<start+750 || end>285000) return;
    unsigned count=__atomic_fetch_add(&pkxSlowLogged,1,__ATOMIC_RELAXED);
    if (count>=PKX_SLOW_LIMIT) return;
    char line[88];
    int length=snprintf(line,sizeof(line),"PKX-GAL slow %u %d %u %u %u\n",
        pkxGalleryApp,getpid(),start,hint,end);
    if (length>0 && length<(int)sizeof(line)) {
        int fd=open("/dev/console",O_WRONLY|O_NOCTTY);
        if (fd>=0) { (void)write(fd,line,(size_t)length); close(fd); }
    }
#ifdef PKX_SIGNAL
    unsigned detail[3]={0};
    size_t size=sizeof(detail);
    if (!sysctlbyname("kern.pkx_main_detail",detail,&size,NULL,0) &&
        size==sizeof(detail) && detail[0]!=255 &&
        __atomic_load_n(&pkxGalleryPending,__ATOMIC_ACQUIRE)==start) {
        length=snprintf(line,sizeof line,"PKX-GAL wait %u %d %u %u %u %u\n",
            pkxGalleryApp,getpid(),start,detail[0],detail[1],detail[2]);
        if (length>0 && length<(int)sizeof line) {
            int fd=open("/dev/console",O_WRONLY|O_NOCTTY);
            if (fd>=0) { (void)write(fd,line,(size_t)length); close(fd); }
        }
    }
#endif
    unsigned again=5000;
#ifdef PKX_SIGNAL
    if (end-start<2500) again=650;
#endif
    if (count+1<PKX_SLOW_LIMIT && end-start<26000)
        dispatch_after_f(dispatch_time(DISPATCH_TIME_NOW,again*(int64_t)NSEC_PER_MSEC),
            dispatch_get_global_queue(DISPATCH_QUEUE_PRIORITY_DEFAULT,0),ctx,pkxSlowCheck);
#ifdef PKX_PULSE
    if (pkxGalleryApp>=2 && end-start<1500) pkxPulseSample(start);
#ifdef PKX_DAWN
    if (!pkxGalleryApp && (count==0 || count==4 || count==6 || count==8))
        pkxPulseSample(start);
#endif
#endif
}
#endif
static void pkxGalleryCheck(void *ctx)
{
    unsigned start=(unsigned)(uintptr_t)ctx;
    if (__atomic_load_n(&pkxGalleryPending,__ATOMIC_ACQUIRE)!=start) return;
    unsigned hint=255;
    size_t n=sizeof(hint);
    if (sysctlbyname("kern.pkx_main_hint",&hint,&n,NULL,0) || n!=sizeof(hint)) hint=255;
    unsigned end=pkxGalleryNow();
#ifdef PKX_EARLY
    if (pkxGalleryObserve(start) && end>=start &&
        __atomic_load_n(&pkxGalleryPending,__ATOMIC_ACQUIRE)==start &&
        __atomic_load_n(&pkxSlowLogged,__ATOMIC_RELAXED)<PKX_SLOW_LIMIT)
        dispatch_after_f(dispatch_time(DISPATCH_TIME_NOW,800*NSEC_PER_MSEC),
            dispatch_get_global_queue(DISPATCH_QUEUE_PRIORITY_DEFAULT,0),ctx,pkxSlowCheck);
#endif
    if (__atomic_load_n(&pkxGalleryPending,__ATOMIC_ACQUIRE)!=start ||
        end<start+60 || end>start+250) return;
    if (__atomic_fetch_add(&pkxGalleryLogged,1,__ATOMIC_RELAXED)<6)
        pkxGalleryNote(start,hint,end);
#ifdef PKX_PULSE
    if (pkxGalleryApp==1) pkxPulseSample(start);
#endif
}
static void pkxGalleryPost(void *);
#ifdef PKX_RELAY
/* Preserve the original enqueue and acknowledgement times even when
 * the worker which writes this event runs considerably later. */
static void pkxGalleryDone(void *ctx)
{
    uintptr_t pair=(uintptr_t)ctx;
    char line[88];
    int n=snprintf(line,sizeof(line),"PKX-GAL done %u %d %u %u\n",
        pkxGalleryApp,getpid(),(unsigned)(pair>>32),(unsigned)pair);
    if (n<=0 || n>=(int)sizeof(line)) return;
    int fd=open("/dev/console",O_WRONLY|O_NOCTTY);
    if (fd>=0) { (void)write(fd,line,(size_t)n); close(fd); }
}
#endif
static void pkxGalleryAck(void *ctx)
{
    (void)ctx;
#ifdef PKX_RELAY
    static unsigned completed;
    unsigned posted=__atomic_load_n(&pkxGalleryPending,__ATOMIC_ACQUIRE);
#endif
    __atomic_store_n(&pkxGalleryPending,0,__ATOMIC_RELEASE);
#ifdef PKX_RELAY
    if (posted && pkxGalleryObserve(posted) && completed<6) {
        unsigned now=pkxGalleryNow();
        if (now>=posted+750 && now<=285000) {
            ++completed;
            dispatch_async_f(dispatch_get_global_queue(DISPATCH_QUEUE_PRIORITY_DEFAULT,0),
                (void *)(((uintptr_t)posted<<32)|now),pkxGalleryDone);
        }
    }
#endif
    unsigned delay=400;
    int post=__atomic_load_n(&pkxGalleryLogged,__ATOMIC_RELAXED)<6;
#ifdef PKX_EARLY
    if (pkxGalleryApp==1) delay=175;
    if ((pkxGalleryApp==2
#ifdef PKX_SIGNAL
         || pkxGalleryApp==1
#endif
         ) && !post && __atomic_load_n(&pkxSlowLogged,__ATOMIC_RELAXED)<PKX_SLOW_LIMIT) {
        post=1;
        delay=1000;
    }
#endif
    if (post)
        dispatch_after_f(dispatch_time(DISPATCH_TIME_NOW,delay*(int64_t)NSEC_PER_MSEC),
            dispatch_get_global_queue(DISPATCH_QUEUE_PRIORITY_DEFAULT,0),NULL,pkxGalleryPost);
}
static void pkxGalleryPost(void *ctx)
{
    (void)ctx;
    unsigned start=pkxGalleryNow();
    if (!start || start>285000) return;
    __atomic_store_n(&pkxGalleryPending,start,__ATOMIC_RELEASE);
    dispatch_async_f(dispatch_get_main_queue(),NULL,pkxGalleryAck);
    dispatch_after_f(dispatch_time(DISPATCH_TIME_NOW,64*NSEC_PER_MSEC),
        dispatch_get_global_queue(DISPATCH_QUEUE_PRIORITY_DEFAULT,0),
        (void *)(uintptr_t)start,pkxGalleryCheck);
}
static void pkxGalleryStart(unsigned app)
{
    pkxGalleryApp=app;
#ifdef PKX_PULSE
#ifdef PKX_DAWN
    if (app<=4) pkxPulseInit();
#else
    if (app>=1 && app<=4) pkxPulseInit();
#endif
#endif
    unsigned now=pkxGalleryNow();
    if (!now) return;
    if (app>=2) pkxGalleryNote(now,256,now);
    unsigned delay=app==0 && now<45000 ? 45000-now : 0;
    dispatch_after_f(dispatch_time(DISPATCH_TIME_NOW,delay*(int64_t)NSEC_PER_MSEC),
        dispatch_get_global_queue(DISPATCH_QUEUE_PRIORITY_DEFAULT,0),NULL,pkxGalleryPost);
}
