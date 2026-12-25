/* Included after visit()/visibleWindows() in the disposable SpringBoard
 * observer only. No selectors are added or swizzled. Unknown window/view
 * classes simply cannot produce a trusted marker. Each confirmed state adds
 * static pixels once; they never animate or drive the measured FPS. */
#if !defined(PKX_PACE) || !defined(PKX_OFFLINE_SHELL)
#error The unlock observer requires the guarded offline Home observer.
#endif
static UIView *pkxUnlockTag;
static unsigned pkxUnlockMode;
static void pkxUnlockClear(void)
{
    [pkxUnlockTag removeFromSuperview];
    [pkxUnlockTag release];
    pkxUnlockTag=nil;
    pkxUnlockMode=0;
}
static void pkxUnlockMark(UIWindow *window,unsigned mode)
{
    if (!window || (mode!=1 && mode!=2)) return;
    if (pkxUnlockTag && pkxUnlockTag.superview==window && pkxUnlockMode==mode) return;
    pkxUnlockClear();
    pkxUnlockTag=[[UIView alloc] initWithFrame:CGRectMake(12,70,64,4)];
    pkxUnlockTag.userInteractionEnabled=NO;
    pkxUnlockTag.accessibilityElementsHidden=YES;
    pkxUnlockTag.opaque=YES;
    uint32_t code=mode==1 ? 0x6d93a57cu : 0xb4e71ac9u;
    for (unsigned i=0;i<32;i++) {
        UIView *bit=[[[UIView alloc] initWithFrame:CGRectMake(2*i,0,2,4)] autorelease];
        bit.backgroundColor=code&(1u<<i) ? UIColor.whiteColor : UIColor.blackColor;
        bit.userInteractionEnabled=NO;
        [pkxUnlockTag addSubview:bit];
    }
    [window addSubview:pkxUnlockTag];
    pkxUnlockMode=mode;
}
static BOOL pkxUnlockWindow(UIWindow *w)
{
    return w && !w.hidden && w.alpha>0.98 && w.screen==UIScreen.mainScreen &&
        w.screen.scale==3 && CGRectEqualToRect(w.bounds,w.screen.bounds) &&
        CGRectEqualToRect(w.frame,w.screen.bounds) &&
        CGPointEqualToPoint(w.bounds.origin,CGPointZero) &&
        CGAffineTransformIsIdentity(w.transform) &&
        w.screen.nativeBounds.size.width==1216 &&
        w.screen.nativeBounds.size.height==2640;
}
/* Enumeration must succeed, rather than silently accepting a partial list
 * when an OS update changes the private selector's signature. */
static BOOL pkxUnlockWindows(NSMutableOrderedSet *all)
{
    const char *names[]={"allWindowsIncludingInternalWindows:onlyVisibleWindows:",
                         "_allWindowsIncludingInternalWindows:onlyVisibleWindows:"};
    for (unsigned j=0;j<2;++j) {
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
        for (id w in list) if (![w isKindOfClass:[UIWindow class]]) return NO;
        [all addObjectsFromArray:list];
        return YES;
    }
    return NO;
}
static BOOL pkxUnlockCover(UIView *v,UIWindow *w,unsigned depth,unsigned *budget)
{
    if (!*budget || depth>60) return NO;
    --*budget;
    if (v.hidden || v.alpha<=0.98 || (v!=w && v.window!=w)) return NO;
    CGRect r=[v convertRect:v.bounds toView:w];
    CGRect overlap=CGRectIntersection(r,w.bounds);
    if (CGRectIsNull(overlap)) return NO;
    if ((instance(v,"CSCoverSheetView") || instance(v,"SBLockScreenView")) &&
        CGAffineTransformIsIdentity(v.transform) &&
        overlap.size.width>w.bounds.size.width*0.98 &&
        overlap.size.height>w.bounds.size.height*0.98) return YES;
    for (UIView *child in v.subviews)
        if (pkxUnlockCover(child,w,depth+1,budget)) return YES;
    return NO;
}
static BOOL pkxUnlockObscured(NSMutableOrderedSet *all,UIWindow *target)
{
    for (UIWindow *w in all) {
        if (w==target || w.hidden || w.alpha<=0.05 ||
            w.windowLevel<target.windowLevel ||
            instance(w,"SBWallpaperWindow") ||
            instance(w,"SBFWallpaperWindow")) continue;
        CGRect r=[w convertRect:w.bounds toWindow:target];
        CGRect overlap=CGRectIntersection(r,target.bounds);
        if (!CGRectIsNull(overlap) &&
            overlap.size.width>target.bounds.size.width*0.8 &&
            overlap.size.height>target.bounds.size.height*0.8) return YES;
    }
    return NO;
}
static void pkxUnlockPoll(void *arg)
{
    (void)arg;
    @autoreleasepool {
        if (!offlineShell) return;
        mach_timebase_info_data_t tb;
        if (mach_timebase_info(&tb)!=KERN_SUCCESS || !tb.denom) return;
        uint64_t ms=mach_absolute_time()*tb.numer/tb.denom/1000000ull;
        if (ms>=95000) {
            pkxUnlockClear();
            return;
        }
        if (ms>=70000) {
            NSMutableOrderedSet *all=[NSMutableOrderedSet orderedSet];
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wdeprecated-declarations"
            [all addObjectsFromArray:UIApplication.sharedApplication.windows ?: @[]];
#pragma clang diagnostic pop
            for (UIScene *scene in UIApplication.sharedApplication.connectedScenes)
                if ([scene isKindOfClass:[UIWindowScene class]])
                    [all addObjectsFromArray:((UIWindowScene *)scene).windows];
            BOOL valid=pkxUnlockWindows(all);
            struct Seen counts={.budget=6500};
            UIWindow *home=nil,*lock=nil;
            for (UIWindow *w in all) {
                if (!w.hidden && w.alpha>0.05 && !CGRectIsEmpty(w.bounds))
                    visit(w,w,0,NO,&counts);
                if (!pkxUnlockWindow(w)) continue;
                if (instance(w,"SBHomeScreenWindow")) {
                    if (home) { valid=NO; break; }
                    home=w;
                }
                if (instance(w,"SBCoverSheetWindow") || instance(w,"SBLockScreenWindow")) {
                    if (lock) { valid=NO; break; }
                    lock=w;
                }
            }
            BOOL marked=NO;
            unsigned coverBudget=6500;
            if (valid && !counts.limited && counts.covers && lock &&
                pkxUnlockCover(lock,lock,0,&coverBudget) &&
                !pkxUnlockObscured(all,lock)) {
                pkxUnlockMark(lock,1);
                marked=YES;
            } else if (valid && !counts.limited && !counts.covers && counts.roots &&
                       counts.icons>=8 && counts.dockicons>=1 && home) {
                if (!pkxUnlockObscured(all,home)) {
                    pkxUnlockMark(home,2);
                    marked=YES;
                }
            }
            if (!marked) pkxUnlockClear();
        }
        dispatch_after_f(dispatch_time(DISPATCH_TIME_NOW,
            ms<70000 ? NSEC_PER_SEC : 50*NSEC_PER_MSEC),
            dispatch_get_main_queue(),NULL,pkxUnlockPoll);
    }
}
