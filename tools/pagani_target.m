/* Included by the stock-grid test build only. No user labels, bundle lists
 * or images are exported. For known tiles record the on-screen position and
 * summary of the largest ordinary UIImage inside the icon, when available.
 * A missing UIImage is not a failed icon. Layered icons need not have one. */
#ifdef PKX_FIRST_PAGE
#include "pagani_first_page.h"
#endif
static id pkxObjectGetter(id obj,const char *method)
{
    if (!obj) return nil;
    SEL s=sel_registerName(method);
    Method m=class_getInstanceMethod(object_getClass(obj),s);
    char type[16]={0};
    if (!m || method_getNumberOfArguments(m)!=2) return nil;
    method_getReturnType(m,type,sizeof type);
    if (type[0]!='@') return nil;
    return ((id(*)(id,SEL))objc_msgSend)(obj,s);
}
static unsigned pkxStockKind(id view)
{
    id icon=pkxObjectGetter(view,"icon");
    id leaf=pkxObjectGetter(icon,"leafIdentifier");
    if (![leaf isKindOfClass:[NSString class]]) leaf=pkxObjectGetter(icon,"applicationBundleID");
    if (![leaf isKindOfClass:[NSString class]]) return 0;
    NSArray *list=@[@"com.apple.Preferences",@"com.apple.mobilemail",@"com.apple.mobilenotes",
        @"com.apple.mobileslideshow",@"com.apple.mobilecal",@"com.apple.mobiletimer",
        @"com.apple.Maps",@"com.apple.AppStore",@"com.apple.Health",@"com.apple.Passbook",
        @"com.apple.facetime",@"com.apple.tv",@"com.apple.Home",@"com.apple.camera",
        @"com.apple.mobilephone",@"com.apple.mobilesafari",@"com.apple.MobileSMS",
        @"com.apple.Music",@"com.apple.calculator",@"com.apple.reminders"];
    NSUInteger i=[list indexOfObject:leaf];
#ifdef PKX_PALETTE
    if (i==NSNotFound) {
        id other=pkxObjectGetter(icon,"applicationBundleID");
        if ([other isKindOfClass:[NSString class]]) i=[list indexOfObject:other];
    }
#ifdef PKX_STUDIO
    if (i==NSNotFound) {
        NSArray *more=@[@"com.apple.journal",@"com.apple.games",@"com.apple.Preview",
            @"com.apple.Passwords",@"com.apple.freeform"];
        NSUInteger n=[more indexOfObject:leaf];
        if (n!=NSNotFound) return 22+(unsigned)n;
    }
#endif
#endif
    return i==NSNotFound ? 0 : (unsigned)i+1;
}
struct pkx_art {
#ifdef PKX_FIRST_PAGE
    unsigned verified;
#endif
    unsigned budget,n,images,leaves;
    UIView *target;
    char kind[15],tone[15],range[15],layers[15];
#ifdef PKX_PALETTE
    char formats[15],sizes[15],surface[15];
#endif
};
#ifdef PKX_PALETTE
static void pkxLayerSource(CALayer *l,unsigned level,unsigned *left,
                           CGImageRef *best,unsigned *mask)
{
    if (!l || !*left || level>9 || l.hidden || l.opacity<0.05) return;
    --*left;
    id o=l.contents;
    if (o) {
        const char *name=object_getClassName(o);
#ifdef PKX_STUDIO
        static unsigned slots;
        if (name && slots<1 && l.bounds.size.width>=45) {
            pkxStockLog("layer %.24s %.24s %u,%u %u,%u",object_getClassName(l),name,
                       (unsigned)l.bounds.size.width,(unsigned)l.bounds.size.height,
                       __atomic_load_n(&pkxArtAsked[0],__ATOMIC_RELAXED),
                       __atomic_load_n(&pkxArtAsked[1],__ATOMIC_RELAXED));
            ++slots;
        }
#endif
        if (name && (!strcmp(name,"CGImage") || !strcmp(name,"__NSCFType")) &&
            CFGetTypeID((CFTypeRef)o)==CGImageGetTypeID()) {
            CGImageRef img=(CGImageRef)o;
            size_t width=CGImageGetWidth(img);
            *mask|=1;
            if (width>=48 && width<=600 && width==CGImageGetHeight(img) &&
                (!*best || CGImageGetWidth(*best)<width)) *best=img;
        } else if (name && strstr(name,"Surface")) *mask|=2;
        else if (name && strstr(name,"Image")) *mask|=4;
        else *mask|=8;
    }
    for (CALayer *sub in l.sublayers) pkxLayerSource(sub,level+1,left,best,mask);
}
static void pkxLayerReport(struct pkx_art *a,unsigned ms)
{
    unsigned providers=0;
    static const char *classes[]={"SBLeafIcon","SBApplicationIcon","SBHApplicationIcon"};
    const char *methods[]={"makeIconLayerWithInfo:traitCollection:context:options:",
                           "makeIconImageWithInfo:traitCollection:context:options:"};
    for (unsigned i=0;i<3;i++) for (unsigned j=0;j<2;j++) {
        Class c=objc_lookUpClass(classes[i]);
        Method m=c ? class_getInstanceMethod(c,sel_registerName(methods[j])) : NULL;
        if (m && !strcmp(method_getTypeEncoding(m),"@72@0:8{SBIconImageInfo={CGSize=dd}dd}16@48@56Q64"))
            providers|=1u<<(i*2+j);
    }
    char line[124];
    int n=snprintf(line,sizeof line,"PKX-FX source %u %u %s %s %s\n",ms,providers,
                   a->formats,a->sizes,a->surface);
    int fd=open("/dev/console",O_WRONLY|O_NOCTTY);
    if (fd>=0) {
        if (n>0 && (unsigned)n<sizeof line) write(fd,line,n);
        close(fd);
    }
}
#endif
static void pkxFindSprite(UIView *v,unsigned depth,struct pkx_art *a,
                          CGImageRef *best,unsigned *count)
{
    if (!a->budget || depth>9 || v.hidden || v.alpha<=0.05) return;
    --a->budget;
    if (v.layer.contents) ++*count;
    if ([v isKindOfClass:[UIImageView class]]) {
        CGImageRef img=((UIImageView *)v).image.CGImage;
        if (img && CGImageGetWidth(img)>=48 && CGImageGetWidth(img)<=600 &&
            CGImageGetWidth(img)==CGImageGetHeight(img) &&
            (!*best || CGImageGetWidth(*best)<CGImageGetWidth(img))) *best=img;
    }
    for (UIView *sub in v.subviews) pkxFindSprite(sub,depth+1,a,best,count);
}
static void pkxStockTile(UIView *v,UIWindow *w,struct pkx_art *a,unsigned depth)
{
    if (!a->budget || depth>58 || v.hidden || v.alpha<=0.05) return;
    --a->budget;
    if (instance(v,"SBIconView") || instance(v,"SBHIconView")) {
        CGRect r=[v convertRect:v.bounds toView:w];
        CGFloat cx=CGRectGetMidX(r),cy=CGRectGetMidY(r);
        if (!(cx>=18 && cx<388 && cy>=286 && cy<=675)) return;
        unsigned x=(unsigned)(cx-18)/94,y=(unsigned)(cy-286)/101;
        unsigned i=y*4+x;
        if (x>=4 || y>=4 || i>=14 || a->kind[i]!='.') return;
        unsigned idn=pkxStockKind(v);
#ifdef PKX_STUDIO
        if (i==9 && !idn) {
            /* Permitted list only. The Home app and HomeKit use different IDs. */
            id icon=pkxObjectGetter(v,"icon");
            SEL check=sel_registerName("applicationBundleID");
            pkxStockLog("unknown %.28s %u",object_getClassName(icon),
                        (unsigned)[icon respondsToSelector:check]);
        }
#endif
        static const char chars[]="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_";
        a->kind[i]=chars[idn]; ++a->n;
        if (!idn) return;
#ifdef PKX_FIRST_PAGE
        if (i!=12 && v.window==w) {
            CGPoint center=CGPointMake(0.5*pkx_first_x2(i),0.5*pkx_first_y2(i));
            UIView *hit=[w hitTest:center withEvent:nil];
            if (CGRectContainsPoint(CGRectInset(r,6,6),center) &&
                (hit==v || [hit isDescendantOfView:v])) a->verified|=1u<<i;
        }
#endif
        ++a->leaves;
        unsigned count=0;
        CGImageRef sprite=NULL;
        pkxFindSprite(v,0,a,&sprite,&count);
#ifdef PKX_PALETTE
        unsigned left=96,mask=0;
        pkxLayerSource(v.layer,0,&left,&sprite,&mask);
        a->surface[i]=chars[mask];
        if (sprite) {
            a->formats[i]=chars[MIN(CGImageGetBitsPerPixel(sprite)/4,63u)];
            a->sizes[i]=chars[MIN(CGImageGetWidth(sprite)/4,63u)];
        }
#endif
        a->layers[i]=chars[MIN(count,63u)];
        if (sprite) {
            unsigned char raw[32*32*4]={0};
            CGColorSpaceRef cs=CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
            CGContextRef cg=cs ? CGBitmapContextCreate(raw,32,32,8,128,cs,
                kCGBitmapByteOrder32Big|kCGImageAlphaPremultipliedLast) : NULL;
            if (cg) {
                CGContextDrawImage(cg,CGRectMake(0,0,32,32),sprite);
                unsigned n=0,total=0,lo=255,hi=0;
                for (unsigned row=3;row<29;row++) for (unsigned col=3;col<29;col++) {
                    const unsigned char *p=raw+(row*32+col)*4;
                    if (p[3]<230) continue;
                    unsigned y8=(54*p[0]+183*p[1]+19*p[2]+128)>>8;
                    n++; total+=y8; lo=MIN(lo,y8); hi=MAX(hi,y8);
                }
                if (n>=170) {
                    a->tone[i]=chars[(total/n)>>2];
                    a->range[i]=chars[(hi-lo)>>2];
                    ++a->images;
                }
                CGContextRelease(cg);
            }
            if (cs) CGColorSpaceRelease(cs);
        }
        if (idn==1 && i==13 && CGRectContainsPoint(CGRectInset(r,6,6),CGPointMake(155,630)))
            a->target=v;
        return;
    }
    for (UIView *sub in v.subviews) pkxStockTile(sub,w,a,depth+1);
}
static void pkxUnmark(void *ctx)
{
    UIView *band=(UIView *)ctx;
    [band removeFromSuperview];
    [band release];
}
static void pkxMeasureGrid(NSOrderedSet *all,unsigned long long ms)
{
    static BOOL inspected,armed;
    if (ms<99000 || ms>=253000 || (inspected && (ms<216000 || armed))) return;
    @try {
        for (UIWindow *home in all) {
            if (!instance(home,"SBHomeScreenWindow") || home.hidden || home.alpha<0.99 ||
                home.screen!=UIScreen.mainScreen || !CGRectEqualToRect(home.bounds,home.screen.bounds) ||
                home.screen.scale!=3 || (unsigned)home.bounds.size.width!=405 ||
                (unsigned)home.bounds.size.height!=880) continue;
            struct pkx_art a={.budget=6500};
            memset(a.kind,'.',14); memset(a.tone,'.',14);
            memset(a.range,'.',14); memset(a.layers,'.',14);
#ifdef PKX_PALETTE
            memset(a.formats,'.',14); memset(a.sizes,'.',14); memset(a.surface,'.',14);
#endif
            pkxStockTile(home,home,&a,0);
            BOOL match=NO;
            if (a.budget && a.target && a.target.window==home && a.n>=10) {
                UIView *hit=[home hitTest:CGPointMake(155,630) withEvent:nil];
                match=(hit==a.target || [hit isDescendantOfView:a.target]);
            }
            BOOL mark=ms>=216000 && !armed && match;
#ifdef PKX_FIRST_PAGE
            mark=mark && a.n==14 && pkx_first_permit(a.kind,a.verified);
#endif
            if (!inspected || ms>=216000) {
#ifdef PKX_PALETTE
                pkxLayerReport(&a,(unsigned)ms);
#endif
                char line[128];
                int n=snprintf(line,sizeof line,"PKX-FX grid %u %u,%u,%u,%u,%u %s %s %s %s\n",
                   (unsigned)ms,a.n,a.leaves,a.images,(unsigned)match,(unsigned)mark,
                   a.kind,a.tone,a.range,a.layers);
                int fd=open("/dev/console",O_WRONLY|O_NOCTTY);
                if (fd>=0) {
                    if (n>0 && (unsigned)n<sizeof line) write(fd,line,n);
                    close(fd);
                }
                inspected=YES;
            }
#if defined(PKX_PREFETCH) || defined(PKX_DEMAND)
            return; /* Manual run, no tap marker. */
#endif
            if (mark) {
                /* A marker on Home only. The touch test rechecks this exact
                 * pattern on actual backboardd output before every tap. */
#ifdef PKX_FIRST_PAGE
                unsigned pattern=PKX_FIRST_MARK;
#else
                unsigned pattern=0xb2d5;
#endif
                UIView *strip=[pkxBand(home,CGRectMake(106,690,96,6),UIColor.blackColor) retain];
                strip.userInteractionEnabled=NO;
                strip.accessibilityElementsHidden=YES;
                for (unsigned k=0;k<16;k++) if (pattern&(1u<<k))
                    pkxBand(strip,CGRectMake(k*6,0,6,6),UIColor.whiteColor);
                armed=YES;
                dispatch_after_f(dispatch_time(DISPATCH_TIME_NOW,65*NSEC_PER_SEC),
                    dispatch_get_main_queue(),strip,pkxUnmark);
            }
            return;
        }
    } @catch (NSException *e) { (void)e; armed=YES; }
}
