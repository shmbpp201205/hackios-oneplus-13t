/* This code runs only for a newly allocated, unpublished fallback buffer.
 * The driver imports real shared allocations through the original API.
 * A failed protected read cannot publish either the map or its stamp. */
#pragma once
enum { PKX_GLIDE_BAD=-1, PKX_GLIDE_LEGACY=0, PKX_GLIDE_READY=1 };
static inline int
pkx_glide_copy(struct rwa_buffer *b, void *bytes, void *map, size_t length)
{
    if (!b || !bytes || !map || !length || b->map!=map || b->size!=length ||
        b->mirror || b->mirror_hashed || b->pkx_owner!=PKX_UNKNOWN ||
        b->encodings || b->listed || b->pkx_retained)
        return PKX_GLIDE_LEGACY;
    uintptr_t src=(uintptr_t)bytes,dst=(uintptr_t)map;
    if (src>UINTPTR_MAX-length || dst>UINTPTR_MAX-length ||
        (src<dst+length && dst<src+length))
        return PKX_GLIDE_BAD;
    uint64_t stamp;
    if (!mirror_read(bytes,length,&stamp,map)) return PKX_GLIDE_BAD;
    b->mirror=bytes;
    b->mirror_hash=stamp;
    b->mirror_hashed=true;
    return PKX_GLIDE_READY;
}

/* Only prime the very first successful transfer. Commit still compares
 * every caller byte. Subsequent exposure is checked again by refresh. */
static inline bool
pkx_glide_prime(struct pkx_mirror_state *state,struct rwa_buffer *src,
                struct rwa_buffer_texture *backing,bool pulled,uint64_t stamp)
{
    if (!src || !backing || !pulled || backing->source!=src || !src->map ||
        !src->mirror || !src->mirror_hashed || src->mirror_hash!=stamp ||
        src->pkx_owner!=PKX_SOLE || backing->unlinked || backing->written ||
        !backing->hashed)
        return false;
    /* The argument encoder has a separate lock from the context lock.
     * The buffer might already be visible to a second Metal thread. */
    {
        RWA_ARGBUF_LOCKED;
        if (src->encodings || src->listed) return false;
    }
    state->private_copy=true;
    pkx_mirror_after(state,false,true,true,stamp);
    return true;
}
