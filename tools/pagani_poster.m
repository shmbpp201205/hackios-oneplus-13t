/* In the disposable graphics build, use PosterUIFoundation's own portable
 * snapshot encoder. The live scene and CALayerHost still belong to iOS. */
#import <objc/runtime.h>
#include <mach-o/dyld.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#ifdef PKX_GALLERY
#include "pagani_gallery_watch.h"
#endif

static IMP pkx_png;
static SEL pkx_png_sel;
static unsigned pkx_installed,pkx_reported;
static const char *pkx_client;
#ifdef PKX_COLLECTION
#include "pagani_collection.m"
#endif

static void pkx_note(const char *event,unsigned v)
{
    char line[104];
    int n=snprintf(line,sizeof line,"PKX-WALL %.12s %.24s v=%u\n",event,pkx_client,v);
    if (n<=0 || n>=(int)sizeof line) return;
    int fd=open("/dev/console",O_WRONLY|O_NOCTTY);
    if (fd>=0) { (void)write(fd,line,n); close(fd); }
}

#ifdef PKX_PULSE
static SEL pkx_sized_sel;
static void pkx_note_used(void *ctx)
{
    pkx_note("used",(unsigned)(uintptr_t)ctx);
}
#endif
#ifdef PKX_DAWN
/* Timestamp the first call of each kind on and off the SpringBoard main
 * thread. Worker scheduling cannot change the timestamps. Each record has
 * a single writer and stays immutable after it has been queued. */
