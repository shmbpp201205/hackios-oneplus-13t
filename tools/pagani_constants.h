/* PKX110 A830. Each active stage owns its upload bytes. They cannot be
 * shared across vertex/fragment, a recursive draw, or compute work.
 * All counter updates occur under AIR's existing process-wide lock. */
#pragma once
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

struct pkx_constants {
    void *bytes;
    _Alignas(16) unsigned char local[256];
};
struct pkx_constant_counts {
    uint64_t local,heap,closed,bytes,failed;
};
static inline void *pkx_constant_alloc(struct pkx_constants *c,size_t size,
                                       struct pkx_constant_counts *stats)
{
    if (!size || c->bytes) return NULL;
    if (size<=sizeof c->local) {
        memset(c->local,0,size);
        c->bytes=c->local;
        ++stats->local;
    } else {
        c->bytes=calloc(1,size);
        if (!c->bytes) {
            ++stats->failed;
            return NULL;
        }
        ++stats->heap;
    }
    stats->bytes+=size;
    return c->bytes;
}
static inline void pkx_constant_close(struct pkx_constants *c,struct pkx_constant_counts *stats)
{
    if (!c->bytes) return;
    if (c->bytes!=c->local) free(c->bytes);
    c->bytes=NULL;
    ++stats->closed;
}
