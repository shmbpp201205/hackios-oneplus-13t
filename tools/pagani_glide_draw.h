/* Called in the driver thread, under AIR's existing context lock.  The
 * context owns these bindings. No objects or pointers survive this call. */
#pragma once
#include <string.h>

extern void pkx_glide_draw_add(unsigned);

static inline bool
pkx_same_draw_batch(struct fd_context *ctx) assert_dt
{
   if (ctx->screen->gen != 8 || ctx->flags || ctx->tc || ctx->emit_depth ||
       ctx->batch_nondraw || ctx->last_fence || ctx->in_fence_fd != -1 ||
       ctx->last.dirty || ((ctx->dirty | ctx->dirty_resource) & FD_DIRTY_FRAMEBUFFER))
      return false;
   struct fd_batch *b = ctx->batch;
   if (!b || b->ctx != ctx || b->nondraw || b->flushed || !b->needs_flush ||
       b->barrier || b->in_fence_fd != -1 || !b->num_draws ||
       !b->subpass || !b->subpass->num_draws)
      return false;
   return true;
}

static inline bool
pkx_same_blend_color(struct fd_context *ctx, const struct pipe_blend_color *color) assert_dt
{
   /* fd6 builds this independent group from only the bits of four floats.
    * Viewport, stencil and shader updates leave that group untouched. */
   unsigned group = ctx->gen_dirty_map[__builtin_ffs(FD_DIRTY_BLEND_COLOR) - 1];
   return group && !(ctx->gen_dirty & group) &&
          !((ctx->dirty | ctx->dirty_resource) & FD_DIRTY_BLEND_COLOR) &&
          pkx_same_draw_batch(ctx) &&
          !memcmp(ctx->blend_color.color, color->color, sizeof(color->color));
}

static inline bool
pkx_same_vertex_buffer(struct fd_context *ctx, unsigned count,
                       const struct pipe_vertex_buffer *vb) assert_dt
{
   const struct fd_vertexbuf_stateobj *so = &ctx->vtx.vertexbuf;
   if (!vb || count != 1 || so->count != 1 || so->enabled_mask != 1 ||
       vb->is_user_buffer || so->vb[0].is_user_buffer ||
       !vb->buffer.resource || so->vb[0].buffer.resource != vb->buffer.resource ||
       vb->buffer_offset != so->vb[0].buffer_offset ||
       ctx->dirty || ctx->dirty_resource || ctx->gen_dirty || !pkx_same_draw_batch(ctx))
      return false;
   for (unsigned s = 0; s < MESA_SHADER_STAGES; s++)
      if (ctx->dirty_shader[s] || ctx->dirty_shader_resource[s])
         return false;
   struct pipe_resource *p = vb->buffer.resource;
   if (p->target != PIPE_BUFFER || p->screen != ctx->base.screen ||
       vb->buffer_offset >= p->width0)
      return false;
   /* fd_set_vertex_buffers also records resource usage and tracks batch
    * reads. Both must already hold. BO replacement dirties bound slots
    * in rebind_resource_in_ctx, covered by the clean-state check above. */
   struct fd_resource *r = fd_resource(p);
   return r->bo && (r->dirty & FD_DIRTY_VTXBUF) && r->track &&
          !r->track->write_batch && ctx->batch->idx < 31 &&
          !needs_dirty_resource(ctx, p, false);
}
