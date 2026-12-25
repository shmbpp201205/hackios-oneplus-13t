/* Run the generated Freedreno setters with a single-threaded model of the
 * Gallium state they consume. See pagani_glide_draw_test.py. */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define in_dt
#define assert_dt
#define unlikely(x) (x)
#define MESA_SHADER_STAGES 6
enum { PIPE_BUFFER=1, FD_DIRTY_BLEND_COLOR=8, FD_DIRTY_FRAMEBUFFER=16,
       FD_DIRTY_VTXSTATE=512, FD_DIRTY_VTXBUF=1024 };
struct pipe_context { void *screen; };
struct pipe_resource { void *screen; unsigned target,width0; };
struct fd_resource_tracking { unsigned batch_mask; struct fd_batch *write_batch; };
struct fd_resource {
    struct pipe_resource base;
    void *bo;
    unsigned dirty;
    struct fd_resource_tracking *track;
};
struct pipe_blend_color { float color[4]; };
struct pipe_vertex_buffer {
    bool is_user_buffer;
    unsigned buffer_offset;
    union { struct pipe_resource *resource; const void *user; } buffer;
};
struct fd_vertexbuf_stateobj { struct pipe_vertex_buffer vb[4]; unsigned count,enabled_mask; };
struct fd_batch_subpass { unsigned num_draws; };
struct fd_batch {
    struct fd_context *ctx;
    unsigned idx,barrier,num_draws,cost;
    bool nondraw,flushed,needs_flush;
    int in_fence_fd;
    struct fd_batch_subpass *subpass;
};
struct fd_screen { unsigned gen; };
struct fd_context {
    struct pipe_context base;
    struct fd_screen *screen;
    void *tc,*last_fence;
    int in_fence_fd;
    struct fd_batch *batch,*batch_nondraw;
    struct { bool dirty; } last;
    unsigned dirty,dirty_resource,gen_dirty,flags,emit_depth;
    unsigned gen_dirty_map[32];
    unsigned dirty_shader[MESA_SHADER_STAGES],dirty_shader_resource[MESA_SHADER_STAGES];
    struct pipe_blend_color blend_color;
    struct { struct fd_vertexbuf_stateobj vertexbuf; } vtx;
};
static unsigned counters[4],copies;
void pkx_glide_draw_add(unsigned i) { assert(i<4); counters[i]++; }
static struct fd_context *fd_context(struct pipe_context *p) { return (struct fd_context *)p; }
static struct fd_resource *fd_resource(struct pipe_resource *p) { return (struct fd_resource *)p; }
static bool needs_dirty_resource(struct fd_context *ctx,struct pipe_resource *p,bool write)
{
    assert(!write && ctx->batch && ctx->batch->idx<31);
    return !(fd_resource(p)->track->batch_mask & (1u<<ctx->batch->idx));
}
static void fd_context_dirty(struct fd_context *c,unsigned bits) { c->dirty|=bits; }
static void fd_resource_set_usage(struct pipe_resource *p,unsigned bits)
{
    if (p) fd_resource(p)->dirty|=bits;
}
static void fd_dirty_resource(struct fd_context *c,struct pipe_resource *p,unsigned bits,bool write)
{
    if (p && needs_dirty_resource(c,p,write)) c->dirty_resource|=bits;
}
static void util_set_vertex_buffers_mask(struct pipe_vertex_buffer *dst,unsigned *mask,
                                         const struct pipe_vertex_buffer *src,unsigned count)
{
    copies++;
    assert(count<=4 && (!count || src));
    *mask=0;
    memset(dst,0,4*sizeof(*dst));
    for (unsigned i=0;i<count;i++) {
        dst[i]=src[i];
        if (src[i].buffer.resource) *mask|=1u<<i;
    }
}
static unsigned util_last_bit(unsigned mask) { return mask ? 32u-(unsigned)__builtin_clz(mask) : 0; }

static bool profile;
static unsigned checks,clocks,logs,prints;
static uint64_t fd_perf_checks_seen,fd_perf_checks_sum,fd_perf_checks_worst;
static void fd_batch_check_size(struct fd_batch *batch) { assert(batch); checks++; }
static uint64_t fd_perf_clock_us(void) { return ++clocks; }
static bool fd_perf_on(void) { return profile; }
static uint64_t draw_mark(void) { return profile; }
static int note(const char *fmt,...) { assert(fmt); prints++; return 0; }
static int flush(FILE *f) { assert(f==stdout); logs++; return 0; }
#define printf note
#define fflush flush
#include "glide_setters.inc"
#undef printf
#undef fflush

static void guards(struct fd_context *c,struct fd_batch *b,struct pipe_vertex_buffer vb)
{
    struct fd_resource *r=fd_resource(vb.buffer.resource);
    struct fd_vertexbuf_stateobj *so=&c->vtx.vertexbuf;
    assert(pkx_same_vertex_buffer(c,1,&vb) && pkx_same_blend_color(c,&c->blend_color));
#define MISS(field,changed,expr) do { __typeof__(field) old=(field); (field)=(changed); \
    assert(!(expr)); (field)=old; } while (0)
