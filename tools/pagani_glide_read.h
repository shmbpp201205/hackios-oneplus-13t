/* The map exists for one protected comparison pass under the AIR lock.
 * Slots index the original job array. The results, pins and uploads
 * remain in original pin order even when two comparisons share pieces. */
#pragma once
struct pkx_glide_index {
    uint16_t slot[1024];
};

static inline unsigned
pkx_glide_first(struct pkx_glide_index *index,const struct pkx_batch *b,unsigned j)
{
    const struct pkx_job *job=&b->job[j];
    uintptr_t p=(uintptr_t)job->from;
    unsigned at=(unsigned)((p>>4)^(p>>16)^(p>>29)^job->size^job->previous)&1023u;
    for (unsigned n=0;n<1024;n++,at=(at+1u)&1023u) {
        unsigned ix=index->slot[at];
        if (!ix) {
            index->slot[at]=(uint16_t)(j+1u);
            return j;
        }
        const struct pkx_job *other=&b->job[ix-1u];
        if (other->from==job->from && other->size==job->size &&
            other->previous==job->previous) return ix-1u;
    }
    return j;
}

static inline bool pkx_glide_parallel(const struct pkx_batch *b)
{
    return b->bytes>=2u*1024u*1024u &&
           (b->n>=2 || (b->n==1 && pkx_parts(b->job[0].size)>1));
}
