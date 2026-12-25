/* Run via pagani_glide_read_test.py against the transformed Mesa source. */
#include <assert.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "pagani_ownership.h"
#include "pagani_refresh.h"
#include "pagani_retained.h"
#include "pagani_mirror.h"

typedef uintptr_t vm_address_t;
typedef size_t vm_size_t;
#define KERN_SUCCESS 0
#define mach_task_self() 1
#define DISPATCH_APPLY_AUTO 0
enum { MiB=1024*1024 };
static char data[32*MiB+64];
static uint64_t counts[4],clock_ticks;
static const char *fault;
static bool retry;
static unsigned lanes=4;
static uint64_t mach_absolute_time(void)
{
    return __atomic_add_fetch(&clock_ticks,1,__ATOMIC_RELAXED);
}
static void pkx_glide_add(unsigned i,uint64_t n)
{
    assert(i<4);
    __atomic_fetch_add(&counts[i],n,__ATOMIC_RELAXED);
}
static int vm_read_overwrite(int task,vm_address_t src,vm_size_t n,
                             vm_address_t dest,vm_size_t *got)
{
    assert(task==1 && n && n<=32768);
    assert(src>=(uintptr_t)data && src-(uintptr_t)data<=sizeof(data)-n);
    if ((retry && n>16384) || (fault && src<=(uintptr_t)fault && (uintptr_t)fault-src<n)) {
        *got=n-1;
        return 0;
    }
    memcpy((void *)dest,(const void *)src,n);
    *got=n;
    return 0;
}
#define XXH_INLINE_ALL
#include "util/xxhash.h"
#include "read.inc"

struct rwa_buffer {
    unsigned char pkx_owner;
    bool pkx_retained,mirror_hashed;
    void *mirror,*map;
    size_t size;
    uint64_t mirror_hash;
    unsigned pulls;
    void *encodings;
    bool listed;
};
struct rwa_buffer_texture {
    struct rwa_buffer *source;
    bool unlinked,written,hashed;
};
#define mirror_read pkx_sliced_read
#define RWA_ARGBUF_LOCKED ((void)0)
#include "pagani_glide_seed.h"
#undef RWA_ARGBUF_LOCKED
#undef mirror_read

