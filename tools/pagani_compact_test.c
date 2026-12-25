/* Compare the short path to an ordered, full-width binding replay. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <assert.h>
#include <stdint.h>
#include <stdbool.h>
#define PIPE_MAX_CONSTANT_BUFFERS 16
#define say snprintf
typedef enum { MESA_SHADER_VERTEX, MESA_SHADER_FRAGMENT, MESA_SHADER_COMPUTE } mesa_shader_stage;
enum { AIR_RESOURCE_CONSTANT_BUFFER, AIR_RESOURCE_TEXTURE, AIR_RESOURCE_SAMPLER,
       AIR_RESOURCE_IMAGE, AIR_RESOURCE_DEVICE_BUFFER };
struct air_resource { unsigned kind,index,slot,argbuf_set;bool unused,const_win,inline_sampler; };
struct air_shader_info { unsigned num_resources; struct air_resource resources[10]; };
struct pipe_sampler_view { unsigned id; };
struct rwa_texture { bool chroma; struct pipe_sampler_view *view; };
struct rwa_buffer { size_t size; unsigned *res; };
struct rwa_sampler { bool cubic;unsigned *cso,*cso_compare; };
struct rwa_bindings {
    unsigned buffer_count,texture_count,sampler_count;
    struct rwa_buffer *buffers[16];
    struct rwa_texture *textures[16];
    struct rwa_sampler *samplers[16];
};
struct pipe_constant_buffer {unsigned *buffer; unsigned buffer_offset,buffer_size;};
struct pipe_context {
    void (*set_constant_buffer)(struct pipe_context *,mesa_shader_stage,unsigned,struct pipe_constant_buffer *);
};
struct rwa_device { struct pipe_context *pipe; bool software; unsigned ubo_offset_align; };
static const char *rwa_device_name(struct rwa_device *dev) { (void)dev;return "A830"; }
static struct trace {
    unsigned count,ops[64][5];
    char error[80];
} trace;
static unsigned default_id=51,fail,fail_at;
static void note(unsigned op,unsigned stage,unsigned x,unsigned y,unsigned z)
{
    unsigned i=trace.count++;
    assert(i<64);
    unsigned a[]={op,stage,x,y,z};
    memcpy(trace.ops[i],a,sizeof a);
}
static void upload(struct pipe_context *pipe,mesa_shader_stage stage,unsigned slot,
                   struct pipe_constant_buffer *cb)
{
    assert(pipe && slot<16 && cb->buffer);
    note(16+slot,stage,*cb->buffer,cb->buffer_offset,cb->buffer_size);
}
static bool texture_ensure_sampler_view(struct rwa_device *d,struct pipe_context *p,
                                       struct rwa_texture *t,unsigned n,char *why,size_t size)
{
    assert(d && p && t->view);
    note(2,0,n,t->view->id,0);
    if (fail==1 && n==fail_at) {
        snprintf(why,size,"texture error %u",n);
        return false;
    }
    return true;
}
static void *default_sampler(struct rwa_device *d)
{
    assert(d);
    note(3,0,0,0,0);
    return fail==2 ? NULL : &default_id;
}
static void state_views(struct rwa_device *d,mesa_shader_stage stage,unsigned count,struct pipe_sampler_view **v)
{
    assert(d);
    note(4,stage,count,0,0);
    for (unsigned i=0;i<count;i++) note(5,stage,i,v[i]?v[i]->id:0,0);
}
static void state_samplers(struct rwa_device *d,mesa_shader_stage stage,unsigned count,void **s)
{
    assert(d);
    note(6,stage,count,0,0);
    for (unsigned i=0;i<count;i++) note(7,stage,i,s[i]?*(unsigned *)s[i]:0,0);
}
#include "pagani_compact.h"

static int reference(struct rwa_device *d,mesa_shader_stage stage,const struct air_shader_info *info,
                     const struct rwa_bindings *b,const bool *cmp,const size_t *offset)
{
    struct pipe_sampler_view *views[32]={0};
    void *samplers[32]={0};
    unsigned vn=0,sn=0;
    for (unsigned i=0;i<info->num_resources;i++) {
        const struct air_resource *r=&info->resources[i];
        if (r->unused) continue;
        unsigned j=r->index;
        switch (r->kind) {
        case AIR_RESOURCE_CONSTANT_BUFFER: {
            struct pipe_constant_buffer cb={b->buffers[j]->res,(unsigned)offset[i],
                                            (unsigned)(b->buffers[j]->size-offset[i])};
            upload(d->pipe,stage,r->slot,&cb);
            break;
        }
        case AIR_RESOURCE_TEXTURE:
            if (!texture_ensure_sampler_view(d,d->pipe,b->textures[j],j,trace.error,sizeof trace.error))
                return -1;
            views[j]=b->textures[j]->view;
            if (j+1>vn) vn=j+1;
            break;
        case AIR_RESOURCE_SAMPLER:
            samplers[j]=cmp && cmp[j] ? b->samplers[j]->cso_compare : b->samplers[j]->cso;
            if (j+1>sn) sn=j+1;
            break;
        default: abort();
        }
    }
    for (unsigned i=0;i<vn;i++) if (!samplers[i]) {
        samplers[i]=default_sampler(d);
        if (!samplers[i]) {
            strcpy(trace.error,"A830 would not make a sampler at all");
            return -1;
        }
        if (sn<i+1) sn=i+1;
    }
    state_views(d,stage,vn,views);
    state_samplers(d,stage,sn,samplers);
    return 1;
}
static uint32_t state=0x13c012;
static unsigned rnd(void) { state^=state<<13;state^=state>>17;state^=state<<5;return state; }
int main(void)
{
    unsigned good=0,rejected=0,errors=0;
    struct pipe_context pipe={upload};
    for (unsigned t=0;t<200000;t++) {
        struct rwa_device d={&pipe,rnd()%17==0,rnd()%16?64:32};
        mesa_shader_stage stage=(rnd()%27==0)?MESA_SHADER_COMPUTE:(mesa_shader_stage)(t%2);
        struct air_shader_info info={.num_resources=rnd()%11};
        struct rwa_bindings b={.buffer_count=8,.texture_count=8,.sampler_count=8};
        struct rwa_sampler sampler[8];struct rwa_texture tex[8];
        struct pipe_sampler_view view[8];struct rwa_buffer buf[8];
        unsigned ids[16];bool cmp[8];size_t offsets[10];
        bool enabled=(rnd()%13!=0),folded=rnd()%17==0;
        bool reject=!enabled||folded||info.num_resources>8||stage==MESA_SHADER_COMPUTE||
                    d.software||d.ubo_offset_align!=64;
        struct pkx_short_stage s;
        pkx_stage_begin(&s,enabled,info.num_resources,folded);
        for (unsigned i=0;i<8;i++) {
            ids[i]=i+1;ids[i+8]=i+21;
            sampler[i]=(struct rwa_sampler){rnd()%7==0,&ids[i],&ids[i+8]};
            buf[i]=(struct rwa_buffer){rnd()%19 ? 8192 : UINT64_C(1)<<39,&ids[i]};
            view[i].id=i+42;
            tex[i]=(struct rwa_texture){rnd()%11==0,&view[i]};
            b.buffers[i]=(rnd()%31==0)?NULL:&buf[i];
            b.textures[i]=(rnd()%17==0)?NULL:&tex[i];
            b.samplers[i]=(rnd()%13==0)?NULL:&sampler[i];
            cmp[i]=rnd()&1;
        }
        fail=rnd()%7;fail_at=rnd()%4;
        for (unsigned i=0;i<info.num_resources;i++) {
            unsigned n=rnd()%6;
            struct air_resource *r=&info.resources[i];
            *r=(struct air_resource){rnd()%16==0?3+rnd()%2:rnd()%3,n,rnd()%17,
                                     rnd()%17?~0u:0u,rnd()%9==0,rnd()%19==0,rnd()%11==0};
            if (r->unused) continue;
            if (r->argbuf_set!=~0u) reject=true;
            pkx_stage_resource(&s,r);
            if (r->kind==AIR_RESOURCE_CONSTANT_BUFFER) {
                offsets[i]=(rnd()%518)*16+(rnd()%11==0);
                if (!b.buffers[n]||offsets[i]>=8192||r->slot>=16||r->const_win||
                    offsets[i]%16||buf[n].size>UINT32_MAX) reject=true;
                if (b.buffers[n]) pkx_stage_constant(&s,i,b.buffers[n],offsets[i]);
            } else if (r->kind==AIR_RESOURCE_TEXTURE) {
                if (!b.textures[n]||n>=4||tex[n].chroma) reject=true;
            } else if (r->kind==AIR_RESOURCE_SAMPLER) {
                if (!b.samplers[n]||n>=4||sampler[n].cubic||r->inline_sampler) reject=true;
            } else reject=true;
        }
        memset(&trace,0,sizeof trace);
        int result=pkx_short_bind(&d,stage,&info,&b,cmp,&s,trace.error,sizeof trace.error);
        if (reject) {
            assert(!result && !trace.count && !trace.error[0]);
            rejected++;
            continue;
        }
        assert(result!=0);
        struct trace a=trace;
        memset(&trace,0,sizeof trace);
        assert(reference(&d,stage,&info,&b,cmp,offsets)==result);
        assert(!memcmp(&trace,&a,sizeof trace));
        errors+=result<0;
        good+=result>0;
    }
    assert(errors>100 && rejected>50000 && good>10000);
    printf("PASS direct AIR binding order, views, sampler holes and offsets, %u bound, %u delegated, %u errors\n",
           good,rejected,errors);
}
