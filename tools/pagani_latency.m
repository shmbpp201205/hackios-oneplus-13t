/* Numeric timing only. No UI text, process list, images or input events. */
#include <mach/mach.h>
#include <sys/stat.h>
#if defined(PKX_EARLY) && __has_include("pagani_stride_profile.h")
#include "pagani_stride_profile.h"
#endif
#ifdef PKX_STRIDE
#ifdef PKX_HANDOFF
#ifdef PKX_FRAMES
#include "pagani_frames.h"
#ifdef PKX_DAWN
#define PKX_TRIAL_CACHE "/private/var/mobile/Library/Caches/pkx-dawn"
#elif defined(PKX_GLIDE)
#define PKX_TRIAL_CACHE "/private/var/mobile/Library/Caches/pkx-glide"
#elif defined(PKX_TEMPO)
#define PKX_TRIAL_CACHE "/private/var/mobile/Library/Caches/pkx-tempo"
#elif defined(PKX_PULSE)
#define PKX_TRIAL_CACHE "/private/var/mobile/Library/Caches/pkx-pulse"
#elif defined(PKX_SIGNAL)
#define PKX_TRIAL_CACHE "/private/var/mobile/Library/Caches/pkx-signal"
#elif defined(PKX_FLOW)
#define PKX_TRIAL_CACHE "/private/var/mobile/Library/Caches/pkx-flow"
#else
#define PKX_TRIAL_CACHE "/private/var/mobile/Library/Caches/pkx-frames"
#endif
/* Leave the newest second for delayed retire packets. This is the existing
 * background sampler, not the display or application main thread. */
static void pkxSaveFrames(unsigned now)
{
    static struct pkx_frame_row rows[PKX_FRAME_LIMIT];
    static size_t saved;
    static int fd=-2;
    size_t len=sizeof(rows);
    if (fd==-1 || sysctlbyname("kern.pkx_frame_times",rows,&len,NULL,0) ||
        len>sizeof(rows) || len%sizeof(rows[0])) return;
    size_t end=len/sizeof(rows[0]);
    while (end>saved && now<285000 && rows[end-1].done/1000+1001>now) --end;
    if (end>saved) {
        if (fd==-2) fd=open(PKX_TRIAL_CACHE "-motion-v1.bin",
            O_CREAT|O_EXCL|O_WRONLY|O_CLOEXEC|O_NOFOLLOW,0600);
        if (fd<0) return;
        size_t bytes=(end-saved)*sizeof(rows[0]);
        if (write(fd,rows+saved,bytes)!=(ssize_t)bytes) {close(fd);fd=-1;return;}
        saved=end;
    }
    if (fd>=0 && (now>=285000 || saved==PKX_FRAME_LIMIT)) {close(fd);fd=-1;}
}
#elif defined(PKX_RELAY)
#define PKX_TRIAL_CACHE "/private/var/mobile/Library/Caches/pkx-relay"
#else
#define PKX_TRIAL_CACHE "/private/var/mobile/Library/Caches/pkx-handoff"
#endif
#define PKX_IO_WORDS 23
#else
#define PKX_TRIAL_CACHE "/private/var/mobile/Library/Caches/pkx-stride"
#define PKX_IO_WORDS 18
#endif
/* Called only by the existing serial sampler. Save the numeric prefix
 * incrementally so a late reset cannot lose all foreground measurements. */
