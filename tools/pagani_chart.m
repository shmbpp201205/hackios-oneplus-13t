/* Disposable UIKit calibration chart on the guest's Home window. Never key,
 * never intercept touches, never read screen contents or change preferences.
 * Keep the same normalized geometry as pagani_chart.h. */
#import <QuartzCore/QuartzCore.h>

#ifndef PKX_HANDS_ON
static UIView *pkxChart;
static UIView *pkxStrips;
#ifdef PKX_NAV_TEST
static UIView *pkxNavTest;
#endif
#ifdef PKX_TRACK_EDGE
static UIView *pkxMovingEdge;
#endif
#endif
static unsigned pkxTrial;

#ifdef PKX_SCENE
/* Count only known wallpaper objects in the disposable Home scene. Do not
 * copy view labels, context IDs or user image contents into the log. */
struct pkx_scene_count {
    unsigned visited,hosts,snaps,images,visible,layerHosts,opaque;
#ifdef PKX_REPLICA
    unsigned spread,peak,alpha,width;
#endif
};
#ifdef PKX_REPLICA
/* Isolate the source of a black snapshot from the composited result. Tiny
 * offscreen statistics on the built-in asset only. The buffer is never fed
 * back to a view, a Metal texture, the presenter or the log. */
static void pkxReplicaStats(CGImageRef img,struct pkx_scene_count *s)
{
    if (!img || CGImageGetWidth(img)<600 || CGImageGetHeight(img)<1200 ||
        CGImageGetWidth(img)>3000 || CGImageGetHeight(img)>5000) return;
    uint8_t grid[12*24*4]={0};
    CGColorSpaceRef rgb=CGColorSpaceCreateDeviceRGB();
    if (!rgb) return;
    CGContextRef ctx=CGBitmapContextCreate(grid,12,24,8,48,rgb,
        kCGImageAlphaPremultipliedLast|kCGBitmapByteOrder32Big);
    CGColorSpaceRelease(rgb);
    if (!ctx) return;
    CGContextSetInterpolationQuality(ctx,kCGInterpolationNone);
    CGContextDrawImage(ctx,CGRectMake(0,0,12,24),img);
    CGContextRelease(ctx);
    unsigned lo=255,hi=0,alpha=0;
    for (unsigned i=0;i<12*24;i++) {
        unsigned y=(grid[4*i]+2u*grid[4*i+1]+grid[4*i+2])>>2;
        if (y<lo) lo=y;
        if (y>hi) hi=y;
        alpha+=grid[4*i+3];
    }
    if (!s->width || hi-lo>=s->spread) {
        s->width=(unsigned)CGImageGetWidth(img); s->spread=hi-lo;
        s->peak=hi; s->alpha=alpha/(12*24);
    }
}
#ifdef PKX_STOCK_READ
static NSString *const pkxTitaniumPath=@"/Library/Wallpaper/Collections/Titanium-D83-D84.wallpaperCollection/"
    "Wallpapers/7580.Titanium_Blue-D83.wallpaper/"
#ifdef PKX_SCREEN_CLASS
    "7580.Titanium_Blue_Background-405w-880h@3x~iphone.ca/assets/HOME.HEIC";
#else
    "7580.Titanium_Blue_Background-393w-852h@3x~iphone.ca/assets/HOME.HEIC";
#endif
/* Compare a directly decoded, pinned system asset with the replicas. Run
 * this only once, before the chart, with no changes to any layer. */