static void initial_transfer(void)
{
    static char dst[2*MiB+33];
    const size_t sizes[]={1,32768,32769,MiB,2*MiB+31};
    for (unsigned k=0;k<sizeof sizes/sizeof sizes[0];k++) {
        size_t n=sizes[k];
        struct rwa_buffer b={.size=n,.map=dst+1};
        assert(pkx_glide_copy(&b,data,dst,n)==PKX_GLIDE_LEGACY);
        assert(pkx_glide_copy(&b,data,dst+1,n+1)==PKX_GLIDE_LEGACY);
        assert(pkx_glide_copy(&b,dst+1,dst+1,n)==PKX_GLIDE_BAD);
        fault=data+n-1;
        assert(pkx_glide_copy(&b,data,dst+1,n)==PKX_GLIDE_BAD);
        assert(!b.mirror && !b.mirror_hashed);
        fault=NULL;
        dst[0]=dst[n+1]=37;
        assert(pkx_glide_copy(&b,data,dst+1,n)==PKX_GLIDE_READY);
        assert(dst[0]==37 && dst[n+1]==37 && !memcmp(data,dst+1,n));
        assert(pkx_glide_copy(&b,data,dst+1,n)==PKX_GLIDE_LEGACY);
        uint64_t stamp=0;
        assert(pkx_sliced_read(data,n,&stamp,NULL) && stamp==b.mirror_hash);
        pkx_owner_observe(&b.pkx_owner,true);
        pkx_owner_attach(&b.pkx_owner);
        for (unsigned i=0;i<12;i++) {
            struct pkx_mirror_state s={0};
            struct rwa_buffer src=b;
            struct rwa_buffer_texture view={.source=&src,.hashed=true};
            if (i==1) view.written=true;
            if (i==2) view.unlinked=true;
            if (i==3) view.hashed=false;
            if (i==4) view.source=&b;
            if (i==5) pkx_owner_attach(&src.pkx_owner);
            if (i==6) src.mirror_hash++;
            if (i==7) src.encodings=&view;
            if (i==8) src.listed=true;
            if (i==9) src.map=NULL;
            if (i==10) src.mirror_hashed=false;
            assert(pkx_glide_prime(&s,&src,&view,i!=11,stamp)==(i==0));
            assert(pkx_mirror_matches(&s,false,true,true,stamp)==(i==0));
            assert(!pkx_mirror_matches(&s,false,true,true,stamp^1));
            assert(!pkx_mirror_matches(&s,true,true,true,stamp));
            assert(!pkx_mirror_matches(&s,false,true,false,stamp));
            pkx_mirror_expose(&s);
            assert(!pkx_mirror_matches(&s,false,true,true,stamp));
        }
    }
    puts("PASS initial transfer, partial failure, first refresh, modified bytes, writeback and exposure");
}
struct texture { void *res; };
struct backing { struct rwa_buffer *source; bool written,readable; };
struct rwa_btex_pin { struct backing *b; struct texture *tex; struct rwa_buffer *src; };
static struct rwa_btex_pin pins[513];
static struct backing backing[513];
static struct rwa_buffer buf[513];
static struct texture images[513];
static uint64_t stats0[25];
static unsigned mutate;
#define pkx_record(b) (b)
static bool buffer_mirror_pull(struct rwa_buffer *b)
{
    ++b->pulls;
    return false;
}
static void *work;
static void *run(void *lane)
{
    pkx_slice_worker(work,(uintptr_t)lane);
    return NULL;
}
static void dispatch_apply_f(unsigned n,int queue,void *ctx,void (*fn)(void *,size_t))
{
    assert(n==4 && !queue && fn==pkx_slice_worker);
    work=ctx;
    pthread_t t[4];
    for (uintptr_t i=0;i<lanes;i++) assert(!pthread_create(t+i,NULL,run,(void *)i));
    for (unsigned i=0;i<lanes;i++) assert(!pthread_join(t[i],NULL));
    switch (mutate) {
        case 1: buf[0].pkx_owner=PKX_SHARED; break;
        case 2: buf[0].mirror=data+1; break;
        case 3: buf[0].size--; break;
        case 4: buf[0].mirror_hash++; break;
        case 5: backing[0].written=true; break;
        case 6: buf[0].pkx_retained=true; break;
        case 7: buf[0].map=NULL; break;
        case 8: buf[0].mirror_hashed=false; break;
        case 9: pins[0].src=buf+1; break;
    }
}
static void pull(unsigned n,uint64_t *stats,const struct pkx_bindings *set)
{
    memset(stats0,0,sizeof stats0);
    memset(counts,0,sizeof counts);
#include "pull.inc"
    if (collect)
        for (unsigned i=0;i<jobs.n;i++) assert(!jobs.job[i].from);
}
static void prepare(unsigned n,char *base,size_t size)
{
    uint64_t stamp;
    assert(pkx_sliced_read(base,size,&stamp,NULL));
    for (unsigned i=0;i<n;i++) {
        buf[i]=(struct rwa_buffer){PKX_SOLE,false,true,base,data,size,stamp,0,NULL,false};
        backing[i]=(struct backing){buf+i,false,false};
        pins[i]=(struct rwa_btex_pin){backing+i,images+i,buf+i};
    }
}
static void small(void)
{
    char out[32772];
    uint64_t h;
    for (unsigned n=0;n<=32769;n++) {
        counts[2]=0;
        memset(out,0x4f,n+2);
        assert(pkx_sliced_read(data+1,n,&h,out+1));
        assert(h==XXH3_64bits(data+1,n) && !memcmp(data+1,out+1,n));
        assert(out[0]==0x4f && out[n+1]==0x4f && counts[2]==(n && n<=32768));
    }
    retry=true;
    assert(pkx_sliced_read(data,32768,&h,out));
    assert(!counts[2] && !memcmp(data,out,32768) && h==XXH3_64bits(data,32768));
    h=17; fault=data+32767;
    assert(!pkx_sliced_read(data,32768,&h,NULL) && h==17 && !counts[2]);
    retry=false; fault=NULL;
    puts("PASS 0..32769 bytes, short reads, page retry and failed tail");
}
int main(void)
{
    for (size_t i=0;i<sizeof data;i++) data[i]=(char)(i*103u^(i>>10));
    small();
    initial_transfer();
    prepare(1,data,2*MiB-1);
    pull(1,stats0,NULL);
    assert(!counts[1] && buf[0].pulls==1);
    prepare(1,data,32*MiB+1);
    pull(1,stats0,NULL);
    assert(!counts[1] && buf[0].pulls==1);
    for (lanes=1;lanes<=4;lanes++) {
        prepare(1,data,2*MiB);
        pull(1,stats0,NULL);
        assert(counts[1]==2*MiB && counts[3]==2*MiB && stats0[16]==64 && backing[0].readable);
        prepare(2,data,MiB);
        pull(2,stats0,NULL);
        assert(counts[0]==MiB && counts[3]==2*MiB && stats0[16]==32 && stats0[23]==1);
        assert(backing[0].readable && backing[1].readable);
        prepare(4,data,MiB/2);
        pull(4,stats0,NULL);
        assert(counts[0]==3*MiB/2 && stats0[16]==16 && !stats0[23]);
        for (unsigned i=0;i<4;i++) assert(backing[i].readable);
    }
    lanes=4;
    prepare(4,data,2*MiB);
    buf[1].mirror_hash^=1024;
    buf[2].size-=1024;
    buf[3].mirror=data+1;
    pull(4,stats0,NULL);
    assert(!counts[0] && stats0[16]==256 && backing[0].readable);
    for (unsigned i=1;i<4;i++) assert(buf[i].pulls==1);
    prepare(3,data,2*MiB);
    struct pkx_bindings live={0};
    assert(pkx_add(&live,buf+2));
    pull(3,stats0,&live);
    assert(counts[1]==2*MiB && backing[2].readable && !backing[0].readable && !backing[1].readable);
    for (mutate=1;mutate<=9;mutate++) {
        prepare(2,data,MiB);
        pull(2,stats0,NULL);
        assert(buf[0].pulls==1 && !backing[0].readable && backing[1].readable);
    }
    mutate=0;
    prepare(2,data,MiB);
    fault=data+MiB-1;
    pull(2,stats0,NULL);
    assert(!counts[0] && stats0[19] && buf[0].pulls==1 && buf[1].pulls==1);
    fault=NULL;
    prepare(2,data,MiB);
    data[MiB-1]^=1;
    pull(2,stats0,NULL);
    assert(buf[0].pulls==1 && buf[1].pulls==1);
    data[MiB-1]^=1;
    lanes=0;
    pull(2,stats0,NULL);
    assert(!counts[0] && buf[0].pulls==2 && buf[1].pulls==2);
    lanes=4;
    prepare(17,data,32*MiB);
    for (unsigned i=0;i<17;i++) buf[i].mirror_hash+=1024u*i;
    pull(17,stats0,NULL);
    assert(stats0[24]==1 && !counts[3] && !stats0[16]);
    for (unsigned i=0;i<17;i++) assert(buf[i].pulls==1);
    prepare(513,data,4096);
    pull(512,stats0,NULL);
    assert(counts[0]==511*4096 && stats0[16]==1 && counts[2]==1 && !stats0[23]);
    for (unsigned i=0;i<512;i++) {
        buf[i].mirror=data+4096*i;
        buf[i].mirror_hash=XXH3_64bits(buf[i].mirror,4096);
        backing[i].readable=false;
    }
    pull(512,stats0,NULL);
    assert(!counts[0] && stats0[16]==512 && counts[2]==512 && !stats0[23]);
    for (unsigned i=0;i<512;i++) assert(backing[i].readable);
    pull(513,stats0,NULL);
    assert(!counts[3] && buf[512].pulls==1);
    pull(2,NULL,NULL);
    assert(!counts[3] && buf[0].pulls==2);
    puts("PASS 1-4 lanes, exact aliases, distinct keys, binding filter, ownership rechecks, faults and limits");
}
