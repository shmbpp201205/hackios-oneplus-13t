/* Measurements for the 24B119 stock grid in the disposable PKX110 guest.
 * Do not copy labels, strings from app content, or image data into the log.
 * The icon provider ABI matches the two methods used by the Dodge display
 * port. In the hands-on build only observe the image method and only
 * replace a positively identified faded result with its own artwork. */
#ifdef PKX_STUDIO
#include <stdarg.h>
static void pkxStockLog(const char *format,...) __attribute__((format(printf,1,2)));
static void pkxStockLog(const char *format,...)
{
    char line[157]="PKX-ART ";
    va_list ap;
    va_start(ap,format);
    int n=vsnprintf(line+8,sizeof(line)-9,format,ap);
    va_end(ap);
    if (n<=0 || (unsigned)n>=sizeof(line)-9) return;
    line[8+n]='\n';
    int fd=open("/dev/console",O_WRONLY|O_NOCTTY);
    if (fd>=0) { (void)write(fd,line,9+(size_t)n); close(fd); }
}
static unsigned pkxArtMS(void)
{
    mach_timebase_info_data_t tb={0};
    if (mach_timebase_info(&tb)!=0 || !tb.denom) return 0;
    return (unsigned)(mach_absolute_time()*tb.numer/tb.denom/1000000ull);
}
#ifdef PKX_WATCH_APP
#include "pagani_app_sample.m"
#endif
#ifdef PKX_DEADLINE
#ifdef PKX_GALLERY
#include "pagani_gallery_watch.h"
#endif
#ifdef PKX_RELAY
#include <pthread.h>
/* Measure the first launch separately from subsequent foreground transitions.
 * Only subtract the calling thread's own clocks on the process main thread. */
static uint64_t pkxLaunchClocks[3];
static unsigned pkxLaunchStart;
static int pkxLaunchRead(uint64_t clocks[3])
{
    size_t len=3*sizeof(uint64_t);
    return pthread_main_np() && !sysctlbyname("kern.pkx_self_time",clocks,&len,NULL,0)
        && len==3*sizeof(uint64_t) && clocks[0];
}
static void pkxLaunchReport(void *unused)
{
    (void)unused;
    pkxStockLog("launch %d %u %llu %llu %llu",getpid(),pkxLaunchStart,
        (unsigned long long)pkxLaunchClocks[0],(unsigned long long)pkxLaunchClocks[1],
        (unsigned long long)pkxLaunchClocks[2]);
}
static void pkxLaunchFinish(void)
{
    uint64_t end[3]={0};
    if (!pkxLaunchStart || !pkxLaunchRead(end)) return;
    for (unsigned i=0;i<3;++i) {
        if (end[i]<pkxLaunchClocks[i]) return;
        end[i]-=pkxLaunchClocks[i];
    }
    if (!end[0] || end[0]>300000000 || end[1]>300000000 || end[2]>300000000) return;
    memcpy(pkxLaunchClocks,end,sizeof(end));
    dispatch_async_f(dispatch_get_global_queue(DISPATCH_QUEUE_PRIORITY_DEFAULT,0),NULL,pkxLaunchReport);
}
#endif
/* Main queue only. Deltas span two callbacks and include the gap before
 * the later dispatch. Never interpret the whole period as a blocked UI. */
struct pkxBeatCost {
    unsigned app, start, delay;
    uint64_t span, runnable, run;
};
static void pkxCostLog(void *ctx)
{
    const struct pkxBeatCost *s=ctx;
    pkxStockLog("cost %u %u %u %llu %llu %llu",s->app,s->start,s->delay,
        (unsigned long long)s->span,(unsigned long long)s->runnable,(unsigned long long)s->run);
}
static void pkxCost(unsigned app,unsigned generation,unsigned start,unsigned delay)
{
    static uint64_t previous[3];
    static unsigned lastGeneration,count;
    static struct pkxBeatCost entries[8];
    if (count>=8 || start<45000) return;
    uint64_t t[3]={0};
    size_t n=sizeof(t);
    if (sysctlbyname("kern.pkx_self_time",t,&n,NULL,0) || n!=sizeof(t)) return;
    if (generation==lastGeneration && previous[0] && t[0]>previous[0] &&
        t[1]>=previous[1] && t[2]>=previous[2] && delay>=50) {
        struct pkxBeatCost *s=&entries[count++];
        *s=(struct pkxBeatCost){app,start,delay,t[0]-previous[0],t[1]-previous[1],t[2]-previous[2]};
        dispatch_async_f(dispatch_get_global_queue(DISPATCH_QUEUE_PRIORITY_DEFAULT,0),s,pkxCostLog);
    }
    memcpy(previous,t,sizeof(t));
    lastGeneration=generation;
}
#endif
#ifdef PKX_QUEUE
/* One pending main-queue pulse, only while Settings is active. The
 * generation changes on each transition so a suspension is not a stall.
 * Only the first pulse and long waits are reported, from a worker. */
