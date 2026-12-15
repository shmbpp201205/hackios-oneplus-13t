/* Disposable UIKit calibration chart on the guest's Home window. Never key,
 * never intercept touches, never read screen contents or change preferences.
 * Keep the same normalized geometry as pagani_chart.h. */
#import <QuartzCore/QuartzCore.h>

static UIView *pkxChart;
static UIView *pkxStrips;
static unsigned pkxTrial;

static UIView *pkxBand(UIView *parent, CGRect frame, UIColor *color)
{
    UIView *v=[[[UIView alloc] initWithFrame:frame] autorelease];
    v.backgroundColor=color;
    v.userInteractionEnabled=NO;
    [parent addSubview:v];
    return v;
}

static void pkxHide(void *arg)
{
    if ((uintptr_t)arg!=pkxTrial || !pkxChart) return;
    [pkxStrips.layer removeAnimationForKey:@"pkx-motion"];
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
}

static void pkxShowChart(NSOrderedSet *windows, unsigned long long ms)
{
    if (!offlineShell || pkxChart || pkxTrial>=2 || ms<99000 || ms>259000 ||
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
    CGFloat sw=home.bounds.size.width, sh=home.bounds.size.height;
    if (sw<300 || sh<600 || sh/sw<2.0 || sh/sw>2.3) return;
    CGFloat w=sw*0.75,h=sh*0.40;
    pkxTrial++;
    void *serial=(void *)(uintptr_t)pkxTrial;
    @try {
        pkxChart=[pkxBand(home,CGRectMake(sw/8,sh*0.30,w,h),UIColor.blackColor) retain];
        pkxChart.clipsToBounds=YES;
        pkxChart.accessibilityElementsHidden=YES;
        UIView *left=pkxBand(pkxChart,CGRectMake(0,0,w/2,h),UIColor.blackColor);
        left.clipsToBounds=YES;
        pkxStrips=[pkxBand(left,CGRectMake(0,0,w*18/32,h),UIColor.blackColor) retain];
        for (unsigned i=0;i<18;i+=2)
            pkxBand(pkxStrips,CGRectMake(w*i/32,0,w/32,h),UIColor.whiteColor);
        pkxBand(pkxChart,CGRectMake(w*0.75,0,w/4,h),UIColor.whiteColor);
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
}
