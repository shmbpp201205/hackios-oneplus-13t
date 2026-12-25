/* Read-only DSU. All slots are serialized by ufs_lock. */
#define PKX_BLOCK 4096u
#define PKX_SLOTS 32u
#define PKX_SPAN 16u
#define PKX_STORAGE (PKX_BLOCK*PKX_SLOTS*PKX_SPAN)
struct pkx_read_cache {
    uint8_t *bytes;
    struct { uint64_t first; unsigned count; } slots[PKX_SLOTS];
    uint64_t ends[8];
    unsigned cursor, next, hits, extended;
};
static int pkx_small_read(struct pkx_read_cache *c, uint64_t blocks, uint64_t first,
    unsigned count, uint8_t *dst, int (*fetch)(uint64_t, unsigned, uint8_t *))
{
    if (!count || count>PKX_SPAN || first>=blocks || count>blocks-first) return EINVAL;
    unsigned more=0;
    for (unsigned i=0; i<8; ++i)
        if (first && c->ends[i]==first) more=count<8 ? count : 8;
    c->ends[c->cursor++ & 7u]=first+count;
    for (unsigned i=0; i<PKX_SLOTS; ++i) {
        if (c->slots[i].count>=count && first>=c->slots[i].first &&
            first-c->slots[i].first<=c->slots[i].count-count) {
            memcpy(dst,c->bytes+(i*PKX_SPAN+first-c->slots[i].first)*PKX_BLOCK,count*PKX_BLOCK);
            __atomic_fetch_add(&c->hits,1,__ATOMIC_RELAXED);
            return 0;
        }
    }
    if (more>PKX_SPAN-count || more>blocks-first-count) more=0;
    if (!more && count>4) return fetch(first,count,dst);
    unsigned slot=c->next++ % PKX_SLOTS;
    uint8_t *buf=c->bytes+slot*PKX_SPAN*PKX_BLOCK;
    c->slots[slot].count=0;
    int error=fetch(first,count+more,buf);
    if (error) return more ? fetch(first,count,dst) : error;
    c->slots[slot].first=first;
    c->slots[slot].count=count+more;
#ifdef PKX_RELAY
    /* This successful fetch belongs to the immutable system partition.
     * Offer only its extra blocks to readers before they take ufs_lock.
     * The caller publishes the requested prefix after releasing the lock. */
    if (more && pkx_pages.data) {
        pkx_pages_transfer(&pkx_pages,first+count,more,buf+count*PKX_BLOCK,2);
        /* The next request may now bypass this stream detector entirely. */
        c->ends[(c->cursor-1)&7u]=first+count+more;
    }
#endif
    if (more) __atomic_fetch_add(&c->extended,1,__ATOMIC_RELAXED);
    memcpy(dst,buf,count*PKX_BLOCK);
    return 0;
}
