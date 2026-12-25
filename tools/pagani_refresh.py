"""Limit host-to-GPU copies to the resources used in a single CA submission."""
from pathlib import Path
import sys


def air(path,bound=False):
    text=path.read_text()
    start=text.index('void\nrwa_buffer_textures_refresh(')
    end=text.index('void\nrwa_buffer_textures_writeback(',start)
    body=text[start:end]
    split=body.index('   struct rwa_btex_pin stack[32], *pins = NULL;')
    intro=body[:split]
    middle=body[split:]
    begin=middle.index('   /* Pass 2:')
    finish=middle.index('   if (n && ++upload_count')
    upload=middle[begin:finish]
    assert upload.count('buffer_mirror_pull(')==1 and upload.count('buffer_texture_upload(')==1
    # All prior writes and the library's within-command alias resolution stay
    # intact. A buffer in the draw may alias the source of several textures.
    upload=r'''   /* Pass 2: every referenced texture, view and direct buffer. */
   if (stats) { stats[0]+=n; stats[1]+=(set == NULL); }
   for (unsigned i=0; i<n; i++) {
      struct rwa_btex_pin *pin = &pins[i];
      if (!pin->b->source) continue;
      if (!pkx_contains(set,pin->tex) && !pkx_contains(set,pin->src) &&
          !pkx_contains(set,pin->tex->res)) continue;
      buffer_mirror_pull(pin->b->source);
   }
   for (unsigned i=0; i<n; i++) {
      struct rwa_btex_pin *pin = &pins[i];
      if (!pin->b->source || pin->b->written) continue;
      if (!pkx_contains(set,pin->tex) && !pkx_contains(set,pin->src) &&
          !pkx_contains(set,pin->tex->res)) continue;
      char why[256] = {0};
      if (stats) {
         stats[2]++;
         stats[3]+=buffer_texture_span(pin->b);
         if (pin->b->source->mirror) stats[4]+=pin->b->source->size;
      }
      (void)buffer_texture_upload(pin->b,why,sizeof(why));
   }
'''
    middle=middle[:begin]+upload+middle[finish:]
    decl='''void
rwa_pkx_refresh(struct rwa_device *device, struct rwa_texture *const *images, unsigned nt,
                struct rwa_buffer *const *buffers, unsigned nb, uint64_t *stats)'''
    assert intro.count('RWA_LOCKED;')==1
    new=Path(__file__).with_suffix('.h').read_text()+'\n'+decl+';\n'+decl+intro[intro.index('\n{'):]
    new+=r'''   struct pkx_bindings live = {0};
   struct pkx_bindings *set = images && buffers && nt<=256 && nb<=256 ? &live : NULL;
   for (unsigned i=0; set && i<nt; i++) {
      struct rwa_texture *t=images[i];
      if (!t || t->device!=device || t->chroma ||
          !pkx_add(set,t->storage_owner ? t->storage_owner : t) ||
          !pkx_add(set,t->res)) set=NULL;
   }
   for (unsigned i=0; set && i<nb; i++) {
      struct rwa_buffer *b=buffers[i];
      if (!b || b->device!=device || b->encodings || !pkx_add(set,b)) set=NULL;
   }
'''
    new+=middle+'''void
rwa_buffer_textures_refresh(struct rwa_device *device)
{
   rwa_pkx_refresh(device,NULL,0,NULL,0,NULL);
}

'''
    if bound:
        # A bound compute dispatch has the same explicit resource tables.
        # Use the library's argument-buffer lock rather than sampling a list
        # while an encoder might still be changing its membership.
        new=new.replace('b->encodings ||','argbuf_has_encodings(b) ||')
        new=new.replace('/* Pass 2: every', 'uint64_t pull_start=stats ? mach_absolute_time() : 0;\n   /* Pass 2: every')
        new=new.replace('      buffer_mirror_pull(pin->b->source);\n   }',
                        '''      buffer_mirror_pull(pin->b->source);
   }
   if (stats) stats[5]+=mach_absolute_time()-pull_start;''')
        new='#include <mach/mach_time.h>\n'+new
    path.write_text(text[:start]+new+text[end:])


