/* Inspect view types. Only the dedicated RAM test additionally measures
 * known stock icon artwork and locates Settings. An attached list underneath
 * a cover is not proof of visibility. Compare against the actual panel. */
#import <UIKit/UIKit.h>
#include <fcntl.h>
#include <unistd.h>
#include <mach/mach_time.h>
#ifdef PKX_PACE
#import <objc/message.h>
#endif
#ifdef PKX_FRESH_INSTALL
#import <objc/runtime.h>
#include <string.h>
#include <stdlib.h>
#ifdef PKX_OFFLINE_SHELL
#include <sys/mount.h>
#include <sys/sysctl.h>

/* This presentation mode belongs to the read-only PKX110 guest. It has no
 * Apple hardware or provisioning service. Require the physical board build,
 * temporary data volume, disconnected radios and active return timer. */
static BOOL offlineShell;
static unsigned guestChecks(void)
{
    struct statfs data,system;
    char args[2048]={0};
    size_t len=sizeof(args)-1;
    if (sysctlbyname("kern.bootargs",args,&len,NULL,0)!=0 || len>=sizeof(args)) return 1;
    /* HakiOS kern_sysctl.c hides rd=md0 from launchd and all other clients.
     * Inspect the actual filesystems after the stage0 root switch. */
    const char *required[]={" pkx_guest=1 "," ufs=2 "," wifi=0 "," bt=0 "," pagani_s3910=1 ",
                            " pagani_keys=1 "," adreno8=23 "," metal=1 "," loader_return_after=300"};
    for (unsigned i=0;i<sizeof(required)/sizeof(required[0]);i++)
        if (!strstr(args,required[i])) return 2+i;
#ifdef PKX_DUAL128
    if (!strstr(args," var_apfs=1 ") || !strstr(args," ufs_write=1 ") || strstr(args,"var_store=")) return 11;
    const char *fs="apfs";
#else
    if (strstr(args,"var_apfs=")) return 11;
    const char *fs="ramfs";
#endif
    if (access("/hakios/etc/pkx-offline-24B119",R_OK) ||
        access("/hakios/etc/pkx-desktop-24B119",R_OK)) return 11;
    if (statfs("/private/var",&data) || statfs("/",&system)) return 12;
    if (strcmp(data.f_fstypename,fs) || strcmp(data.f_mntonname,"/private/var")) return 13;
#ifdef PKX_DUAL128
    if ((data.f_flags&MNT_RDONLY) || !memcmp(&data.f_fsid,&system.f_fsid,sizeof(data.f_fsid))) return 13;
#endif
    if (strcmp(system.f_fstypename,"apfs") || !(system.f_flags&MNT_RDONLY)) return 14;
    return 0;
}
#endif
/* Route the unprovisioned HakiOS guest to its local shell. No changes to
 * device state, account services, passcode, migration or system files. */
static void (*setupReason)(id,SEL,NSInteger);
static void (*setupReason32)(id,SEL,int);
static BOOL (*setupReason27)(id,SEL,NSUInteger);
static NSInteger introduction(NSInteger reason)
{
    NSInteger selected=reason;
#ifdef PKX_GUEST_DESKTOP
    if (reason==1 && access("/hakios/etc/pkx-desktop-24B119",R_OK)==0)
        selected=0;
#endif
#ifdef PKX_OFFLINE_SHELL
    if (offlineShell && reason==2) selected=0;
#endif
    static NSInteger last=-1;
    if (last!=reason) {
        last=reason;
        int fd=open("/dev/console",O_WRONLY|O_NOCTTY);
        if (fd>=0) {
            char line[96];
            int n=snprintf(line,sizeof(line),"PAGANI-UI request pid=%d flow=%ld selected=%ld\n",
                           getpid(),(long)reason,(long)selected);
            if (n>0 && (unsigned)n<sizeof(line)) write(fd,line,(size_t)n);
            close(fd);
        }
    }
    return selected;
}
static void reportReason(id obj, SEL sel, NSInteger reason)
{
    setupReason(obj,sel,introduction(reason));
}
static void reportReason32(id obj, SEL sel, int reason)
{
    setupReason32(obj,sel,(int)introduction(reason));
}
static BOOL reportReason27(id obj, SEL sel, NSUInteger reason)
{
    return setupReason27(obj,sel,(NSUInteger)introduction((NSInteger)reason));
}
static void observeReason(void *attempt)
{
    if (setupReason || setupReason32 || setupReason27) return;
    Class cls=objc_getClass("SBSetupManager");
    Method method=cls ? class_getInstanceMethod(cls,sel_registerName("_setSetupRequiredReason:")) : NULL;
    unsigned argc=method ? method_getNumberOfArguments(method) : 0;
    char ret[8]={0},arg[8]={0};
    if (argc==3) {
        method_getReturnType(method,ret,sizeof(ret));
        method_getArgumentType(method,2,arg,sizeof(arg));
        if (ret[0]=='B' && arg[0]=='Q') {
            setupReason27=(BOOL (*)(id,SEL,NSUInteger))method_getImplementation(method);
            if (setupReason27) method_setImplementation(method,(IMP)reportReason27);
        } else if (ret[0]=='v' && (arg[0]=='q' || arg[0]=='Q')) {
            setupReason=(void (*)(id,SEL,NSInteger))method_getImplementation(method);
            if (setupReason) method_setImplementation(method,(IMP)reportReason);
        } else if (ret[0]=='v' && (arg[0]=='i' || arg[0]=='I')) {
            setupReason32=(void (*)(id,SEL,int))method_getImplementation(method);
            if (setupReason32) method_setImplementation(method,(IMP)reportReason32);
        }
    }
    int fd=open("/dev/console",O_WRONLY|O_NOCTTY);
    if (fd>=0) {
        char line[116];
        int n=snprintf(line,sizeof(line),"PAGANI-UI mode try=%u class=%d args=%u types=%c%c ready=%d\n",
                       (unsigned)(uintptr_t)attempt,cls!=Nil,argc,ret[0]?:'-',arg[0]?:'-',
                       setupReason!=NULL || setupReason32!=NULL || setupReason27!=NULL);
        if (n>0 && (unsigned)n<sizeof(line)) write(fd,line,(size_t)n);
        close(fd);
    }
    if (!setupReason && !setupReason32 && !setupReason27 && (uintptr_t)attempt<2)
        dispatch_after_f(dispatch_time(DISPATCH_TIME_NOW,attempt ? NSEC_PER_SEC : 0),
                         dispatch_get_main_queue(),(void *)((uintptr_t)attempt+1),observeReason);
}
#endif

