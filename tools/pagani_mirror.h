/* Only for rw_surface_through_copy's private staging buffers. A texture
 * alias can be read as long as it tracks the current IOSurface generation.
 * Normal MTLBuffer textures always use the complete synchronization path. */
#pragma once
#include <stdint.h>
#include <stdbool.h>

struct pkx_mirror_state {
    uint64_t stamp;
    bool private_copy, valid;
};
static inline void pkx_mirror_expose(struct pkx_mirror_state *s)
{
    s->private_copy=false;
    s->valid=false;
}
static inline bool pkx_mirror_matches(const struct pkx_mirror_state *s,bool pending,
                                     bool uploaded,bool readable,uint64_t stamp)
{
    return s->private_copy && s->valid && !pending && uploaded && readable && s->stamp==stamp;
}
static inline void pkx_mirror_after(struct pkx_mirror_state *s,bool pending,bool uploaded,
                                   bool readable,uint64_t stamp)
{
    s->valid=s->private_copy && !pending && uploaded && readable;
    s->stamp=stamp;
}
