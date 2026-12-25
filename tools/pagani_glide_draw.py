"""Avoid re-emitting unchanged A830 state in the current live draw batch."""
import hashlib
from pathlib import Path


# The VBO comparison relies on this ABI, reference semantics, batch tracking
# and the driver's resource invalidation hooks. Review the fast path on rebase.
PINNED={
    'gallium/include/pipe/p_state.h':'20c5116f05ee7199012def6607578a7d845be5764d2aecf693d72f3fbfd51851',
    'gallium/auxiliary/util/u_helpers.c':'8e258d7184195bcefdfae743f8465f350b2382e3ffc6be60e6092dc2cfd6084e',
    'gallium/auxiliary/util/perf_draw.h':'9e6bb3d53ed9f33215ee20684972ea2ceaf665055974d3e8b1f5f4acdcd5d540',
    'compiler/air/air_metal_state.inc':'c0c7d0f55d018bfb3936bfab08e8f8c14aa8263182e65fc8ea165ed2f81166f1',
    'gallium/drivers/freedreno/freedreno_state.c':'2587bdf7f23c359a574a0a0aad6d75fc559a6387ab7f90018568bc90ef4bdc81',
    'gallium/drivers/freedreno/freedreno_draw.c':'d03bfeb848eb495abd24a446d19c329c334b26b62e5cdd20bae5eb2a8551805f',
    'gallium/drivers/freedreno/freedreno_context.h':'ea408edc6c6e1482958c9a2a67dcbfdd72172af19bdc9bf3b68f208365d376d5',
    'gallium/drivers/freedreno/freedreno_context.c':'749f350bfedb1babacab8a0f408657b23a82c33a970352d28b10a3af94f8d6f7',
    'gallium/drivers/freedreno/freedreno_resource.h':'e4a07912e37cc73c8e692db7b76fb2e04c94cf50f996496a9118fd1a38063e7a',
    'gallium/drivers/freedreno/freedreno_batch.h':'cdd3c85d94d0c7123c3068aa7058b73eb7adcf14e90e504fa7a901a36a30fdae',
    'gallium/drivers/freedreno/a6xx/fd6_context.cc':'6208b2344c09bff7269a60072db7de9163f2da05e5be2b350a01e7090e6f218b',
    'gallium/drivers/freedreno/a6xx/fd6_emit.cc':'1e78f904671541a8a4ab9ef1597d1266bfc028c74dda8ab147f32e14429eff4a',
    'gallium/drivers/freedreno/a6xx/fd6_draw.cc':'67f9cf2eae178d02accb069e3f1d1501f4025ae102234bf262cf0fc5144933b3',
}


def air(src,edit):
    for key,digest in PINNED.items():
        if hashlib.sha256((src/key).read_bytes()).hexdigest()!=digest:
            raise ValueError('Review draw state path in '+key)
    fd=src/'gallium/drivers/freedreno'
    # pagani_resident already modified this file. Check the relevant hook.
    hook=(fd/'freedreno_resource.c').read_text()
    if hook.count('''if (vb->vb[i].buffer.resource == prsc)
            fd_dirty_resource(ctx, prsc, FD_DIRTY_VTXBUF, false);''')!=1:
        raise ValueError('Review VBO storage replacement')
    header=Path(__file__).with_suffix('.h').read_text().replace('#pragma once','')
    state=fd/'freedreno_state.c'
    anchor='#include "freedreno_util.h"'
    edit(state,anchor,anchor+'\n'+header)
    anchor='   ctx->blend_color = *blend_color;'
    edit(state,anchor,'''   pkx_glide_draw_add(0);
   if (pkx_same_blend_color(ctx, blend_color)) {
      pkx_glide_draw_add(1);
      return;
   }
'''+anchor)
    anchor='   struct fd_vertexbuf_stateobj *so = &ctx->vtx.vertexbuf;\n   int i;'
    edit(state,anchor,anchor+'''
   pkx_glide_draw_add(2);
   if (pkx_same_vertex_buffer(ctx, count, vb)) {
      pkx_glide_draw_add(3);
      return;
   }''')

    # Leave all draws, batch size checks and the enabled diagnostics intact.
    draw=fd/'freedreno_draw.c'
    edit(draw,'if (++fd_draw_call_count % 1000 == 0)',
              'if (fd_perf_on() && ++fd_draw_call_count % 1000 == 0)')
    text=draw.read_text()
    start=text.index('      uint64_t began = fd_perf_clock_us();')
    end=text.index('\n   }\n   fd_batch_reference(&batch, NULL);',start)
    section=text[start:end]
    head,tail=section.split('      fd_batch_check_size(batch);\n')
    edit(draw,section,head.replace('uint64_t began = fd_perf_clock_us();',
                                    'uint64_t began = fd_perf_on() ? fd_perf_clock_us() : 0;')+
         '      fd_batch_check_size(batch);\n      if (fd_perf_on()) {\n'+
         '\n'.join('   '+line for line in tail.splitlines())+'\n      }')
    # Use the existing AIR timer gate only when printing its state summary.
    base=src/'compiler/air'
    proto='static uint64_t draw_mark(void);'
    edit(base/'air_metal.c',proto,'')
    anchor='#include "air_metal_state.inc"'
    edit(base/'air_metal.c',anchor,proto+'\n'+anchor)
    anchor='   if (++state_count.draws < 4096)\n      return;'
    edit(base/'air_metal_state.inc',anchor,anchor+'''
   if (!draw_mark()) {
      memset(&state_count, 0, sizeof(state_count));
      return;
   }''')
