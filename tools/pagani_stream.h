/* Called under the AIR context lock. Only the kernel may read a client's
 * pointer. The owner can unmap a no-copy image at any time. */
#pragma once
#define XXH_INLINE_ALL
#include "util/xxhash.h"
#ifndef PKX_MIRROR_CHUNK
#define PKX_MIRROR_CHUNK (128u*1024u)
#endif
#define PKX_MIRROR_PAGE (16u*1024u)
/* One scratch area and private counters per reader. The default reader
 * belongs to the submitter under the AIR context lock. */
struct pkx_reader {
    unsigned char storage[PKX_MIRROR_CHUNK+64] __attribute__((aligned(16384)));
    uint64_t calls,ticks,retry,fail;
};
static struct pkx_reader pkx_main_reader;
static inline bool
pkx_read_checked(struct pkx_reader *reader,const char *from,size_t size,uint64_t *stamp,char *into)
{
    /* Normal cacheable RAM. Avoid replacing this mapping by an aligned
     * virtual copy when the caller's image starts on a page boundary. */
    unsigned char *block=reader->storage+64;
    XXH3_state_t state;
    XXH3_INITSTATE(&state);
    if (!from || !stamp || XXH3_64bits_reset(&state)!=XXH_OK) return false;
    size_t limit=PKX_MIRROR_CHUNK;
    for (size_t off=0;off<size;) {
        vm_size_t n=size-off<limit?size-off:limit;
        vm_size_t got=0;
#ifdef PKX_READ_TIMES
        uint64_t before=mach_absolute_time();
#endif
        int rc=vm_read_overwrite(mach_task_self(),(vm_address_t)(uintptr_t)(from+off),n,
                (vm_address_t)(uintptr_t)block,&got);
#ifdef PKX_READ_TIMES
        ++reader->calls;
        reader->ticks+=mach_absolute_time()-before;
#endif
        if (rc!=KERN_SUCCESS || got!=n) {
            if (n<=PKX_MIRROR_PAGE) {
#ifdef PKX_READ_TIMES
                ++reader->fail;
#endif
                return false;
            }
#ifdef PKX_READ_TIMES
            ++reader->retry;
#endif
            limit=PKX_MIRROR_PAGE;
            continue;
        }
        if (XXH3_64bits_update(&state,block,n)!=XXH_OK) return false;
        if (into) memcpy(into+off,block,n);
        off+=n;
    }
    *stamp=XXH3_64bits_digest(&state);
    return true;
}
static inline bool
pkx_read_mirror(const char *from,size_t size,uint64_t *stamp,char *into)
{
    return pkx_read_checked(&pkx_main_reader,from,size,stamp,into);
}
#undef PKX_MIRROR_PAGE
#undef PKX_MIRROR_CHUNK