struct Seen {
    unsigned budget, roots, icons, docks, covers, glass, fx, limited, dockicons;
#ifdef PKX_PACE
    unsigned pages, homeWindows, hosts, sprites, skipped;
#endif
};

#ifdef PKX_PACE
static BOOL instance(UIView *v,const char *name)
{
    Class c=objc_lookUpClass(name);
    return c && [v isKindOfClass:c];
}
/* SpringBoard has shell-owned windows outside UIApplication.windows.
 * Ask for visible windows only, and only when both BOOL arguments match.
 * Collect counts, never labels, scene IDs or screen contents. */
static void visibleWindows(NSMutableOrderedSet *windows)
{
    const char *names[]={"allWindowsIncludingInternalWindows:onlyVisibleWindows:",
                         "_allWindowsIncludingInternalWindows:onlyVisibleWindows:"};
    for (unsigned j=0;j<2;j++) {
        SEL sel=sel_registerName(names[j]);
        Method m=class_getClassMethod([UIWindow class],sel);
        if (!m || method_getNumberOfArguments(m)!=4) continue;
        char ret[16]={0},a[8]={0},b[8]={0};
        method_getReturnType(m,ret,sizeof(ret));
        method_getArgumentType(m,2,a,sizeof(a));
        method_getArgumentType(m,3,b,sizeof(b));
        if (ret[0]!='@' || a[0]!='B' || b[0]!='B') continue;
        id list=((id(*)(id,SEL,BOOL,BOOL))objc_msgSend)([UIWindow class],sel,YES,YES);
        if (![list isKindOfClass:[NSArray class]]) continue;
        for (id w in list) if ([w isKindOfClass:[UIWindow class]]) [windows addObject:w];
        return;
    }
}
#endif

