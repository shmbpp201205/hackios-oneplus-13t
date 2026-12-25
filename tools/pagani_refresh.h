/* The compositor retains its work until the commit fence. A binding table
 * belongs to one invocation and is never reused across commits or threads.
 * Only compare pointers, including storage behind a view. On any ambiguity
 * the caller runs the complete K90 refresh. */
#ifndef PKX_REFRESH_H
#define PKX_REFRESH_H
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
struct pkx_bindings { const void *slot[512]; };
static inline unsigned pkx_slot(const void *p)
{
    uintptr_t v=(uintptr_t)p;
    return ((v >> 4) ^ (v >> 13)) & 511;
}
static inline bool pkx_add(struct pkx_bindings *set, const void *p)
{
    if (!p) return false;
    unsigned at=pkx_slot(p);
    for (unsigned n=0; n<512; n++,at=(at+1)&511) {
        if (set->slot[at]==p) return true;
        if (!set->slot[at]) { set->slot[at]=p; return true; }
    }
    return false;
}
static inline bool pkx_contains(const struct pkx_bindings *set,const void *p)
{
    if (!set) return true;
    if (!p) return false;
    unsigned at=pkx_slot(p);
    for (unsigned n=0; n<512 && set->slot[at]; n++,at=(at+1)&511)
        if (set->slot[at]==p) return true;
    return false;
}
#endif
