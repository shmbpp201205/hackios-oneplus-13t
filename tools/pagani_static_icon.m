/* Use the matching bundled artwork for a stock image that lost its colored
 * layers. No replacement views: keep the original SpringBoard icon, mask,
 * badge, tap target, animation and label. Never touch Calendar or Clock. */
#include "pagani_static_icon.h"
static struct pkx_color_stats pkxInspectColor(CGImageRef image)
{
    if (!image) return (struct pkx_color_stats){0};
    unsigned char raw[32*32*4]={0};
    CGColorSpaceRef cs=CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
    CGContextRef ctx=cs ? CGBitmapContextCreate(raw,32,32,8,128,cs,
                           kCGBitmapByteOrder32Big|kCGImageAlphaPremultipliedLast) : NULL;
    if (ctx) {
        CGContextSetInterpolationQuality(ctx,kCGInterpolationMedium);
        CGContextDrawImage(ctx,CGRectMake(0,0,32,32),image);
        CGContextRelease(ctx);
    }
    if (cs) CGColorSpaceRelease(cs);
    return pkx_icon_stats(raw);
}
/* Only the bundled PNGs are immutable. Never cache a request's mask,
 * its colors, its UIImage, or any caller-specific context. */
static CGImageRef pkxBundledImages[PKX_ART_END];
static void pkxLoadBundledImage(void *arg)
{
    static NSString *const paths[]={nil,
        @"/Applications/Preferences.app/Settings60x60@2x.png",
        @"/Applications/Health.app/AppIcon60x60@2x.png",
        @"/Applications/Games.app/AppIcon60x60@2x.png",
        @"/Applications/Passbook.app/AppIcon60x60@2x.png",
        @"/Applications/MobileMail.app/AppIcon60x60@2x.png"};
    unsigned kind=(unsigned)(uintptr_t)arg;
    if (!kind || kind>=PKX_ART_END) return;
    UIImage *stock=[UIImage imageWithContentsOfFile:paths[kind]];
    CGImageRef png=stock.CGImage;
    if (!png || CGImageGetWidth(png)!=120 || CGImageGetHeight(png)!=120 ||
        !pkx_icon_reference(kind,pkxInspectColor(png))) return;
    pkxBundledImages[kind]=CGImageRetain(png);
}
static UIImage *pkxOriginalArt(unsigned kind,UIImage *original)
{
    static dispatch_once_t once[PKX_ART_END];
    if (!kind || kind>=PKX_ART_END) return nil;
    dispatch_once_f(&once[kind],(void *)(uintptr_t)kind,pkxLoadBundledImage);
    CGImageRef png=pkxBundledImages[kind];
    if (!png) return nil;
    CGColorSpaceRef cs=CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
    CGContextRef c=cs ? CGBitmapContextCreate(NULL,192,192,8,768,cs,
                            kCGBitmapByteOrder32Little|kCGImageAlphaPremultipliedFirst) : NULL;
    if (cs) CGColorSpaceRelease(cs);
    if (!c) return nil;
    CGRect bounds=CGRectMake(0,0,192,192);
    CGContextClearRect(c,bounds);
    CGContextDrawImage(c,bounds,original.CGImage);
    CGContextSetBlendMode(c,kCGBlendModeSourceIn);
    CGContextSetInterpolationQuality(c,kCGInterpolationHigh);
    CGContextDrawImage(c,bounds,png);
    CGImageRef restored=CGBitmapContextCreateImage(c);
    CGContextRelease(c);
    UIImage *result=nil;
    if (restored) {
        if (pkx_icon_reference(kind,pkxInspectColor(restored)))
            result=[UIImage imageWithCGImage:restored scale:original.scale orientation:UIImageOrientationUp];
        CGImageRelease(restored);
    }
    return result;
}
static id pkxRecoverArt(id icon,id original,PKXImageInfo info,id traits,NSUInteger options)
{
    if (options!=0x40000001ul || info.size.width!=64 || info.size.height!=64 ||
        info.scale!=3 || ![original isKindOfClass:[UIImage class]]) return original;
    if ([traits isKindOfClass:[UITraitCollection class]] &&
        [(UITraitCollection *)traits userInterfaceStyle]==UIUserInterfaceStyleDark) return original;
    NSString *identifier=pkxLeafValue(icon);
    unsigned kind=pkx_icon_kind(identifier.UTF8String);
    if (!kind) return original;
    UIImage *before=(UIImage *)original;
    CGImageRef img=before.CGImage;
    if (!img || before.imageOrientation!=UIImageOrientationUp || before.scale!=3 ||
        CGImageGetWidth(img)!=192 || CGImageGetHeight(img)!=192) return original;
    struct pkx_color_stats color=pkxInspectColor(img);
    UIImage *answer=nil;
    if (pkx_icon_damaged(kind,color)) answer=pkxOriginalArt(kind,before);
#ifdef PKX_STUDIO
    static unsigned seen;
    if (!(__atomic_fetch_or(&seen,1u<<kind,__ATOMIC_RELAXED)&(1u<<kind)))
        pkxStockLog("icon %u,%u,%u,%u,%u,%u,%u",kind,(unsigned)(answer!=nil),
                    color.r,color.g,color.b,color.spread,color.pale);
#endif
    return answer ?: original;
}
