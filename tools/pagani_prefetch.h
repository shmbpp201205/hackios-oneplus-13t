/* One serial worker. No UIKit calls or retained images. */
#include <errno.h>
#include <fcntl.h>
#include <stdlib.h>
#include <sys/stat.h>
#include <unistd.h>

struct pkxRange { const char *path; unsigned offset, length, stage; };
#define PKX_CHUNK 65536u
#define PKX_MAX_READ (40u*1024*1024)

static int pkxExpired(const struct pkxRange *r,unsigned start)
{
    unsigned now=pkxArtMS();
#ifdef PKX_EARLY
    if (r->stage==1) return now>=42000 || now-start>=2200;
#else
    (void)r;
#endif
    return now-start>=3000;
}

static int pkxReadRange(const struct pkxRange *r, void *buf, unsigned start, unsigned *total)
{
    struct stat st;
    if (!r->length || r->length > PKX_MAX_READ-*total || pkxExpired(r,start)) return 0;
    int fd=open(r->path,O_RDONLY|O_NOFOLLOW|O_NONBLOCK|O_CLOEXEC);
    if (fd<0) return 0;
    unsigned done=0, retries=0;
    if (!fstat(fd,&st) && S_ISREG(st.st_mode) && st.st_size >= (off_t)r->offset+r->length) {
        while (done<r->length && !pkxExpired(r,start)) {
            unsigned left=r->length-done;
            ssize_t n=pread(fd,buf,left<PKX_CHUNK ? left : PKX_CHUNK,(off_t)r->offset+done);
            if (n<0 && errno==EINTR && retries++<3) continue;
            if (n<=0) break;
            done+=(unsigned)n;
            *total+=(unsigned)n;
        }
    }
    close(fd);
    return done==r->length;
}

static void pkxPrefetch(void *unused)
{
    (void)unused;
    static const struct pkxRange plan[]={
#include "pagani_prefetch_files.inc"
    };
#if defined(PKX_GALLERY) && !defined(PKX_EARLY)
    if (!unused) {
        unsigned now=pkxArtMS();
        unsigned wait=now<44000 ? 44000-now : 4000;
        dispatch_after_f(dispatch_time(DISPATCH_TIME_NOW,wait*(int64_t)NSEC_PER_MSEC),
            dispatch_get_global_queue(DISPATCH_QUEUE_PRIORITY_LOW,0),(void *)(uintptr_t)1,pkxPrefetch);
    }
#endif
    void *buf=malloc(PKX_CHUNK);
    if (!buf) return;
    unsigned start=pkxArtMS(), total=0, ok=0, attempts=0;
    for (unsigned i=0;i<sizeof(plan)/sizeof(plan[0]);++i) {
        unsigned stage=plan[i].stage;
#ifdef PKX_GALLERY
        if ((stage==1)!=(unused!=NULL)) continue;
#endif
        ok+=pkxReadRange(&plan[i],buf,start,&total);
        ++attempts;
        if (i+1==sizeof(plan)/sizeof(plan[0]) || plan[i+1].stage!=stage) {
            pkxStockLog("warm %u %u/%u bytes=%u start=%u ms=%u",stage,ok,attempts,total,start,pkxArtMS()-start);
            attempts=ok=0;
            if (pkxArtMS()-start>=3000) break;
        }
    }
    free(buf);
}
#ifdef PKX_EARLY
/* Called on the private serial sampling queue. The actual reads never run there.
 * Do not catch up during a late unlock or compete with the first app at 60s. */
static void pkxCheckEarly(unsigned now)
{
    static unsigned scheduled;
    if (scheduled || now<34000) return;
    scheduled=1;
    pkxStockLog("early %u",now);
    dispatch_async_f(dispatch_get_global_queue(DISPATCH_QUEUE_PRIORITY_DEFAULT,0),
                     (void *)(uintptr_t)1,pkxPrefetch);
}
#endif
