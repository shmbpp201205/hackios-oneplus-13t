/* Compatibility for a blank D83 Home poster in the disposable guest.
 * Keep the replica, layer tree, layout and effects owned by SpringBoard.
 * The statistics canvas is separate from the source used by the GPU. */
static BOOL pkxD83Asset(UIImage *asset)
{
    CGImageRef original=asset.CGImage;
    if (!original || CGImageGetWidth(original)!=1080 || CGImageGetHeight(original)!=2340) return NO;
    struct pkx_scene_count info={0};
    pkxReplicaStats(original,&info);
    return info.width==1080 && info.spread>=80 && info.peak>=130 && info.alpha==255;
}

static void pkxBlackReplicas(UIView *v,BOOL replica,NSMutableArray *result,unsigned depth,unsigned *budget)
{
    if (!v || !*budget || depth>48 || v.hidden || v.alpha<=0.01 || CGRectIsEmpty(v.bounds)) return;
    --*budget;
    replica|=instance(v,"PBUISnapshotReplicaView");
    if (replica && instance(v,"UIImageView")) {
        UIImageView *view=(UIImageView *)v;
        CGImageRef image=view.image.CGImage;
        if (image && CGImageGetWidth(image)==1216 && CGImageGetHeight(image)==2640 &&
            view.bounds.size.width>360 && view.bounds.size.height>790 && !view.animationImages.count) {
            struct pkx_scene_count info={0};
            pkxReplicaStats(image,&info);
            if (info.width==1216 && !info.spread && !info.peak && info.alpha==255)
                [result addObject:view];
        }
    }
    for (UIView *child in v.subviews) pkxBlackReplicas(child,replica,result,depth+1,budget);
}

static void pkxRestorePoster(NSOrderedSet *windows)
{
    if (!offlineShell || ![NSThread isMainThread]) return;
#ifdef PKX_STATIC_HOME
    /* On 24B119 the live host can remain opaque even when both replicas
     * contain a valid image. A static collection is displayable directly in
     * the system wallpaper window. Do not place anything in Home or any
     * interactive window. No new window, bitmap rendering or screen copy. */
    static UIImageView *poster;
    if (poster && poster.window && [windows containsObject:poster.window]) return;
    if (poster) {
        [poster removeFromSuperview];
        [poster release];
        poster=nil;
    }
#endif
    unsigned budget=1700,changed=0,source=0;
    NSMutableArray *found=[NSMutableArray array];
    for (UIWindow *w in windows) {
        if (instance(w,"_SBWallpaperSecureWindow") && w.screen==UIScreen.mainScreen)
            pkxBlackReplicas(w,NO,found,0,&budget);
    }
    if (budget && found.count && found.count<=3) {
        UIImage *asset=[UIImage imageWithContentsOfFile:pkxTitaniumPath];
        if (pkxD83Asset(asset)) source=1;
#ifndef PKX_HEIC_ONLY
        else {
            asset=[UIImage imageWithContentsOfFile:@"/hakios/wall/D83-HOME.jpg"];
            if (pkxD83Asset(asset)) source=2;
        }
#endif
        if (source) {
#ifdef PKX_STATIC_HOME
            UIImageView *first=[found firstObject];
            UIWindow *target=first.window;
            BOOL same=target && instance(target,"_SBWallpaperSecureWindow") &&
                !target.hidden && target.alpha>=0.98 && target.screen==UIScreen.mainScreen &&
                CGRectEqualToRect(target.bounds,target.screen.bounds);
            for (UIImageView *view in found) if (view.window!=target) same=NO;
            if (same) {
                poster=[[UIImageView alloc] initWithFrame:target.bounds];
                poster.userInteractionEnabled=NO;
                poster.accessibilityElementsHidden=YES;
                poster.contentMode=UIViewContentModeScaleAspectFill;
                poster.clipsToBounds=YES;
                poster.autoresizingMask=UIViewAutoresizingFlexibleWidth|UIViewAutoresizingFlexibleHeight;
                poster.image=asset;
                [target addSubview:poster];
                changed=(poster.window==target && poster.image.CGImage==asset.CGImage);
            }
#else
            for (UIImageView *view in found) {
                if (!view.window || !instance(view.window,"_SBWallpaperSecureWindow")) continue;
                UIImage *replacement=[UIImage imageWithCGImage:asset.CGImage
                                            scale:view.image.scale orientation:asset.imageOrientation];
                if (!replacement) continue;
                view.image=replacement;
                changed+=view.image.CGImage==asset.CGImage;
            }
#endif
        }
    }
    int fd=open("/dev/console",O_WRONLY|O_NOCTTY);
    if (fd>=0) {
        char line[80];
        int n=snprintf(line,sizeof(line),
#ifdef PKX_STATIC_HOME
                       "PKX-WALL still n=%u src=%u set=%u\n",
#else
                       "PKX-WALL replica n=%u src=%u set=%u\n",
#endif
                       (unsigned)found.count,source,changed);
        if (n>0 && n<(int)sizeof(line)) write(fd,line,n);
        close(fd);
    }
}