struct pkx_png_event { unsigned kind,start,end,ok; };
static struct pkx_png_event pkx_png_events[4][2];
static unsigned pkx_png_seen;
static void pkx_png_emit(void *arg)
{
    const struct pkx_png_event *e=arg;
    char line[96];
    int n=snprintf(line,sizeof line,"PKX-WALL png %d %u %u %u %u\n",
                   getpid(),e->kind,e->start,e->end,e->ok);
    if (n<=0 || n>=(int)sizeof line) return;
    int fd=open("/dev/console",O_WRONLY|O_NOCTTY);
    if (fd>=0) { (void)write(fd,line,(size_t)n); close(fd); }
}
static void pkx_png_mark(unsigned kind,unsigned start,unsigned end,unsigned ok)
{
    struct pkx_png_event *e=&pkx_png_events[kind][end!=0];
    *e=(struct pkx_png_event){kind,start,end,ok};
    dispatch_async_f(dispatch_get_global_queue(DISPATCH_QUEUE_PRIORITY_DEFAULT,0),e,pkx_png_emit);
}
#endif
static id pkx_portable(id cls, SEL sel)
{
    (void)sel;
#ifdef PKX_DAWN
    unsigned start=0,kind=0;
    if (pkx_client && !strcmp(pkx_client,"SpringBoard")) {
        kind=(sel==pkx_sized_sel)+(pthread_main_np() ? 2u : 0u);
        if (!(__atomic_fetch_or(&pkx_png_seen,1u<<kind,__ATOMIC_RELAXED)&(1u<<kind))) {
            start=pkxGalleryNow();
            if (start && start<=90000) pkx_png_mark(kind,start,0,0);
            else start=0;
        }
    }
#endif
    id result=((id(*)(id,SEL))pkx_png)(cls,pkx_png_sel);
#ifdef PKX_DAWN
    if (start) {
        unsigned end=pkxGalleryNow();
        if (end>=start && end<=285000) pkx_png_mark(kind,start,end,result!=nil);
    }
#endif
#ifdef PKX_PULSE
    unsigned sized=sel==pkx_sized_sel;
    if (!(__atomic_fetch_or(&pkx_reported,1u<<sized,__ATOMIC_RELAXED)&(1u<<sized))) {
        dispatch_async_f(dispatch_get_global_queue(DISPATCH_QUEUE_PRIORITY_DEFAULT,0),
                         (void *)(uintptr_t)(2*sized+(result!=nil)),pkx_note_used);
#else
    if (!__atomic_exchange_n(&pkx_reported,1,__ATOMIC_RELAXED)) {
        pkx_note("used",result!=nil);
#endif
    }
    return result;
}

static id pkx_portable_size(id cls,SEL sel,uintptr_t block,BOOL twiddle)
{
    (void)block; (void)twiddle;
    return pkx_portable(cls,sel);
}

#ifdef PKX_PULSE
/* 24B119 has an unsigned int and a C bool. Use a distinct implementation
 * with that precise ABI instead of calling the pointer-sized adapter. */
static id pkx_portable_size32(id cls,SEL sel,unsigned block,_Bool twiddle)
{
    (void)block; (void)twiddle;
    return pkx_portable(cls,sel);
}
#endif

static bool pkx_compatible(Method m,unsigned count)
{
    if (!m || method_getNumberOfArguments(m)!=count) return false;
    char type[20]={};
    method_getReturnType(m,type,sizeof type);
    if (type[0]!='@') return false;
    if (count==2) return true;
    method_getArgumentType(m,2,type,sizeof type);
    if (type[0]!='q' && type[0]!='Q') return false;
    method_getArgumentType(m,3,type,sizeof type);
    return type[0]=='c' || type[0]=='B';
}

static void pkx_match(const struct mach_header *header,intptr_t slide)
{
    (void)header; (void)slide;
    if (__atomic_load_n(&pkx_installed,__ATOMIC_ACQUIRE)) return;
    Class c=objc_lookUpClass("PUIImageOnDiskFormat");
    if (!c) return;
    SEL png=sel_registerName("png");
    Method reader=class_getClassMethod(c,png);
    Method basic=class_getClassMethod(c,sel_registerName("defaultATX"));
    Method sized=class_getClassMethod(c,sel_registerName("atxWithBlockSize:twiddling:"));
    if (!pkx_compatible(reader,2) || !method_getImplementation(reader)) return;
    if (__atomic_exchange_n(&pkx_installed,1,__ATOMIC_ACQ_REL)) return;
    pkx_png=method_getImplementation(reader);
    pkx_png_sel=png;
#ifdef PKX_PULSE
    pkx_sized_sel=sel_registerName("atxWithBlockSize:twiddling:");
#endif
    unsigned mask=0;
    if (pkx_compatible(basic,2)) {
        method_setImplementation(basic,(IMP)pkx_portable); mask|=1;
    }
#ifdef PKX_PULSE
    const char *encoding=sized ? method_getTypeEncoding(sized) : NULL;
    if (encoding && !strcmp(encoding,"@24@0:8I16B20") && method_getNumberOfArguments(sized)==4) {
        method_setImplementation(sized,(IMP)pkx_portable_size32); mask|=2;
    } else
#endif
    if (pkx_compatible(sized,4)) {
        method_setImplementation(sized,(IMP)pkx_portable_size); mask|=2;
    }
#ifdef PKX_PHASE
    if (!strcmp(pkx_client,"SpringBoard")
#ifdef PKX_EARLY
        || !strcmp(pkx_client,"Preferences")
#endif
#ifdef PKX_PULSE
        || !strcmp(pkx_client,"PosterBoard")
#endif
        ) pkx_note("format",mask);
#else
    pkx_note("format",mask);
#endif
}

#ifdef PKX_PULSE
/* Avoid Objective-C class realization and console I/O in dyld add-image
 * callbacks. Clear pending before lookup so a concurrent load can re-arm it. */
static unsigned pkx_pending_format;
static void pkx_deferred_match(void *ctx)
{
    (void)ctx;
    __atomic_store_n(&pkx_pending_format,0,__ATOMIC_RELEASE);
    pkx_match(NULL,0);
}
static void pkx_image_added(const struct mach_header *header,intptr_t slide)
{
    (void)header; (void)slide;
    if (__atomic_load_n(&pkx_installed,__ATOMIC_ACQUIRE) ||
        __atomic_exchange_n(&pkx_pending_format,1,__ATOMIC_ACQ_REL)) return;
    dispatch_async_f(dispatch_get_global_queue(DISPATCH_QUEUE_PRIORITY_DEFAULT,0),
                     NULL,pkx_deferred_match);
}
#endif
static void pkx_install_formats(void)
{
#ifdef PKX_PULSE
    pkx_match(NULL,0);
    if (!__atomic_load_n(&pkx_installed,__ATOMIC_ACQUIRE))
        _dyld_register_func_for_add_image(pkx_image_added);
#else
    _dyld_register_func_for_add_image(pkx_match);
#endif
}

__attribute__((constructor)) static void pkx_poster_start()
{
    pkx_client=getprogname();
#ifdef PKX_EARLY
    /* The Settings preview reads PosterBoard snapshots. Only register the same
     * format adapter here. Its main queue is already sampled by libpagani-home. */
    if (pkx_client && (!strcmp(pkx_client,"Preferences")
#ifdef PKX_PULSE
        || !strcmp(pkx_client,"WeatherPoster") || !strcmp(pkx_client,"AegirPoster")
#endif
        )) {
        pkx_install_formats();
        return;
    }
#endif
    if (!pkx_client || (strcmp(pkx_client,"PosterBoard") && strcmp(pkx_client,"SpringBoard") &&
            strcmp(pkx_client,"MercuryPosterExtension") && strcmp(pkx_client,"CollectionsPoster"))) return;
#ifdef PKX_GALLERY
    if (strcmp(pkx_client,"SpringBoard"))
        pkxGalleryStart(!strcmp(pkx_client,"PosterBoard")?2:!strcmp(pkx_client,"CollectionsPoster")?3:4);
#endif
#ifndef PKX_PHASE
    pkx_note("start",1);
#endif
    pkx_install_formats();
#ifdef PKX_COLLECTION
    pkxScheduleCollection();
#endif
}