def metal(directory,bound=False):
    def change(old,new):
        nonlocal text
        assert text.count(old)==1,old
        text=text.replace(old,new)
    p=directory/'annibalemetal_mesa.inc'
    text=p.read_text()
    a='__typeof__(&rwa_buffer_textures_refresh) buffer_textures_refresh;'
    change(a,a+'''
    void (*pkx_refresh)(struct rwa_device *,struct rwa_texture *const *,unsigned,
                        struct rwa_buffer *const *,unsigned,uint64_t *);''')
    a='*(void **)&mesa.buffer_textures_refresh = dlsym(mesa.handle, "rwa_buffer_textures_refresh");'
    change(a,a+'\n    *(void **)&mesa.pkx_refresh = dlsym(mesa.handle, "rwa_pkx_refresh");')
    p.write_text(text)
    p=directory/'annibalemetal_commandbuffer_submit.inc'
    text=p.read_text()
    change('id pkx_seen[128]={nil};',r'''id pkx_seen[128]={nil},pkx_bs[128]={nil};
    struct rwa_texture *pkx_t[256];
    struct rwa_buffer *pkx_b[256];
    unsigned pkx_nt=0, pkx_nb=0;
    static uint64_t pkx_stats[5];
    bool pkx_select=pkx_trace && mesa.pkx_refresh!=NULL;
#define PKX_BUFFER(obj) do { \
    id obj_b=(obj); if (!obj_b || !pkx_select) break; \
    uintptr_t h=(uintptr_t)obj_b; unsigned j=(unsigned)(((h>>4)^(h>>12))&127); \
    if (pkx_bs[j]!=obj_b) { \
       pkx_bs[j]=obj_b; \
       if (pkx_nb==256) pkx_select=false; \
       else pkx_b[pkx_nb++]=[obj_b mesaBuffer]; \
    } \
} while(0)''')
    change('if (pkx_seen[j]!=o) { pkx_seen[j]=o; rw_surface_commit_mark(o,seq); }',r'''if (pkx_seen[j]!=o) { pkx_seen[j]=o; rw_surface_commit_mark(o,seq); \
        if (pkx_nt==256) pkx_select=false; \
        if (pkx_select) pkx_t[pkx_nt++]=[o mesaTexture]; }''')
    a='for (AnnibaleMetalWork *mark in _work) {'
    change(a,a+r'''
        if (mark->pipeline || mark->copyKind==RW_COPY_ROTATION_LOAD ||
            mark->copyKind==RW_COPY_ROTATION_STORE || mark->copyKind==RW_COPY_RGB2P_BEGIN ||
            mark->copyKind==RW_COPY_RGB2P_END || mark->copyKind==RW_COPY_ERROR)
            pkx_select=false;
        if (pkx_select) {
            for (unsigned i=0;i<mark->vertexBufferCount;i++) PKX_BUFFER(mark->vertexBuffers[i]);
            unsigned slots=mark->count;
            if (mark->copyKind==RW_COPY_BUFFER) slots=2;
            if (mark->copyKind==RW_COPY_FILL || mark->copyKind==RW_COPY_BUFFER_TEXTURE) slots=1;
            for (unsigned i=0;i<slots;i++) PKX_BUFFER(mark->buffers[i]);
            PKX_BUFFER(mark->indexBuffer);
        }''')
    change('#undef PKX_STAMP','#undef PKX_STAMP\n#undef PKX_BUFFER')
    a='mesa.buffer_textures_refresh([[_queue device] mesaDevice]);'
    change(a,'''if (pkx_trace && mesa.pkx_refresh)
            mesa.pkx_refresh([[_queue device] mesaDevice],pkx_select ? pkx_t : NULL,pkx_nt,
                             pkx_b,pkx_nb,pkx_stats);
        else '''+a)
    a='(unsigned)(rw_ticks_us(checks)/pkx_frames),(unsigned)(rw_ticks_us(copies)/pkx_frames)'
    change(a,'''(unsigned)(pkx_stats[0]/pkx_frames),(unsigned)(pkx_stats[2]/pkx_frames),
                    (unsigned)(pkx_stats[3]/1024/pkx_frames),(unsigned)(pkx_stats[4]/1024/pkx_frames),
                    (unsigned)pkx_stats[1]''')
    change('lock=%u mark=%u ref=%u loop=%u log=%u copy=%u',
           'l=%u m=%u ref=%u loop=%u all=%u live=%u kb=%u mir=%u full=%u')
    change('lock=stamp=refresh=loop=checks=copies=0;','lock=stamp=refresh=loop=checks=copies=0;\n            memset(pkx_stats,0,sizeof(pkx_stats));')
    if bound:
        change('if (mark->pipeline || mark->copyKind==RW_COPY_ROTATION_LOAD ||',
               'if (mark->copyKind==RW_COPY_ROTATION_LOAD ||')
        change('static uint64_t pkx_stats[5];','static uint64_t pkx_stats[6];')
        change('l=%u m=%u ref=%u loop=%u all=%u live=%u kb=%u mir=%u full=%u',
               'l=%u m=%u ref=%u loop=%u all=%u live=%u kb=%u pull=%u full=%u')
        change('(unsigned)(pkx_stats[4]/1024/pkx_frames)','(unsigned)(rw_ticks_us(pkx_stats[5])/pkx_frames)')
    p.write_text(text)


if __name__=='__main__':
    {'air':air,'metal':metal}[sys.argv[1]](Path(sys.argv[2]),'--bound' in sys.argv)
