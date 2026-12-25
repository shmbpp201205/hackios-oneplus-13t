/* Only the RAM-only Preferences process on the 24B119 offline guest.
 * Its background notification otherwise waits synchronously for a
 * controller queue that never starts. Do not modify the connection's
 * operations, its replies, capabilities, authorization or power state. */
#if !defined(PKX_OFFLINE_SHELL) || !defined(PKX_OFFLINE_QUEUE)
#error This file requires the offline graphics guest
#endif
#include <errno.h>
#include <pthread.h>
#include <dlfcn.h>

static void (*pkxBarrierOriginal)(id,SEL);

static BOOL pkxRadioAbsent(void)
{
    int state=-1;
    size_t n=sizeof(state);
    if (!sysctlbyname("kern.hakios.bt_state",&state,&n,NULL,0))
        return n==sizeof(state) && (state==0 || state==-1 || state==3);
    return errno==ENOENT;
}

static void pkxBackgroundBarrier(id connection, SEL action)
{
    if (pthread_main_np() && [UIApplication sharedApplication].applicationState==UIApplicationStateBackground &&
        pkxRadioAbsent()) {
#ifdef PKX_STUDIO
        static unsigned drains;
        if (++drains==1 || drains==8 || drains==16 || drains==32)
            pkxStockLog("bg %d %u %u",getpid(),drains,pkxArtMS());
#endif
        return;
    }
    pkxBarrierOriginal(connection,action);
}

static void pkxCheckQueue(void *unused)
{
    (void)unused;
    if (!pthread_main_np() || pkxBarrierOriginal || !pkxRadioAbsent()) return;
    Class cls=objc_lookUpClass("CBXpcConnection");
    SEL action=sel_registerName("_sendBarrier");
    Method method=cls ? class_getInstanceMethod(cls,action) : NULL;
    if (!method || method_getNumberOfArguments(method)!=2 ||
        class_getInstanceMethod(class_getSuperclass(cls),action)==method) return;
    char type[16]={0};
    method_getReturnType(method,type,sizeof type);
    if (strcmp(type,"v")) return;
    IMP impl=method_getImplementation(method);
    Dl_info info={0};
    if (!impl || !dladdr((const void *)impl,&info) || !info.dli_fname ||
        strcmp(info.dli_fname,"/System/Library/Frameworks/CoreBluetooth.framework/CoreBluetooth")) return;
    pkxBarrierOriginal=(void (*)(id,SEL))impl;
    method_setImplementation(method,(IMP)pkxBackgroundBarrier);
#ifdef PKX_STUDIO
    pkxStockLog("queue %d",getpid());
#endif
}

static void pkxOfflineQueue(void)
{
    if (!pthread_main_np() || !getprogname() || strcmp(getprogname(),"Preferences") ||
        guestChecks() || !pkxRadioAbsent()) return;
    // The framework can arrive with a settings bundle after the app starts.
    pkxCheckQueue(NULL);
    for (unsigned k=1;k<=20 && !pkxBarrierOriginal;k++)
        dispatch_after_f(dispatch_time(DISPATCH_TIME_NOW,k*250ull*NSEC_PER_MSEC),
                         dispatch_get_main_queue(),NULL,pkxCheckQueue);
}
