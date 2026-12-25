/* One very large, read-only texture can outlast the other readers.
 * Split its comparisons, never the upload. All Mach reads still use the
 * 32 KiB scratch area of one lane. This fingerprint lives only in the
 * current AIR driver instance. It never goes in a cache file or a BO.
 */
#pragma once
enum { PKX_SLICE_BYTES=512*1024, PKX_PART_LIMIT=64, PKX_SLICE_LIMIT=1024 };
static inline unsigned pkx_parts(size_t size)
{
    if (size<2u*PKX_SLICE_BYTES || size>(size_t)PKX_PART_LIMIT*PKX_SLICE_BYTES)
        return 1;
    return (unsigned)((size+PKX_SLICE_BYTES-1)/PKX_SLICE_BYTES);
}
/* Hash all bytes, including any short last piece, in address order.
 * A single part is always the ordinary streaming XXH3 value. */
static inline uint64_t pkx_combine(const uint64_t *hashes,unsigned count,size_t size)
{
    if (count==1) return hashes[0];
    return XXH3_64bits_withSeed(hashes,count*sizeof(*hashes),(uint64_t)size);
}
static inline bool pkx_sliced_read(const char *from,size_t size,uint64_t *stamp,char *into)
{
    unsigned n=pkx_parts(size);
    if (n==1) return pkx_read_mirror(from,size,stamp,into);
    if (!from || !stamp || (uintptr_t)from>UINTPTR_MAX-size ||
        (into && (uintptr_t)into>UINTPTR_MAX-size)) return false;
    uint64_t hashes[PKX_PART_LIMIT];
    for (unsigned i=0;i<n;i++) {
        size_t off=(size_t)i*PKX_SLICE_BYTES;
        size_t len=i+1<n ? PKX_SLICE_BYTES : size-off;
        if (!pkx_read_mirror(from+off,len,&hashes[i],into ? into+off : NULL)) return false;
    }
    *stamp=pkx_combine(hashes,n,size);
    return true;
}
struct pkx_piece {
    unsigned job,offset,length;
    bool read;
};
struct pkx_split {
    struct pkx_batch *batch;
    unsigned first[PKX_JOB_LIMIT],count;
    struct pkx_piece piece[PKX_SLICE_LIMIT];
    uint64_t hash[PKX_SLICE_LIMIT];
};
/* Build the complete work list before dispatching any lane. Overflow
 * delegates the entire batch to ordinary serial refresh. */
static inline bool pkx_prepare_parts(struct pkx_split *s,struct pkx_batch *b)
{
    s->count=0;
    s->batch=NULL;
    if (!b->n || b->n>PKX_JOB_LIMIT || b->next) return false;
    for (unsigned k=0;k<b->n;k++) {
        unsigned j=b->order[k];
        struct pkx_job *job=&b->job[j];
        unsigned n=pkx_parts(job->size);
        if (n>PKX_SLICE_LIMIT-s->count) return false;
        s->first[j]=s->count;
        for (unsigned i=0;i<n;i++) {
            unsigned off=i*PKX_SLICE_BYTES;
            unsigned len=i+1<n ? PKX_SLICE_BYTES : (unsigned)job->size-off;
            s->piece[s->count++]=(struct pkx_piece){j,off,len,false};
        }
    }
    s->batch=b;
    return true;
}
static void pkx_slice_worker(void *ctx,size_t lane)
{
    struct pkx_split *s=ctx;
    struct pkx_batch *b=s->batch;
    if (lane>=PKX_LANES || !b) return;
    if (s->count==b->n) {
        pkx_batch_worker(b,lane);
        return;
    }
    for (;;) {
        unsigned at=__atomic_fetch_add(&b->next,1u,__ATOMIC_RELAXED);
        if (at>=s->count) return;
        struct pkx_piece *p=&s->piece[at];
        const struct pkx_job *job=&b->job[p->job];
        p->read=pkx_read_checked(&b->reader[lane],job->from+p->offset,
                                 p->length,&s->hash[at],NULL);
    }
}
/* Only the serial owner of the AIR lock runs this, after dispatch_apply.
 * Failed or absent parts may never validate even an all-zero buffer. */
static inline uint64_t pkx_finish_parts(struct pkx_split *s)
{
    struct pkx_batch *b=s->batch;
    if (!b) return 0;
    s->batch=NULL;
    uint64_t bytes=0;
    if (s->count==b->n) return 0;
    for (unsigned j=0;j<b->n;j++) {
        struct pkx_job *job=&b->job[j];
        unsigned start=s->first[j],n=pkx_parts(job->size);
        bool ok=true;
        for (unsigned i=0;i<n;i++)
            if (!s->piece[start+i].read) ok=false;
        job->same=ok && pkx_combine(s->hash+start,n,job->size)==job->previous;
        if (n>1 && job->same) bytes+=job->size;
    }
    return bytes;
}
