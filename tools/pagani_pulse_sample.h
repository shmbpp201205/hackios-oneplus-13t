/* Best-effort, in-process module sampling only while a UI callback is late.
 * Never suspend a thread. No addresses, frame data or symbols are recorded. */
#include <pthread.h>
#include <mach/mach.h>
#include <mach/arm/thread_status.h>
#include <dlfcn.h>
#include <string.h>
#if __has_feature(ptrauth_calls)
#include <ptrauth.h>
#endif
static thread_t pkxPulseMain;
static uintptr_t pkxPulseLow,pkxPulseHigh;
static unsigned pkxPulseBusy,pkxPulseCount;

static void pkxPulseInit(void)
{
    if (!pthread_main_np()) return;
    pthread_t t=pthread_self();
    uintptr_t high=(uintptr_t)pthread_get_stackaddr_np(t);
    size_t size=pthread_get_stacksize_np(t);
    if (size<16 || high<size) return;
    pkxPulseLow=high-size;
    pkxPulseHigh=high;
    pkxPulseMain=pthread_mach_thread_np(t);
}

static unsigned pkxPulseModule(uintptr_t address)
{
    static const char *const modules[]={
#include "pagani_pulse_modules.inc"
#ifdef PKX_TEMPO
#include "pagani_tempo_modules.inc"
#endif
    };
    enum { moduleCount=sizeof(modules)/sizeof(*modules) };
#ifdef PKX_TEMPO
    _Static_assert(moduleCount==64,"event module limit");
#else
    _Static_assert(moduleCount==32,"event module limit");
#endif
    Dl_info info={0};
    if (!address || (address&3) || !dladdr((const void *)address,&info) || !info.dli_fname) return 0;
    const char *s=strrchr(info.dli_fname,'/');
    const char *name=s ? s+1 : info.dli_fname;
    for (unsigned i=0;i<moduleCount;i++)
        if (!strcmp(name,modules[i])) return i+1;
    return 0;
}
static void pkxPulseSample(unsigned start)
{
    if (!pkxPulseMain || __atomic_exchange_n(&pkxPulseBusy,1,__ATOMIC_ACQUIRE)) return;
    if (pkxPulseCount>=(pkxGalleryApp==1 ? 8u : 4u) ||
        __atomic_load_n(&pkxGalleryPending,__ATOMIC_ACQUIRE)!=start) goto out;
    pkxPulseCount++;
    arm_thread_state64_t state={0};
    mach_msg_type_number_t n=ARM_THREAD_STATE64_COUNT;
    if (thread_get_state(pkxPulseMain,ARM_THREAD_STATE64,(thread_state_t)&state,&n) ||
        n!=ARM_THREAD_STATE64_COUNT) goto out;
    uintptr_t fp=arm_thread_state64_get_fp(state);
#ifdef PKX_TEMPO
    enum { depth=48 };
#else
    enum { depth=24 };
#endif
    uintptr_t pc[depth]={arm_thread_state64_get_pc(state),arm_thread_state64_get_lr(state)};
    unsigned count=2;
    while (count<depth && fp>=pkxPulseLow && fp<=pkxPulseHigh-16 && !(fp&15)) {
        uintptr_t pair[2];
        vm_size_t got=0;
        if (vm_read_overwrite(mach_task_self(),fp,sizeof(pair),(vm_address_t)pair,&got) ||
            got!=sizeof(pair) || pair[0]<=fp) break;
        fp=pair[0];
#if __has_feature(ptrauth_calls)
        pair[1]=(uintptr_t)ptrauth_strip((void *)pair[1],ptrauth_key_return_address);
#endif
        pc[count++]=pair[1];
    }
    if (__atomic_load_n(&pkxGalleryPending,__ATOMIC_ACQUIRE)!=start) goto out;
    unsigned fields[3]={0},used=0,last=0;
    for (unsigned i=0;i<count && used<12;i++) {
        unsigned code=pkxPulseModule(pc[i]);
        if (!code || code==last) continue;
        fields[used/4]|=code<<(8*(used%4));
        used++;
        last=code;
    }
    if (used) {
        char line[96];
        int len=snprintf(line,sizeof line,"PKX-GAL site %u %d %u %u %u %u\n",
            pkxGalleryApp,getpid(),start,fields[0],fields[1],fields[2]);
        if (len>0 && len<(int)sizeof line) {
            int fd=open("/dev/console",O_WRONLY|O_NOCTTY);
            if (fd>=0) { (void)write(fd,line,(size_t)len); close(fd); }
        }
    }
out:
    __atomic_store_n(&pkxPulseBusy,0,__ATOMIC_RELEASE);
}