static unsigned pkxSettingsGeneration, pkxSettingsReports;
static void pkxSettingsPost(void *value);
static void pkxSettingsLog(void *value)
{
    uintptr_t pair=(uintptr_t)value;
    pkxStockLog("pulse %u %u",(unsigned)(pair>>32),(unsigned)pair);
}
static void pkxSettingsBeat(void *value)
{
    uintptr_t pair=(uintptr_t)value;
    unsigned generation=(unsigned)(pair>>32);
    if (generation!=__atomic_load_n(&pkxSettingsGeneration,__ATOMIC_ACQUIRE)) return;
    unsigned start=(unsigned)pair, now=pkxArtMS(), delay=now-start;
#ifdef PKX_DEADLINE
    pkxCost(1,generation,start,delay);
#endif
    dispatch_queue_t q=dispatch_get_global_queue(DISPATCH_QUEUE_PRIORITY_DEFAULT,0);
    if ((!pkxSettingsReports || delay>=25) && pkxSettingsReports<12) {
        ++pkxSettingsReports;
        dispatch_async_f(q,(void *)(((uintptr_t)start<<32)|delay),pkxSettingsLog);
    }
    if (now<285000)
        dispatch_after_f(dispatch_time(DISPATCH_TIME_NOW,100*NSEC_PER_MSEC),q,
                         (void *)(uintptr_t)generation,pkxSettingsPost);
}
static void pkxSettingsPost(void *value)
{
    uintptr_t generation=(uintptr_t)value;
    if (generation!=__atomic_load_n(&pkxSettingsGeneration,__ATOMIC_ACQUIRE)) return;
    dispatch_async_f(dispatch_get_main_queue(),(void *)((generation<<32)|pkxArtMS()),pkxSettingsBeat);
}
#endif
@interface PKXActiveObserver : NSObject
+ (void)active:(NSNotification *)notification;
#ifdef PKX_QUEUE
+ (void)inactive:(NSNotification *)notification;
#endif
#ifdef PKX_WATCH_APP
+ (void)event:(NSNotification *)notification;
#endif
@end
@implementation PKXActiveObserver
#ifdef PKX_QUEUE
+ (void)inactive:(NSNotification *)notification
{
    (void)notification;
    __atomic_add_fetch(&pkxSettingsGeneration,1,__ATOMIC_RELEASE);
}
#endif
#ifdef PKX_WATCH_APP
+ (void)event:(NSNotification *)notification
{
    if ([notification.name isEqualToString:UIApplicationWillResignActiveNotification]) pkxUIEvent(2);
    if ([notification.name isEqualToString:UIApplicationDidEnterBackgroundNotification]) pkxUIEvent(4);
    if ([notification.name isEqualToString:UIApplicationWillEnterForegroundNotification]) pkxUIEvent(8);
}
#endif
+ (void)active:(NSNotification *)notification
{
    (void)notification;
#ifdef PKX_QUEUE
    unsigned generation=__atomic_add_fetch(&pkxSettingsGeneration,1,__ATOMIC_RELEASE);
    pkxSettingsPost((void *)(uintptr_t)generation);
#endif
#ifdef PKX_WATCH_APP
    pkxUIEvent(1);
#endif
    static unsigned n;
    ++n;
#ifdef PKX_RELAY
    if (n==1) pkxLaunchFinish();
#endif
    if (n==1 || n==8 || n==16 || n==32)
        pkxStockLog("active %d %u %u",getpid(),n,pkxArtMS());
}
@end
static void pkxPreferencesObserve(void)
{
    @autoreleasepool {
#ifdef PKX_RELAY
        if (pkxLaunchRead(pkxLaunchClocks)) pkxLaunchStart=(unsigned)(pkxLaunchClocks[0]/1000);
#endif
        pkxStockLog("load %d %u",getpid(),pkxArtMS());
#ifdef PKX_GALLERY
        pkxGalleryStart(1);
#endif
#ifdef PKX_QUEUE
        [[NSNotificationCenter defaultCenter] addObserver:[PKXActiveObserver class]
            selector:@selector(inactive:) name:UIApplicationWillResignActiveNotification object:nil];
#endif
#ifdef PKX_WATCH_APP
        pkxObserveUI();
        for (NSString *name in @[UIApplicationWillResignActiveNotification,
               UIApplicationDidEnterBackgroundNotification,UIApplicationWillEnterForegroundNotification])
            [[NSNotificationCenter defaultCenter] addObserver:[PKXActiveObserver class]
                selector:@selector(event:) name:name object:nil];
#endif
        [[NSNotificationCenter defaultCenter] addObserver:[PKXActiveObserver class]
            selector:@selector(active:) name:UIApplicationDidBecomeActiveNotification object:nil];
    }
}
#endif