static void pkxStockRead(void)
{
    @autoreleasepool {
        NSString *path=pkxTitaniumPath;
        int has=access(path.fileSystemRepresentation,R_OK)==0;
        UIImage *asset=has ? [UIImage imageWithContentsOfFile:path] : nil;
        struct pkx_scene_count s={0};
        CGImageRef image=asset.CGImage;
        if (image) pkxReplicaStats(image,&s);
        int fd=open("/dev/console",O_WRONLY|O_NOCTTY);
        if (fd>=0) {
            char line[96];
            int n=snprintf(line,sizeof(line),"PKX-WALL asset f=%u img=%u snap=%u,%u,%u,%u\n",
                           has,!!image,s.width,s.spread,s.peak,s.alpha);
            if (n>0 && n<(int)sizeof(line)) write(fd,line,n);
            close(fd);
        }
    }
}
#ifdef PKX_RESTORE_POSTER
#include "pagani_replica.m"
#endif
#endif
#endif
static void pkxSceneVisit(UIView *view, unsigned depth,BOOL visible,struct pkx_scene_count *s)
{
    if (!view || depth>48 || s->visited>=1700) return;
    s->visited++;
    visible=visible && !view.hidden && view.alpha>0.01 && !CGRectIsEmpty(view.bounds);
    if (instance(view,"_UISceneLayerHostContainerView")) s->hosts++;
    if (instance(view,"PBUISnapshotReplicaView")) s->snaps++;
    Class host=objc_lookUpClass("CALayerHost");
    if (host && [view.layer isKindOfClass:host] && visible) s->layerHosts++;
    if (instance(view,"UIImageView") && ((UIImageView *)view).image) {
        s->images++;
        s->visible+=!!visible;
#ifdef PKX_REPLICA
        if (visible && s->visible<4) pkxReplicaStats(((UIImageView *)view).image.CGImage,s);
#endif
    }
    if (visible && view.backgroundColor && CGColorGetAlpha(view.backgroundColor.CGColor)>0.98 &&
        view.bounds.size.width>360 && view.bounds.size.height>790) s->opaque++;
    for (UIView *child in view.subviews) pkxSceneVisit(child,depth+1,visible,s);
}
static void pkxSceneReport(NSOrderedSet *all,unsigned long long ms)
{
    static unsigned reports;
    if (reports>=2 || (reports && ms<178000)) return;
#ifdef PKX_STOCK_READ
    if (!reports) pkxStockRead();
#endif
    struct pkx_scene_count s={0};
    unsigned nw=0,nv=0,alt=0,home=0;
    for (UIWindow *w in all) {
        BOOL vis=!w.hidden && w.alpha>0.05;
        if (instance(w,"SBHomeScreenWindow") && vis && w.backgroundColor &&
            CGColorGetAlpha(w.backgroundColor.CGColor)>0.98) home++;
        if (!instance(w,"_SBWallpaperSecureWindow")) {
            if (![NSStringFromClass(w.class) containsString:@"Wallpaper"]) continue;
            alt++;
        }
        nw++;
        nv+=!!vis;
        pkxSceneVisit(w,0,vis,&s);
    }
    char msg[128];
#ifdef PKX_REPLICA
    int n=snprintf(msg,sizeof(msg),
        "PKX-WALL scene t=%u w=%u h=%u i=%u o=%u b=%u snap=%u,%u,%u,%u\n",
        (unsigned)(ms/1000),nv,s.layerHosts,s.visible,s.opaque,home,s.width,s.spread,s.peak,s.alpha);
    (void)nw; (void)alt;
#else
    int n=snprintf(msg,sizeof(msg),
        "PKX-WALL scene t=%u w=%u/%u a=%u h=%u/%u s=%u i=%u/%u o=%u b=%u\n",
        (unsigned)(ms/1000),nv,nw,alt,s.layerHosts,s.hosts,s.snaps,s.visible,s.images,s.opaque,home);
#endif
    int fd=open("/dev/console",O_WRONLY|O_NOCTTY);
    if (fd>=0) {
        if (n>0 && n<(int)sizeof(msg)) write(fd,msg,n);
        close(fd);
        reports++;
    }
}
#endif

#ifndef PKX_HANDS_ON
static UIView *pkxBand(UIView *parent, CGRect frame, UIColor *color)
{
    UIView *v=[[[UIView alloc] initWithFrame:frame] autorelease];
    v.backgroundColor=color;
    v.userInteractionEnabled=NO;
    [parent addSubview:v];
    return v;
}

#ifdef PKX_NAV_TEST
/* Ask UIKit to construct its own back indicator. No button image, tint,
 * appearance overrides, content snapshots or interaction with Settings.
 * Coordinates match the disposable 405 x 880 Home calibration scene. */