#define BOTH(field,changed) MISS(field,changed,pkx_same_vertex_buffer(c,1,&vb) || pkx_same_blend_color(c,&c->blend_color))
    BOTH(c->screen->gen,7); BOTH(c->screen->gen,9); BOTH(c->flags,1);
    BOTH(c->tc,c); BOTH(c->emit_depth,1); BOTH(c->last_fence,b);
    BOTH(c->batch_nondraw,b); BOTH(c->in_fence_fd,0); BOTH(c->last.dirty,true);
    BOTH(c->batch,NULL); BOTH(b->ctx,NULL); BOTH(b->flushed,true);
    BOTH(b->nondraw,true); BOTH(b->needs_flush,false); BOTH(b->barrier,1);
    BOTH(b->in_fence_fd,0); BOTH(b->num_draws,0); BOTH(b->subpass,NULL);
    BOTH(b->subpass->num_draws,0);
    BOTH(c->dirty,FD_DIRTY_FRAMEBUFFER); BOTH(c->dirty_resource,FD_DIRTY_FRAMEBUFFER);
    BOTH(c->dirty,FD_DIRTY_BLEND_COLOR); BOTH(c->dirty_resource,FD_DIRTY_BLEND_COLOR);
    BOTH(c->gen_dirty,64);
    MISS(c->gen_dirty_map[3],0,pkx_same_blend_color(c,&c->blend_color));
    c->dirty=1; c->gen_dirty=2; c->dirty_resource=1; c->dirty_shader[2]=1;
    assert(pkx_same_blend_color(c,&c->blend_color));
    c->dirty=c->gen_dirty=c->dirty_resource=c->dirty_shader[2]=0;
#define VBO(field,changed) MISS(field,changed,pkx_same_vertex_buffer(c,1,&vb))
    for (unsigned n=0;n<32;n++) {
        VBO(c->dirty,1u<<n); VBO(c->gen_dirty,1u<<n); VBO(c->dirty_resource,1u<<n);
    }
    for (unsigned n=0;n<MESA_SHADER_STAGES;n++) {
        VBO(c->dirty_shader[n],1); VBO(c->dirty_shader_resource[n],1);
    }
    assert(!pkx_same_vertex_buffer(c,1,NULL) && !pkx_same_vertex_buffer(c,0,&vb));
    assert(!pkx_same_vertex_buffer(c,2,&vb));
    VBO(so->count,2); VBO(so->enabled_mask,3); VBO(vb.is_user_buffer,true);
    VBO(so->vb[0].is_user_buffer,true); VBO(vb.buffer.resource,NULL);
    VBO(so->vb[0].buffer.resource,NULL); VBO(vb.buffer_offset,20);
    VBO(r->base.width0,vb.buffer_offset); VBO(r->base.target,2); VBO(r->base.screen,NULL);
    VBO(r->bo,NULL); VBO(r->dirty,0); VBO(r->track,NULL); VBO(r->track->write_batch,b);
    VBO(r->track->batch_mask,0); VBO(b->idx,31); VBO(b->idx,2);
#undef VBO
#undef BOTH
#undef MISS
}

int main(void)
{
    struct fd_screen screen={8};
    struct fd_batch_subpass sub={1};
    struct fd_batch b={.idx=1,.in_fence_fd=-1,.num_draws=1,.needs_flush=true,.subpass=&sub};
    struct fd_resource_tracking tracker={.batch_mask=2};
    struct fd_resource r={{&screen,PIPE_BUFFER,256},&tracker,0,&tracker},other=r;
    struct fd_context ctx={.base={&screen},.screen=&screen,.batch=&b,.in_fence_fd=-1,
                           .gen_dirty_map={[3]=64}};
    b.ctx=&ctx;
    struct pipe_vertex_buffer vb={.buffer.resource=&r.base,.buffer_offset=16};
    struct pipe_blend_color color={{0,0,0,0}};
    ctx.last.dirty=true;
    fd_set_blend_color(&ctx.base,&color);
    fd_set_vertex_buffers(&ctx.base,1,&vb);
    assert(!counters[1] && !counters[3] && copies==1);
    ctx.last.dirty=false;
    ctx.dirty=0;
    guards(&ctx,&b,vb);
    for (unsigned i=0;i<10000;i++) {
        fd_set_blend_color(&ctx.base,&color);
        fd_set_vertex_buffers(&ctx.base,1,&vb);
    }
    assert(counters[0]==10001 && counters[2]==10001);
    assert(counters[1]==10000 && counters[3]==10000 && !ctx.dirty && copies==1);
    for (unsigned i=0;i<4;i++) {
        uint32_t patterns[]={0x80000000u,0x7fc00022u,0x7fc00023u,0x3f800000u,0};
        for (unsigned j=0;j<5;j++) {
            memcpy(&color.color[i],&patterns[j],4);
            fd_set_blend_color(&ctx.base,&color);
            assert(ctx.dirty==FD_DIRTY_BLEND_COLOR && !memcmp(&ctx.blend_color,&color,sizeof color));
            ctx.dirty=0;
            assert(pkx_same_blend_color(&ctx,&color));
        }
    }
    vb.buffer.resource=&other.base;
    fd_set_vertex_buffers(&ctx.base,1,&vb);
    assert(copies==2 && ctx.vtx.vertexbuf.vb[0].buffer.resource==&other.base);
    ctx.dirty=0;
    vb.buffer_offset=256;
    fd_set_vertex_buffers(&ctx.base,1,&vb);
    assert(!ctx.vtx.vertexbuf.vb[0].buffer_offset && copies==3);
    ctx.dirty=0;
    fd_set_vertex_buffers(&ctx.base,0,NULL);
    assert(!ctx.vtx.vertexbuf.count && copies==4);
    for (int i=0;i<4096;i++) { run_diagnostics(&b); state_count_draw(); }
    assert(checks==4096 && !clocks && !logs && !prints);
    profile=true;
    for (int i=0;i<4096;i++) { run_diagnostics(&b); state_count_draw(); }
    assert(checks==8192 && clocks==8192 && logs==4 && prints==5);
    puts("PASS A8xx blend/VBO setters, dirty and ownership guards, offset clamp, unbind and batch checks");
}
