/* Private encoder uploads only. Every cached handle owns one reference.
 * The caller serializes access per device. No ObjC calls under that lock. */
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define PKX_INLINE_CAP 64u
#define PKX_INLINE_LIMIT 4096u
struct pkx_upload {
    void *object;
    unsigned length;
};
struct pkx_idle_uploads {
    struct pkx_upload entry[PKX_INLINE_CAP];
    unsigned count;
};
struct pkx_command_uploads {
    struct pkx_upload items[PKX_INLINE_CAP];
    unsigned count,hits;
    bool retired;
};

static inline bool pkx_can_upload(const struct pkx_command_uploads *u,
                                  const void *bytes,size_t length)
{
    return bytes && length && length<=PKX_INLINE_LIMIT && (!u || u->count<PKX_INLINE_CAP);
}

static inline void *pkx_upload_take(struct pkx_idle_uploads *p,unsigned length)
{
    for (unsigned i=p->count;i;i--) {
        if (p->entry[i-1].length!=length) continue;
        void *object=p->entry[i-1].object;
        p->entry[i-1]=p->entry[--p->count];
        return object;
    }
    return NULL;
}

/* Move the eligible tail. The caller still owns all entries below u->count. */
static inline void pkx_upload_return(struct pkx_idle_uploads *p,struct pkx_command_uploads *u)
{
    if (!u->retired) return;
    while (u->count && p->count<PKX_INLINE_CAP)
        p->entry[p->count++]=u->items[--u->count];
}

static inline bool pkx_upload_retired(bool hasFence,bool waitFailed,bool failed,bool error)
{
    return hasFence && !waitFailed && !failed && !error;
}

/* A split dispatch or imageblock may refer to extra implicit storage. */
static inline bool pkx_plain_dispatch(bool compute,bool split,unsigned w,unsigned h)
{
    return compute && !split && !w && !h;
}