static void pkxNavShow(UIWindow *home,unsigned ordinal)
{
    if (pkxNavTest || ordinal<1 || ordinal>2 ||
        home.bounds.size.width<404 || home.bounds.size.width>406 ||
        home.bounds.size.height!=880) return;
    CGFloat width=home.bounds.size.width;
    pkxNavTest=[pkxBand(home,CGRectMake(0,120,width,104),
                        UIColor.systemGroupedBackgroundColor) retain];
    pkxNavTest.overrideUserInterfaceStyle=ordinal==1 ? UIUserInterfaceStyleLight : UIUserInterfaceStyleDark;
    pkxNavTest.clipsToBounds=YES;
    pkxNavTest.accessibilityElementsHidden=YES;
    UINavigationBar *bar=[[[UINavigationBar alloc] initWithFrame:CGRectMake(0,30,width,44)] autorelease];
    [pkxNavTest addSubview:bar];
    UINavigationItem *one=[[[UINavigationItem alloc] initWithTitle:@""] autorelease];
    UINavigationItem *two=[[[UINavigationItem alloc] initWithTitle:@""] autorelease];
    one.backButtonDisplayMode=UINavigationItemBackButtonDisplayModeMinimal;
    [bar setItems:@[one,two] animated:NO];
    CGSize fit=[bar sizeThatFits:CGSizeMake(width,104)];
    if (fit.height>=32 && fit.height<=92)
        bar.frame=CGRectMake(0,(104-fit.height)/2,width,fit.height);
    [bar layoutIfNeeded];
    /* Identify this particular test strip, far away from both samples. */
    pkxBand(pkxNavTest,CGRectMake(311,45,14,14),[UIColor greenColor]);
    pkxBand(pkxNavTest,CGRectMake(355,45,14,14),
            ordinal==1 ? [UIColor magentaColor] : [UIColor cyanColor]);
}
#endif

static void pkxHide(void *arg)
{
    if ((uintptr_t)arg!=pkxTrial || !pkxChart) return;
#ifdef PKX_NAV_TEST
    [pkxNavTest removeFromSuperview];
    [pkxNavTest release];
    pkxNavTest=nil;
#endif
    [pkxStrips.layer removeAnimationForKey:@"pkx-motion"];
#ifdef PKX_TRACK_EDGE
    [pkxMovingEdge.layer removeAnimationForKey:@"pkx-edge"];
    [pkxMovingEdge release];
    pkxMovingEdge=nil;
#endif
    [pkxChart removeFromSuperview];
    [pkxStrips release];
    [pkxChart release];
    pkxStrips=nil;
    pkxChart=nil;
}

static void pkxMove(void *arg)
{
    if ((uintptr_t)arg!=pkxTrial || !pkxChart || !pkxChart.window) return;
    CABasicAnimation *move=[CABasicAnimation animationWithKeyPath:@"transform.translation.x"];
    move.fromValue=@0;
    move.toValue=@(-pkxChart.bounds.size.width/16.0);
    move.duration=0.48;
    move.repeatCount=8;
    move.timingFunction=[CAMediaTimingFunction functionWithName:kCAMediaTimingFunctionLinear];
    [pkxStrips.layer addAnimation:move forKey:@"pkx-motion"];
#ifdef PKX_TRACK_EDGE
    CABasicAnimation *edge=[CABasicAnimation animationWithKeyPath:@"transform.translation.x"];
    edge.fromValue=@(-14);
    edge.toValue=@14;
    edge.duration=0.5;
    edge.autoreverses=YES;
    edge.repeatCount=4;
    edge.timingFunction=move.timingFunction;
    [pkxMovingEdge.layer addAnimation:edge forKey:@"pkx-edge"];
#endif
}