typedef struct { CGSize size; CGFloat scale,inset; } PKXImageInfo;
typedef id (*PKXArtIMP)(id,SEL,PKXImageInfo,id,id,NSUInteger);
static IMP pkxArtOriginal[2];
#ifdef PKX_STUDIO
static unsigned pkxArtSeen[2],pkxArtAsked[2];
#endif
static id pkxLeafValue(id obj)
{
    SEL s=sel_registerName("leafIdentifier");
    if (!obj || ![obj respondsToSelector:s]) return nil;
    Method method=class_getInstanceMethod(object_getClass(obj),s);
    char type[8]={0};
    if (!method || method_getNumberOfArguments(method)!=2) return nil;
    method_getReturnType(method,type,sizeof type);
    if (type[0]!='@') return nil;
    id leaf=((id(*)(id,SEL))objc_msgSend)(obj,s);
    return [leaf isKindOfClass:[NSString class]] ? leaf : nil;
}
#ifdef PKX_STATIC_ICON
#include "pagani_static_icon.m"
#endif
static id pkxArtRequest(unsigned slot,id obj,SEL sel,PKXImageInfo info,id traits,id context,NSUInteger options)
{
    id reply=((PKXArtIMP)pkxArtOriginal[slot])(obj,sel,info,traits,context,options);
#ifdef PKX_STUDIO
    __atomic_fetch_add(&pkxArtAsked[slot],1,__ATOMIC_RELAXED);
#endif
#ifdef PKX_STATIC_ICON
    if (slot==1 && reply) {
        @try { return pkxRecoverArt(obj,reply,info,traits,options); }
        @catch (NSException *e) { (void)e; return reply; }
    }
#endif
#ifdef PKX_STUDIO
    if (reply && !__atomic_load_n(&pkxArtSeen[slot],__ATOMIC_RELAXED) &&
        [pkxLeafValue(obj) isEqualToString:@"com.apple.Preferences"] &&
        !__atomic_exchange_n(&pkxArtSeen[slot],1,__ATOMIC_RELAXED))
        pkxStockLog("request %u %.25s %.25s %u,%u,%u,%lu",slot,
            object_getClassName(obj),object_getClassName(reply),
            (unsigned)info.size.width,(unsigned)info.size.height,(unsigned)info.scale,
            (unsigned long)options);
#endif
    return reply;
}
static id pkxLayerRequest(id obj,SEL cmd,PKXImageInfo i,id t,id c,NSUInteger o)
{ return pkxArtRequest(0,obj,cmd,i,t,c,o); }
static id pkxImageRequest(id obj,SEL cmd,PKXImageInfo i,id t,id c,NSUInteger o)
{ return pkxArtRequest(1,obj,cmd,i,t,c,o); }

static void pkxObserveArtwork(void *unused)
{
    (void)unused;
    Class leaf=objc_lookUpClass("SBLeafIcon");
    if (!leaf) return;
    const char *methodName[]={"makeIconLayerWithInfo:traitCollection:context:options:",
                              "makeIconImageWithInfo:traitCollection:context:options:"};
    IMP fn[]={(IMP)pkxLayerRequest,(IMP)pkxImageRequest};
    for (unsigned i=0;i<2;++i) {
#ifndef PKX_STUDIO
        if (!i) continue;
#endif
        if (pkxArtOriginal[i]) continue;
        SEL sel=sel_registerName(methodName[i]);
        Method method=class_getInstanceMethod(leaf,sel);
        if (!method || class_getInstanceMethod(class_getSuperclass(leaf),sel)==method) continue;
        const char *encoding=method_getTypeEncoding(method);
        if (!encoding || strcmp(encoding,"@72@0:8{SBIconImageInfo={CGSize=dd}dd}16@48@56Q64")) continue;
        pkxArtOriginal[i]=method_getImplementation(method);
        method_setImplementation(method,fn[i]);
    }
}
