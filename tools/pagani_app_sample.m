/* Disposable, in-process 24B119 Preferences latency probe. Never suspend a
 * thread. Keep only shared cache code indices, the UI pulse count and flags.
 * No registers, arbitrary stack contents, app data or screen pixels leave it. */
#if !defined(PKX_STUDIO) || !defined(PKX_WATCH_APP)
#error Only for the launch test
#endif
#include <pthread.h>
#include <mach/mach.h>
#include <mach/arm/thread_status.h>
#include <dlfcn.h>
#if __has_feature(ptrauth_calls)
#include <ptrauth.h>
#endif
static thread_t pkxUIThread;
static uintptr_t pkxStackLo,pkxStackHi,pkxCacheSlide;
static unsigned pkxPulses,pkxEvents;
static void pkxUIBeat(void *value)
{
    __atomic_store_n(&pkxPulses,(unsigned)(uintptr_t)value,__ATOMIC_RELAXED);
}
static void pkxUIEvent(unsigned bit)
{
    __atomic_fetch_or(&pkxEvents,bit,__ATOMIC_RELAXED);
}
static void pkxUITrace(void *value)
{
    arm_thread_state64_t state={0};
    mach_msg_type_number_t n=ARM_THREAD_STATE64_COUNT;
    int err=thread_get_state(pkxUIThread,ARM_THREAD_STATE64,(thread_state_t)&state,&n);
    static const char codes[]="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_";
    char buf[14*6+1]={0};
    unsigned j=0;
    if (!err && n==ARM_THREAD_STATE64_COUNT) {
        uintptr_t fp=arm_thread_state64_get_fp(state);
        uintptr_t addr=arm_thread_state64_get_pc(state);
        for (unsigned i=0;i<19 && j<sizeof(buf)-1;++i) {
            uintptr_t base=0x180000000ull+pkxCacheSlide;
            if (addr>=base && addr<base+0x180000000ull && !(addr&3)) {
                uintptr_t offset=(addr-base)/4;
                for (int b=30;b>=0;b-=6) buf[j++]=codes[(offset>>b)&63];
            }
            if (i==0) { addr=arm_thread_state64_get_lr(state); continue; }
            uintptr_t pair[2]={0};
            if (fp<pkxStackLo || fp>pkxStackHi-sizeof(pair) || (fp&15)) break;
            vm_size_t got=0;
            if (vm_read_overwrite(mach_task_self(),fp,sizeof(pair),(vm_address_t)pair,&got)
                || got!=sizeof(pair) || pair[0]<=fp) break;
            fp=pair[0];
            addr=pair[1];
#if __has_feature(ptrauth_calls)
            addr=(uintptr_t)ptrauth_strip((void *)addr,ptrauth_key_return_address);
#endif
        }
    }
    pkxStockLog("stack m%d,%u,%u,%u,%d,%s",getpid(),(unsigned)(uintptr_t)value,
          __atomic_load_n(&pkxPulses,__ATOMIC_RELAXED),
          __atomic_load_n(&pkxEvents,__ATOMIC_RELAXED),err,buf);
}
static void pkxObserveUI(void)
{
    unsigned start=pkxArtMS();
    if (!pthread_main_np() || start<190000 || start>244000) return;
    Dl_info lib={0};
    if (!dladdr((const void *)&malloc,&lib) || !lib.dli_fname ||
        strcmp(lib.dli_fname,"/usr/lib/system/libsystem_malloc.dylib")) return;
    pkxCacheSlide=(uintptr_t)lib.dli_fbase-0x180548000ull;
    if ((pkxCacheSlide&0x3fff) || pkxCacheSlide>=0x100000000ull) return;
    pthread_t me=pthread_self();
    pkxUIThread=pthread_mach_thread_np(me);
    pkxStackHi=(uintptr_t)pthread_get_stackaddr_np(me);
    pkxStackLo=pkxStackHi-pthread_get_stacksize_np(me);
    if (!pkxUIThread || !pkxStackHi || pkxStackLo>=pkxStackHi) return;
    for (uintptr_t i=1;i<=8;++i)
        dispatch_after_f(dispatch_time(DISPATCH_TIME_NOW,i*NSEC_PER_SEC),
                         dispatch_get_main_queue(),(void *)i,pkxUIBeat);
    dispatch_queue_t q=dispatch_get_global_queue(DISPATCH_QUEUE_PRIORITY_DEFAULT,0);
    if (start<233000)
        dispatch_after_f(dispatch_time(DISPATCH_TIME_NOW,5*NSEC_PER_SEC),q,(void *)5,pkxUITrace);
    dispatch_after_f(dispatch_time(DISPATCH_TIME_NOW,9*NSEC_PER_SEC),q,(void *)9,pkxUITrace);
}