#endif
static void pkxShowChart(NSOrderedSet *windows, unsigned long long ms)
{
#if defined(PKX_PREFETCH) || defined(PKX_DEMAND)
    return; /* No calibration views in a manual resource trial. */
#endif
#ifndef PKX_HANDS_ON
    if (pkxChart) return;
#endif
    if (!offlineShell || pkxTrial>=2 || ms<99000 || ms>259000 ||
        (pkxTrial && ms<178000)) return;
    UIWindow *home=nil;
    for (UIWindow *w in windows) {
        if (instance(w,"SBHomeScreenWindow") && !w.hidden && w.alpha>0.98 &&
            w.screen==UIScreen.mainScreen && CGRectEqualToRect(w.bounds,w.screen.bounds)) {
            home=w;
            break;
        }
    }
    if (!home) return;
#if defined(PKX_SCENE) && !defined(PKX_STATIC_HOME)
    pkxSceneReport(windows,ms);
#ifdef PKX_RESTORE_POSTER
    pkxRestorePoster(windows);
#endif
#endif
    CGFloat sw=home.bounds.size.width, sh=home.bounds.size.height;
    if (sw<300 || sh<600 || sh/sw<2.0 || sh/sw>2.3) return;
#ifdef PKX_POSTER
    if (!pkxTrial) {
        int fd=open("/dev/console",O_WRONLY|O_NOCTTY);
        if (fd>=0) {
            char line[96];
            int n=snprintf(line,sizeof line,"PKX-WALL fps=%u scale=%u native=%u,%u\n",
                (unsigned)home.screen.maximumFramesPerSecond,(unsigned)(home.screen.scale*100),
                (unsigned)home.screen.nativeBounds.size.width,(unsigned)home.screen.nativeBounds.size.height);
            if (n>0 && n<(int)sizeof line) write(fd,line,n);
            close(fd);
        }
    }
#endif
    pkxTrial++;
#ifndef PKX_HANDS_ON
    CGFloat w=sw*0.75,h=sh*0.40;
    void *serial=(void *)(uintptr_t)pkxTrial;
    @try {
        pkxChart=[pkxBand(home,CGRectMake(sw/8,sh*0.30,w,h),UIColor.blackColor) retain];
        pkxChart.clipsToBounds=YES;
        pkxChart.accessibilityElementsHidden=YES;
#ifdef PKX_NAV_TEST
        pkxNavShow(home,pkxTrial);
#endif
        UIView *left=pkxBand(pkxChart,CGRectMake(0,0,w/2,h),UIColor.blackColor);
        left.clipsToBounds=YES;
        pkxStrips=[pkxBand(left,CGRectMake(0,0,w*18/32,h),UIColor.blackColor) retain];
        for (unsigned i=0;i<18;i+=2)
            pkxBand(pkxStrips,CGRectMake(w*i/32,0,w/32,h),UIColor.whiteColor);
#ifdef PKX_TRACK_EDGE
        pkxMovingEdge=[pkxBand(pkxChart,CGRectMake(w*0.75,0,w/4+16,h),UIColor.whiteColor) retain];
#else
        pkxBand(pkxChart,CGRectMake(w*0.75,0,w/4,h),UIColor.whiteColor);
#endif
        NSUInteger glass=0;
        for (unsigned i=1;i<=3;++i) {
            UIVisualEffect *effect=nil;
            if (i<3) effect=[UIBlurEffect effectWithStyle:i==1 ? UIBlurEffectStyleLight : UIBlurEffectStyleDark];
            else {
                Class cls=NSClassFromString(@"UIGlassEffect");
                SEL sel=sel_registerName("effectWithStyle:");
                Method m=cls ? class_getClassMethod(cls,sel) : NULL;
                char ret[8]={0},type[8]={0};
                if (m && method_getNumberOfArguments(m)==3) {
                    method_getReturnType(m,ret,sizeof(ret));
                    method_getArgumentType(m,2,type,sizeof(type));
                    if (ret[0]=='@' && (type[0]=='q' || type[0]=='Q'))
                        effect=((id(*)(id,SEL,NSInteger))objc_msgSend)(cls,sel,0);
                }
                if (![effect isKindOfClass:[UIVisualEffect class]]) continue;
                glass=1;
            }
            UIVisualEffectView *v=[[[UIVisualEffectView alloc] initWithEffect:effect] autorelease];
            v.userInteractionEnabled=NO;
            v.frame=CGRectMake(0,(2*i+1)*h/10,w,h/5);
            [pkxChart addSubview:v];
        }
        UIColor *colors[]={UIColor.greenColor,UIColor.magentaColor,UIColor.cyanColor,UIColor.yellowColor};
        for (unsigned i=0;i<4;++i) {
            pkxBand(pkxChart,CGRectMake(w*i/4,0,w/4,h/10),colors[i]);
            pkxBand(pkxChart,CGRectMake(w*i/4,h*0.9,w/4,h/10),colors[3-i]);
        }
        dispatch_after_f(dispatch_time(DISPATCH_TIME_NOW,1200*NSEC_PER_MSEC),
                         dispatch_get_main_queue(),serial,pkxMove);
        dispatch_after_f(dispatch_time(DISPATCH_TIME_NOW,5950*NSEC_PER_MSEC),
                         dispatch_get_main_queue(),serial,pkxHide);
        int fd=open("/dev/console",O_WRONLY|O_NOCTTY);
        if (fd>=0) {
            char line[146];
            int n=snprintf(line,sizeof(line),
                "PKX-CHART id=%u ms=%llu sw=%u sh=%u glass=%u reduce=%u contrast=%u\n",
                pkxTrial,ms,(unsigned)sw,(unsigned)sh,(unsigned)glass,
                (unsigned)UIAccessibilityIsReduceTransparencyEnabled(),
                (unsigned)UIAccessibilityDarkerSystemColorsEnabled());
            if (n>0 && (size_t)n<sizeof(line)) write(fd,line,(size_t)n);
            close(fd);
        }
    } @catch (NSException *e) {
        (void)e;
        pkxHide(serial);
    }
#endif
}