static void pkxSaveEvents(unsigned now)
{
#ifdef PKX_FRAMES
    pkxSaveFrames(now);
#endif
#ifdef PKX_TEMPO
    static uint32_t events[448][8];
#elif defined(PKX_SIGNAL)
    static uint32_t events[320][8];
#else
    static uint32_t events[192][8];
#endif
    static size_t saved;
    static int fd=-2;
    size_t len=sizeof(events);
    if (fd==-1) return;
    if (!sysctlbyname("kern.pkx_stride_events",events,&len,NULL,0) &&
        len<=sizeof(events) && !(len%sizeof(events[0])) && len>saved) {
        if (fd==-2)
            fd=open(PKX_TRIAL_CACHE "events-v1.bin",
                    O_CREAT|O_EXCL|O_WRONLY|O_CLOEXEC|O_NOFOLLOW,0600);
        if (fd>=0) {
            ssize_t n=write(fd,(const unsigned char *)events+saved,len-saved);
            if (n!=(ssize_t)(len-saved)) {close(fd);fd=-1;return;}
            saved=len;
        }
    }
    if (fd>=0 && (now>=285000 || saved==sizeof(events))) {close(fd);fd=-1;}
}
static unsigned pkxStrideGauge(const char *key,unsigned maximum)
{
    int value=0;
    size_t n=sizeof(value);
    if (sysctlbyname(key,&value,&n,NULL,0) || n!=sizeof(value) || value<1 ||
        (unsigned)value>maximum) return 0;
    return (unsigned)value;
}
#endif
static dispatch_queue_t pkxSampleQueue;
static int pkxSampleFD=-1;
static unsigned pkxLastPing,pkxMaxDelay,pkxSamples;
static char pkxRows[8192];
static size_t pkxUsed;
static void pkxPing(void *ctx)
{
    unsigned delay=pkxArtMS()-(unsigned)(uintptr_t)ctx;
#ifdef PKX_DEADLINE
    pkxCost(0,1,(unsigned)(uintptr_t)ctx,delay);
#endif
    __atomic_store_n(&pkxMaxDelay,delay,__ATOMIC_RELEASE);
    __atomic_store_n(&pkxLastPing,0,__ATOMIC_RELEASE);
}
static void pkxRecord(void *ctx)
{
    (void)ctx;
    unsigned now=pkxArtMS();
#ifdef PKX_EARLY
    pkxCheckEarly(now);
#endif
    if (pkxSampleFD<0) {
        if (now>150000) return;
#ifdef PKX_STRIDE
        const char *path=PKX_TRIAL_CACHE "-v1.csv";
#elif defined(PKX_EARLY)
        const char *path="/private/var/mobile/Library/Caches/pkx-early-v1.csv";
#elif defined(PKX_GALLERY)
        const char *path="/private/var/mobile/Library/Caches/pkx-gallery-v1.csv";
#elif defined(PKX_DEADLINE)
        const char *path="/private/var/mobile/Library/Caches/pkx-deadline-v1.csv";
#elif defined(PKX_QUEUE)
        const char *path="/private/var/mobile/Library/Caches/pkx-queue-v1.csv";
#elif defined(PKX_SAME)
        const char *path="/private/var/mobile/Library/Caches/pkx-same-v1.csv";
#elif defined(PKX_ACCOUNT)
        const char *path="/private/var/mobile/Library/Caches/pkx-account-v1.csv";
#elif defined(PKX_FAIR)
        const char *path="/private/var/mobile/Library/Caches/pkx-fair-v1.csv";
#else
        const char *path="/private/var/mobile/Library/Caches/pkx-latency-v1.csv";
#endif
        pkxSampleFD=open(path,O_CREAT|O_EXCL|O_WRONLY|O_CLOEXEC|O_NOFOLLOW,0600);
        if (pkxSampleFD<0) return;
    }
    uint64_t values[20]={0}; size_t len=sizeof(values);
    int valid=!sysctlbyname("kern.hakios.pkx_latency",values,&len,NULL,0) && len==sizeof(values);
#ifdef PKX_QUEUE
    uint64_t extra[16]={0}; len=sizeof(extra);
    valid=valid && !sysctlbyname("kern.pkx_queue_info",extra,&len,NULL,0) && len==sizeof(extra);
#endif
#ifdef PKX_STRIDE
    uint64_t io[PKX_IO_WORDS]={0}; len=sizeof(io);
    valid=valid && !sysctlbyname("kern.pkx_stride_info",io,&len,NULL,0) && len==sizeof(io);
#endif
    host_cpu_load_info_data_t cpu={0}; mach_msg_type_number_t count=HOST_CPU_LOAD_INFO_COUNT;
    mach_port_t h=mach_host_self();
    int measured=host_statistics(h,HOST_CPU_LOAD_INFO,(host_info_t)&cpu,&count)==KERN_SUCCESS;
    mach_port_deallocate(mach_task_self(),h);
    unsigned pending=__atomic_load_n(&pkxLastPing,__ATOMIC_ACQUIRE);
    unsigned delay=__atomic_exchange_n(&pkxMaxDelay,0,__ATOMIC_ACQ_REL);
    if (!pending) {
        __atomic_store_n(&pkxLastPing,now,__ATOMIC_RELEASE);
        dispatch_async_f(dispatch_get_main_queue(),(void *)(uintptr_t)now,pkxPing);
    }
    char row[1280];int n=snprintf(row,sizeof(row),"%u,%d,%d,%u,%u,%u,%u,%u,%u",now,valid,measured,
        cpu.cpu_ticks[CPU_STATE_USER],cpu.cpu_ticks[CPU_STATE_SYSTEM],cpu.cpu_ticks[CPU_STATE_IDLE],cpu.cpu_ticks[CPU_STATE_NICE],delay,pending?now-pending:0);
    for (unsigned i=0;i<20 && n>0 && n<600;i++) n+=snprintf(row+n,sizeof(row)-n,",%llu",(unsigned long long)values[i]);
#ifdef PKX_QUEUE
    for (unsigned i=0;i<16 && n>0 && n<600;i++) n+=snprintf(row+n,sizeof(row)-n,",%llu",(unsigned long long)extra[i]);
#endif
#ifdef PKX_GALLERY
    uint64_t gpu[24]={0}; len=sizeof(gpu);
    if (sysctlbyname("kern.pkx_gallery",gpu,&len,NULL,0) || len!=sizeof(gpu)) n=-1;
    for (unsigned i=0;i<24 && n>0 && n<1200;i++) n+=snprintf(row+n,sizeof(row)-n,",%llu",(unsigned long long)gpu[i]);
#endif
#ifdef PKX_STRIDE
    for (unsigned i=0;i<18 && n>0 && n<1200;i++) n+=snprintf(row+n,sizeof(row)-n,",%llu",(unsigned long long)io[i]);
    if (n>0 && n<1200) n+=snprintf(row+n,sizeof(row)-n,",%u,%u",
        pkxStrideGauge("hw.activecpu",8),pkxStrideGauge("hw.thermal.hottest",1500));
#ifdef PKX_HANDOFF
    for (unsigned i=18;i<PKX_IO_WORDS && n>0 && n<1200;i++)
        n+=snprintf(row+n,sizeof(row)-n,",%llu",(unsigned long long)io[i]);
    /* Read only this SpringBoard's main-thread hint. No new main-queue work. */
    unsigned hint=255;
    if (pending && now-pending>=250 && now<=90000) {
        size_t bytes=sizeof(hint);
        if (sysctlbyname("kern.pkx_main_hint",&hint,&bytes,NULL,0) ||
            bytes!=sizeof(hint) || hint>255) hint=255;
    }
    if (n>0 && n<1200) n+=snprintf(row+n,sizeof(row)-n,",%u",hint);
#endif
#endif
    if (n>0 && n<1200 && pkxUsed+n+1<=sizeof(pkxRows)) {
        memcpy(pkxRows+pkxUsed,row,n);pkxUsed+=n;pkxRows[pkxUsed++]='\n';
    }
    ++pkxSamples;
#if defined(PKX_FAIR) || defined(PKX_ACCOUNT)
#ifdef PKX_STRIDE
    const char *key="kern.pkx_io_info", *dest=PKX_TRIAL_CACHE "io-v1.bin";
    if (!(pkxSamples%20) || now>=285000) pkxSaveEvents(now);
#elif defined(PKX_EARLY)
    const char *key="kern.pkx_io_info", *dest="/private/var/mobile/Library/Caches/pkx-earlyio-v1.bin";
#elif defined(PKX_GALLERY)
    const char *key="kern.pkx_io_info", *dest="/private/var/mobile/Library/Caches/pkx-galleryio-v1.bin";
#elif defined(PKX_DEADLINE)
    const char *key="kern.pkx_io_info", *dest="/private/var/mobile/Library/Caches/pkx-deadlineio-v1.bin";
#elif defined(PKX_QUEUE)
    const char *key="kern.pkx_io_info", *dest="/private/var/mobile/Library/Caches/pkx-queueio-v1.bin";
#elif defined(PKX_SAME)
    const char *key="kern.pkx_io_info", *dest="/private/var/mobile/Library/Caches/pkx-sameio-v1.bin";
#elif defined(PKX_ACCOUNT)
    const char *key="kern.pkx_io_info", *dest="/private/var/mobile/Library/Caches/pkx-io-v1.bin";
#else
    const char *key="kern.pkx_sync_info", *dest="/private/var/mobile/Library/Caches/pkx-sync-v1.bin";
#endif
    if (!(pkxSamples%40) || now>=285000) {
        uint64_t sync[33]={now}; size_t bytes=32*sizeof(uint64_t);
        if (!sysctlbyname(key,sync+1,&bytes,NULL,0) && bytes==32*sizeof(uint64_t)) {
            static int fd=-2;
            if (fd==-2) fd=open(dest,O_CREAT|O_EXCL|O_WRONLY|O_CLOEXEC|O_NOFOLLOW,0600);
            if (fd>=0 && (write(fd,sync,sizeof(sync))!=sizeof(sync) || now>=285000)) {close(fd);fd=-1;}
        }
    }
#endif
    if (pkxUsed>6900 || !(pkxSamples%20) || now>=285000) {
        if (write(pkxSampleFD,pkxRows,pkxUsed)!=(ssize_t)pkxUsed) { close(pkxSampleFD);return; }
        pkxUsed=0;
    }
    if (now>=285000 || pkxSamples>=1200) {close(pkxSampleFD);return;}
    dispatch_after_f(dispatch_time(DISPATCH_TIME_NOW,250*NSEC_PER_MSEC),pkxSampleQueue,NULL,pkxRecord);
}
static void pkxStartSampling(void)
{
#ifdef PKX_GALLERY
    pkxGalleryStart(0);
#endif
    pkxSampleQueue=dispatch_queue_create("pkx.sampling",DISPATCH_QUEUE_SERIAL);
    if (pkxSampleQueue) dispatch_async_f(pkxSampleQueue,NULL,pkxRecord);
}