static void visit(UIView *v, UIWindow *w, unsigned depth, BOOL dock, struct Seen *seen)
{
    if (!seen->budget || depth>60) { seen->limited=1; return; }
    --seen->budget;
    if (v.hidden || v.alpha<=0.05 || (v!=w && v.window!=w)) return;
    CGRect r=[v convertRect:v.bounds toView:w];
    BOOL visible=CGRectIntersectsRect(r,w.bounds);
    if (!visible && v.clipsToBounds) return;
    if (visible) {
        NSString *cls=NSStringFromClass(v.class);
#ifdef PKX_PACE
        if (instance(v,"SBHomeScreenWindow")) seen->homeWindows++;
        if (instance(v,"SBIconListView")) seen->pages++;
        if (instance(v,"SBIconImageView")) seen->sprites++;
        if ([cls containsString:@"HostView"]) seen->hosts++;
        if (instance(v,"SBRootFolderView") || instance(v,"SBHomeScreenView") ||
            instance(v,"SBRootIconListView")) seen->roots++;
        if (instance(v,"SBDockView") || instance(v,"SBFloatingDockView") ||
            instance(v,"SBDockIconListView") || instance(v,"SBFloatingDockIconListView")) {
            dock=YES;
            seen->docks++;
        }
        if (instance(v,"SBIconView") || instance(v,"SBHIconView")) {
            seen->icons++;
            if (dock) seen->dockicons++;
        }
        if (instance(v,"CSCoverSheetView") || instance(v,"SBCoverSheetWindow") ||
            instance(v,"SBLockScreenView") || instance(v,"SBLockScreenWindow")) seen->covers++;
#else
        if ([cls isEqualToString:@"SBRootFolderView"] || [cls isEqualToString:@"SBHomeScreenView"] ||
            [cls isEqualToString:@"SBRootIconListView"]) seen->roots++;
        if ([cls isEqualToString:@"SBDockView"] || [cls isEqualToString:@"SBFloatingDockView"] ||
            [cls isEqualToString:@"SBDockIconListView"] || [cls isEqualToString:@"SBIconListDockView"]) {
            dock=YES;
            seen->docks++;
        }
        if ([cls isEqualToString:@"SBIconView"] || [cls isEqualToString:@"SBHIconView"]) {
            seen->icons++;
            if (dock) seen->dockicons++;
        }
        if ([cls isEqualToString:@"CSCoverSheetView"] || [cls isEqualToString:@"SBCoverSheetWindow"] ||
            [cls isEqualToString:@"SBLockScreenView"] || [cls isEqualToString:@"SBLockScreenWindow"])
            seen->covers++;
#endif
        if (dock && [cls rangeOfString:@"Glass" options:NSCaseInsensitiveSearch].location!=NSNotFound)
            seen->glass++;
        if (dock && ([v isKindOfClass:[UIVisualEffectView class]] ||
                     [cls rangeOfString:@"Material"].location!=NSNotFound ||
                     [cls rangeOfString:@"Backdrop"].location!=NSNotFound)) seen->fx++;
    }
    for (UIView *child in v.subviews) {
        if (!seen->budget) { seen->limited=1; break; }
        visit(child,w,depth+1,dock,seen);
    }
}

#ifdef PKX_BLUR
#include "pagani_chart.m"
#endif
#if defined(PKX_STUDIO) || defined(PKX_STATIC_ICON)
#include "pagani_artwork.m"
#ifdef PKX_ADAPTIVE
#include "pagani_exception.m"
#endif
#ifdef PKX_PREFETCH
#include "pagani_prefetch.h"
#endif
#endif
#ifdef PKX_TURNAROUND
#include "pagani_target.m"
#endif

static void sample(void *arg)
{
    @autoreleasepool {
#ifdef PKX_FRESH_INSTALL
        static BOOL readBack;
        if (!readBack) {
            readBack=YES;
            NSUserDefaults *d=[NSUserDefaults standardUserDefaults];
            NSDictionary *p=[d persistentDomainForName:@"com.apple.purplebuddy"];
            NSDictionary *mini=[d persistentDomainForName:@"com.apple.purplebuddy.notbackedup"];
            NSDictionary *m=[d persistentDomainForName:@"com.apple.migration"];
            int fd=open("/dev/console",O_WRONLY|O_NOCTTY);
            if (fd>=0) {
                char line[138];
                int n=snprintf(line,sizeof(line),
                    "PAGANI-UI seed v=%d done=%d all=%d standardOff=%d sameBuild=%d\n",
                    [p[@"SetupVersion"] intValue],[p[@"SetupDone"] boolValue],
                    [p[@"SetupFinishedAllSteps"] boolValue],
                    [mini[@"ShouldRunStandardMiniBuddy"] isEqual:@(NO)],
                    [m[@"DMUserDataDisposition"][@"buildVersion"] isEqual:@"24B119"]);
                if (n>0 && (unsigned)n<sizeof(line)) write(fd,line,(size_t)n);
                close(fd);
            }
        }
#endif
        struct Seen s={.budget=6500};
        unsigned windows=0;
        UIApplication *app=[UIApplication sharedApplication];
        NSMutableOrderedSet *all=[NSMutableOrderedSet orderedSet];
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wdeprecated-declarations"
        [all addObjectsFromArray:app.windows ?: @[]];
#pragma clang diagnostic pop
        for (UIScene *scene in app.connectedScenes)
            if ([scene isKindOfClass:[UIWindowScene class]])
                [all addObjectsFromArray:((UIWindowScene *)scene).windows];
#ifdef PKX_PACE
        unsigned original=(unsigned)all.count;
        visibleWindows(all);
#endif
        for (UIWindow *w in all) {
            if (w.hidden || w.alpha<=0.05 || CGRectIsEmpty(w.bounds)) continue;
            ++windows;
            visit(w,w,0,NO,&s);
        }
        mach_timebase_info_data_t tb;
        if (mach_timebase_info(&tb)!=KERN_SUCCESS || !tb.denom) return;
        unsigned long long ms=mach_absolute_time()*tb.numer/tb.denom/1000000ull;
#ifdef PKX_BLUR
#ifdef PKX_STATIC_HOME
        if (s.roots && s.icons>=8 && s.dockicons && !s.covers && !s.limited) {
            pkxSceneReport(all,ms);
            pkxRestorePoster(all);
        }
#endif
        if (s.roots && s.icons>=8 && s.dockicons>=1 && !s.covers && !s.limited)
            pkxShowChart(all,ms);
#ifdef PKX_TURNAROUND
        if (offlineShell && s.roots && s.icons>=8 && s.dockicons==4 && !s.covers && !s.limited)
#ifdef PKX_ADAPTIVE
            (void)0;
#else
            pkxMeasureGrid(all,ms);
#endif
#endif
#endif
        char line[176];
        int n=snprintf(line,sizeof(line),
            "PAGANI-HOME pid=%d t=%llu w=%u root=%u icons=%u dock=%u in=%u cover=%u glass=%u fx=%u limit=%u\n",
            getpid(),ms,windows,s.roots,s.icons,s.docks,s.dockicons,s.covers,s.glass,s.fx,s.limited);
        int fd=open("/dev/console",O_WRONLY|O_NOCTTY);
        if (fd>=0) {
            if (n>0 && (unsigned)n<sizeof(line)) write(fd,line,(size_t)n);
#ifdef PKX_PACE
            n=snprintf(line,sizeof(line),"PKX-VIEWS t=%llu before=%u all=%u h=%u list=%u images=%u hosts=%u\n",
                ms,original,(unsigned)all.count,s.homeWindows,s.pages,s.sprites,s.hosts);
            if (n>0 && (unsigned)n<sizeof(line)) write(fd,line,(size_t)n);
#endif
            close(fd);
        }
    }
}

