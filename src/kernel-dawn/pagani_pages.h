/* Immutable 4 KiB blocks only. A contended slot is a miss, never spin or
 * wait for I/O. The caller overwrites the full destination on a miss. */
#define PKX_PAGE_SLOTS 2048u
#define PKX_PAGE_BYTES 4096u
struct pkx_pages {
    uint8_t *data;
#ifdef PKX_RELAY
    unsigned ahead_hits;
    struct { uint64_t tag; unsigned busy, ahead; } slot[PKX_PAGE_SLOTS];
#else
    struct { uint64_t tag; unsigned busy; } slot[PKX_PAGE_SLOTS];
#endif
};
static int pkx_pages_transfer(struct pkx_pages *p, uint64_t first, unsigned count,
                              uint8_t *dst, int fill)
{
    if (!p->data || !count || count>16 || first>UINT64_MAX-count) return 0;
#ifdef PKX_RELAY
    unsigned ahead=0;
#endif
    for (unsigned i=0;i<count;i++) {
        uint64_t block=first+i;
        unsigned k=(block^(block>>11))&(PKX_PAGE_SLOTS-1);
        if (__atomic_exchange_n(&p->slot[k].busy,1,__ATOMIC_ACQUIRE)) {
            if (fill) continue;
            return 0;
        }
        uint8_t *buf=p->data+k*PKX_PAGE_BYTES;
        int match=p->slot[k].tag==block+1;
        if (fill && !match) {
            memcpy(buf,dst+i*PKX_PAGE_BYTES,PKX_PAGE_BYTES);
            p->slot[k].tag=block+1;
#ifdef PKX_RELAY
            p->slot[k].ahead=(fill==2);
#endif
        } else if (!fill && match) {
            memcpy(dst+i*PKX_PAGE_BYTES,buf,PKX_PAGE_BYTES);
#ifdef PKX_RELAY
            ahead |= p->slot[k].ahead;
#endif
        }
        __atomic_store_n(&p->slot[k].busy,0,__ATOMIC_RELEASE);
        if (!fill && !match) return 0;
    }
#ifdef PKX_RELAY
    /* Count complete cache hits using at least one read-ahead block.
     * A partial hit before a miss must never count as a fulfilled request. */
    if (ahead) __atomic_fetch_add(&p->ahead_hits,1,__ATOMIC_RELAXED);
#endif
    return 1;
}
