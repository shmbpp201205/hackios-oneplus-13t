/* One dependency lane per Metal command queue. Publication and admission
 * share the driver's commit lock. A worker can retire without that lock.
 * The retained command buffer keeps its queue (and this storage) alive. */
#pragma once
#include <stdbool.h>
#include <string.h>

struct pkx_flow_lane {
    dispatch_queue_t worker;
    unsigned pending;
};

static inline bool pkx_flow_defer(const struct pkx_flow_lane *lane, bool unsignaled)
{
    return unsignaled || __atomic_load_n(&lane->pending, __ATOMIC_ACQUIRE) != 0;
}

static inline void pkx_flow_push(struct pkx_flow_lane *lane)
{
    __atomic_add_fetch(&lane->pending, 1, __ATOMIC_ACQ_REL);
}

static inline void pkx_flow_pop(struct pkx_flow_lane *lane)
{
    __atomic_sub_fetch(&lane->pending, 1, __ATOMIC_ACQ_REL);
}

/* The shared state of an exposed AIR mirror is irreversible. Mark only
 * after the call returns. Concurrent first users may repeat that call,
 * but none may see the resource before AIR has seen the exposure. */
static inline void pkx_flow_expose(unsigned char *shared, struct rwa_buffer *resource,
                                   void (*expose)(struct rwa_buffer *, unsigned))
{
    if (resource && expose && !__atomic_load_n(shared, __ATOMIC_ACQUIRE)) {
        expose(resource, 0);
        __atomic_store_n(shared, 1, __ATOMIC_RELEASE);
    }
}

static inline bool pkx_flow_preview(const char *name)
{
    return name && (!strcmp(name, "CollectionsPoster") ||
                    !strcmp(name, "MercuryPosterExtension") ||
                    !strcmp(name, "PosterBoard"));
}

static inline bool pkx_flow_resources(const char *name)
{
    return pkx_flow_preview(name) || (name && (!strcmp(name, "Preferences") ||
            !strcmp(name, "SpringBoard") || !strcmp(name, "iconservicesagent")));
}

/* This value only classifies the immutable pipeline name for frame
 * accounting. No selection of render pipelines depends on it. */
static inline unsigned pkx_flow_kind(const char *name)
{
    if (!name) return 0;
    if (!strncmp(name,"glass_background_",17) || !strcmp(name,"glassBackground_v1")) return 1;
    if (!strncmp(name,"glass_foreground_",17) || !strcmp(name,"glassForeground_v1")) return 2;
    if (!strncmp(name,"narrow_blur_",12)) return 3;
    if (!strncmp(name,"variable_blur_",14)) return 4;
    if (!strncmp(name,"downsample",10)) return 5;
    if (!strncmp(name,"upsample",8)) return 6;
    if (!strncmp(name,"inplace_copy_",13)) return 7;
    return 0;
}