#ifdef PKX_OFFLINE_QUEUE
#include "pagani_offline_queue.m"
#endif
#if defined(PKX_DUAL128) && defined(PKX_PREFETCH)
#include "pagani_locale.m"
#ifdef PKX_LATENCY
#include "pagani_latency.m"
#endif
#endif
__attribute__((constructor)) static void observe(void)
{
#ifdef PKX_OFFLINE_QUEUE
    if (getprogname() && !strcmp(getprogname(),"Preferences"))
        pkxOfflineQueue();
#endif
#ifdef PKX_STUDIO
    if (getprogname() && !strcmp(getprogname(),"Preferences")) {
        if (guestChecks()==0) {
#if defined(PKX_DUAL128) && defined(PKX_PREFETCH)
            pkxWatchLanguage();
#endif
            pkxPreferencesObserve();
        }
        return;
    }
#endif
#ifdef PKX_FRESH_INSTALL
    if (!getprogname() || strcmp(getprogname(),"SpringBoard")) return;
#ifdef PKX_OFFLINE_SHELL
    unsigned check=guestChecks();
    offlineShell=check==0;
#ifdef PKX_PREFETCH
#ifdef PKX_LATENCY
    if (offlineShell) pkxStartSampling();
#endif
    if (offlineShell) dispatch_async_f(dispatch_get_global_queue(DISPATCH_QUEUE_PRIORITY_LOW,0),NULL,pkxPrefetch);
#endif
#if defined(PKX_STUDIO) || defined(PKX_STATIC_ICON)
    if (offlineShell) {
#ifdef PKX_ADAPTIVE
        pkxInstallExceptionReport();
#else
        pkxObserveArtwork(NULL);
        dispatch_after_f(dispatch_time(DISPATCH_TIME_NOW,5*NSEC_PER_SEC),
                         dispatch_get_main_queue(),NULL,pkxObserveArtwork);
#endif
    }
#endif
    int fd=open("/dev/console",O_WRONLY|O_NOCTTY);
    if (fd>=0) {
        char line[80];
        int n=snprintf(line,sizeof(line),"PAGANI-UI PKX110 ram guest=%d check=%u\n",offlineShell,check);
        if (n>0 && (unsigned)n<sizeof(line)) write(fd,line,(size_t)n);
        close(fd);
    }
#endif
    observeReason(NULL);
#endif
    const unsigned seconds[]={40,75,110,150,195,235,270};
    for (unsigned i=0;i<sizeof(seconds)/sizeof(seconds[0]);++i)
        dispatch_after_f(dispatch_time(DISPATCH_TIME_NOW,(int64_t)seconds[i]*NSEC_PER_SEC),
                         dispatch_get_main_queue(),NULL,sample);
}
