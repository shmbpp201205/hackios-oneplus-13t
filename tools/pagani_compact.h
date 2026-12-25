/* Build from the current draw only. No cached object outlives the AIR
 * lock, the current bindings or their offsets. Never modify pipe state
 * until all resources have passed the narrow-path eligibility checks. */
#pragma once
#include <stdbool.h>
#include <stdint.h>
#define PKX_SHORT_SLOTS 4
#define PKX_SHORT_RESOURCES 8
struct pkx_short_stage {
    bool eligible;
    unsigned offsets[PKX_SHORT_RESOURCES];
};
static inline void pkx_stage_begin(struct pkx_short_stage *s, bool enabled,
                                    unsigned n, unsigned folded)
{
    s->eligible=enabled && n<=PKX_SHORT_RESOURCES && !folded;
}
static inline void pkx_stage_resource(struct pkx_short_stage *s,
                                      const struct air_resource *r)
{
    if (!s || !s->eligible) return;
    if (r->argbuf_set!=~0u) { s->eligible=false;return; }
    switch (r->kind) {
    case AIR_RESOURCE_CONSTANT_BUFFER:
        s->eligible=r->index<PIPE_MAX_CONSTANT_BUFFERS &&
                    r->slot<PIPE_MAX_CONSTANT_BUFFERS && !r->const_win;
        break;
    case AIR_RESOURCE_TEXTURE:
        s->eligible=r->index<PKX_SHORT_SLOTS;
        break;
    case AIR_RESOURCE_SAMPLER:
        s->eligible=r->index<PKX_SHORT_SLOTS && !r->inline_sampler;
        break;
    default:
        s->eligible=false;
    }
}
static inline void pkx_stage_constant(struct pkx_short_stage *s,unsigned i,
                                      const struct rwa_buffer *b,size_t offset)
{
    if (!s || !s->eligible) return;
    if (i>=PKX_SHORT_RESOURCES || !b || !b->res || offset>=b->size ||
        (offset&15) || offset>UINT32_MAX || b->size-offset>UINT32_MAX) {
        s->eligible=false;
        return;
    }
    s->offsets[i]=(unsigned)offset;
}

/* Called only after check_bindings succeeded for this same stage.
 * 0 delegates to the regular binder without any pipe writes.
 * 1 means bound. -1 is the real view or sampler error, never retried. */
static int pkx_short_bind(struct rwa_device *device,mesa_shader_stage stage,
                          const struct air_shader_info *info,const struct rwa_bindings *bindings,
                          const bool *compare,const struct pkx_short_stage *s,char *why,size_t size)
{
    if (!s->eligible || info->num_resources>PKX_SHORT_RESOURCES ||
        device->software || device->ubo_offset_align!=64 ||
        (stage!=MESA_SHADER_VERTEX && stage!=MESA_SHADER_FRAGMENT)) return 0;
    for (unsigned i=0;i<info->num_resources;i++) {
        const struct air_resource *r=&info->resources[i];
        if (r->unused) continue;
        unsigned n=r->index;
        switch (r->kind) {
        case AIR_RESOURCE_CONSTANT_BUFFER:
            if (n>=bindings->buffer_count || !bindings->buffers[n]) return 0;
            break;
        case AIR_RESOURCE_TEXTURE:
            if (n>=bindings->texture_count || !bindings->textures[n] ||
                bindings->textures[n]->chroma) return 0;
            break;
        case AIR_RESOURCE_SAMPLER:
            if (n>=bindings->sampler_count || !bindings->samplers[n] ||
                bindings->samplers[n]->cubic) return 0;
            break;
        default:
            return 0;
        }
    }
    struct pipe_sampler_view *views[PKX_SHORT_SLOTS]={0};
    void *samplers[PKX_SHORT_SLOTS]={0};
    unsigned nv=0, ns=0;
    struct pipe_context *pipe=device->pipe;
    for (unsigned i=0;i<info->num_resources;i++) {
        const struct air_resource *r=&info->resources[i];
        if (r->unused) continue;
        unsigned n=r->index;
        if (r->kind==AIR_RESOURCE_CONSTANT_BUFFER) {
            struct rwa_buffer *b=bindings->buffers[n];
            struct pipe_constant_buffer cb={
                .buffer=b->res,.buffer_offset=s->offsets[i],
                .buffer_size=(unsigned)(b->size-s->offsets[i])
            };
            pipe->set_constant_buffer(pipe,stage,r->slot,&cb);
        } else if (r->kind==AIR_RESOURCE_TEXTURE) {
            struct rwa_texture *t=bindings->textures[n];
            if (!texture_ensure_sampler_view(device,pipe,t,n,why,size)) return -1;
            views[n]=t->view;
            if (nv<=n) nv=n+1;
        } else {
            struct rwa_sampler *sm=bindings->samplers[n];
            samplers[n]=(compare && compare[n]) ? sm->cso_compare : sm->cso;
            if (ns<=n) ns=n+1;
        }
    }
    for (unsigned n=0;n<nv;n++) {
        if (samplers[n]) continue;
        samplers[n]=default_sampler(device);
        if (!samplers[n]) {
            say(why,size,"%s would not make a sampler at all",rwa_device_name(device));
            return -1;
        }
        if (ns<=n) ns=n+1;
    }
    /* Clearing old high slots is essential even for a constant-only stage. */
    state_views(device,stage,nv,views);
    state_samplers(device,stage,ns,samplers);
    return 1;
}
