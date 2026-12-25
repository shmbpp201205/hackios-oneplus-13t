/* Limited to the system CollectionsPoster process of the disposable guest.
 * Look for the exact names from the 7580 background manifest. Do not
 * enumerate view labels, context identifiers or image contents. */
#import <Foundation/Foundation.h>
#import <QuartzCore/QuartzCore.h>
#import <objc/message.h>
#include <dispatch/dispatch.h>
struct PKXCollectionCount {
    unsigned nodes,roots,shape,images,known,loaded,active,portrait;
};

static void pkxCollectionWalk(CALayer *l,unsigned depth,BOOL visible,struct PKXCollectionCount *count)
{
    if (!l || depth>40 || count->nodes>=1024) return;
    ++count->nodes;
    if ([l isKindOfClass:[CAShapeLayer class]]) ++count->shape;
    if (l.contents) ++count->images;
    BOOL active=visible && !l.hidden && l.opacity>0.01;
    unsigned which=[l.name isEqualToString:@"HOME.HEIC"]?1:
        [l.name isEqualToString:@"Lock Image"]?2:
        [l.name isEqualToString:@"_BACKGROUND"]?4:
        [l.name isEqualToString:@"_CENTER_BACKGROUND"]?8:0;
    count->known|=which;
    if (l.contents) count->loaded|=which;
    if (active) count->active|=which;
    for (CALayer *sub in l.sublayers) pkxCollectionWalk(sub,depth+1,active,count);
}

static void pkxObserveCollection(void *ctx)
{
    @autoreleasepool {
        @try {
            NSMutableOrderedSet *roots=[NSMutableOrderedSet orderedSet];
            Class context=NSClassFromString(@"CAContext");
            SEL all=NSSelectorFromString(@"allContexts");
            if ([context respondsToSelector:all]) {
                id contexts=((id(*)(id,SEL))objc_msgSend)(context,all);
                for (id obj in contexts) {
                    if (![obj respondsToSelector:@selector(layer)]) continue;
                    id layer=((id(*)(id,SEL))objc_msgSend)(obj,@selector(layer));
                    if ([layer isKindOfClass:[CALayer class]]) [roots addObject:layer];
                }
            }
            struct PKXCollectionCount c={0};
            for (CALayer *l in roots) {
                c.roots++;
                if (l.bounds.size.width>300 && l.bounds.size.height>1.9*l.bounds.size.width)
                    ++c.portrait;
                pkxCollectionWalk(l,0,YES,&c);
            }
            if (!c.roots) return;
            int fd=open("/dev/console",O_WRONLY|O_NOCTTY);
            if (fd>=0) {
                char line[100];
                int n=snprintf(line,sizeof(line),
                    "PKX-WALL ca t=%u r=%u p=%u l=%u i=%u s=%u k=%u d=%u v=%u\n",
                    (unsigned)(uintptr_t)ctx,c.roots,c.portrait,c.nodes,c.images,c.shape,
                    c.known,c.loaded,c.active);
                if (n>0 && n<(int)sizeof line) (void)write(fd,line,(size_t)n);
                close(fd);
            }
        } @catch (NSException *exception) {
            (void)exception;
        }
    }
}

static void pkxScheduleCollection(void)
{
    if (strcmp(pkx_client,"CollectionsPoster")) return;
#if defined(PKX_PREFETCH) || defined(PKX_DEMAND)
    static const unsigned offsets[]={1,2,12,59};
#else
    static const unsigned offsets[]={2,12,59};
#endif
    for (unsigned i=0;i<sizeof(offsets)/sizeof(offsets[0]);i++)
        dispatch_after_f(dispatch_time(DISPATCH_TIME_NOW,offsets[i]*(int64_t)NSEC_PER_SEC),
                         dispatch_get_main_queue(),(void *)(uintptr_t)offsets[i],pkxObserveCollection);
}
