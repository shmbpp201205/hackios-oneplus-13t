/* Process-local startup diagnostics. No access to user content. */
#include <CoreFoundation/CoreFoundation.h>
#include <dispatch/dispatch.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

static void status(const char *event, unsigned count)
{
    int fd=open("/dev/console",O_WRONLY|O_NOCTTY);
    char line[128];
    int n=snprintf(line,sizeof(line),"PAGANI-APP %s pid=%d %s %u\n",getprogname(),getpid(),event,count);
    if(n>0 && (unsigned)n<sizeof(line))
        write(fd>=0 ? fd : STDERR_FILENO,line,(size_t)n);
    if (fd>=0) close(fd);
}
static void loop(CFRunLoopObserverRef observer,CFRunLoopActivity activity,void *context)
{
    (void)observer; (void)activity; (void)context;
    static unsigned n;
    ++n;
    if (n==1 || n==100 || n==1000 || n==10000) status("runloop-idle",n);
}
static void tick(void *seconds)
{
    status("main-queue",(unsigned)(uintptr_t)seconds);
}
__attribute__((constructor)) static void pagani_ui_start(void)
{
    status("loaded",0);
    CFRunLoopObserverRef observer=CFRunLoopObserverCreate(NULL,kCFRunLoopBeforeWaiting,
        true,0,loop,NULL);
    if (observer) {
        CFRunLoopAddObserver(CFRunLoopGetMain(),observer,kCFRunLoopCommonModes);
        CFRelease(observer);
    }
    unsigned delays[]={10,45,90,135,180,225,270};
    for (unsigned i=0;i<sizeof(delays)/sizeof(delays[0]);i++)
        dispatch_after_f(dispatch_time(DISPATCH_TIME_NOW,(int64_t)delays[i]*NSEC_PER_SEC),
            dispatch_get_main_queue(),(void *)(uintptr_t)delays[i],tick);
}
