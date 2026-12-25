"""Do not reread a write-combined BO to identify an unchanged private image."""
from pathlib import Path
import sys


def patch(path, changes):
    s=path.read_text()
    for a,b in changes:
        assert s.count(a)==1,a
        s=s.replace(a,b)
    path.write_text(s)


def air(path):
    # This build allocates every texture backing at one construction site.
    # Keep the K90 prefix as the first member (existing free() owns it).
    assert path.read_text().count('struct rwa_buffer_texture *backing = calloc')==1
    code=Path(__file__).with_suffix('.h').read_text().replace('#pragma once','')+r'''
struct pkx_surface_record {
   struct rwa_buffer_texture base;
   struct pkx_mirror_state state;
   bool readable;
};
static inline struct pkx_surface_record *pkx_record(struct rwa_buffer_texture *b)
{
   return (struct pkx_surface_record *)(void *)b;
}
void rwa_pkx_private_copy(struct rwa_texture *,unsigned);
void
rwa_pkx_private_copy(struct rwa_texture *tex,unsigned enable)
{
   if (!tex) return;
   RWA_LOCKED;
   RWA_BTEX_LOCKED;
   struct rwa_buffer_texture *b=tex->backing;
   if (!b || b->unlinked || !b->source || !b->source->mirror) return;
   struct pkx_mirror_state *s=&pkx_record(b)->state;
   if (!enable) pkx_mirror_expose(s);
   else s->private_copy=true;
}
'''
    patch(path,[
        ('static void\nbuffer_mirror_pull(struct rwa_buffer *buffer)',code+'\nstatic bool\nbuffer_mirror_pull(struct rwa_buffer *buffer)'),
        ('!mirror_read(buffer->mirror, buffer->size, &h, NULL))\n      return;',
         '!mirror_read(buffer->mirror, buffer->size, &h, NULL))\n      return false;'),
        ('if (buffer->mirror_hashed && h == buffer->mirror_hash)\n      return;',
         'if (buffer->mirror_hashed && h == buffer->mirror_hash)\n      return true;'),
        ('!mirror_read(buffer->mirror, buffer->size, &h, buffer->map))\n      return;',
         '!mirror_read(buffer->mirror, buffer->size, &h, buffer->map))\n      return false;'),
        ('   buffer->mirror_hash = h;\n   buffer->mirror_hashed = true;',
         '   buffer->mirror_hash = h;\n   buffer->mirror_hashed = true;\n   return true;'),
        ('struct rwa_buffer_texture *backing = calloc(1, sizeof(*backing));',
         'struct rwa_buffer_texture *backing = calloc(1,sizeof(struct pkx_surface_record));'),
        ('   /* The rows are read through the buffer', '''   pkx_record(backing)->state.valid=false;
   /* The rows are read through the buffer'''),
        ('   if (bytes)\n      buffer_mirror_pull(backing->source);',
         '   pkx_record(backing)->state.valid=false;\n   if (bytes)\n      buffer_mirror_pull(backing->source);'),
        ('      buffer_mirror_pull(pin->b->source);',
         '      pkx_record(pin->b)->readable=buffer_mirror_pull(pin->b->source);'),
        ('      (void)buffer_texture_upload(pin->b,why,sizeof(why));',r'''      struct pkx_surface_record *r=pkx_record(pin->b);
      bool ok=r->readable && pin->src->mirror_hashed && pin->src->mirror!=NULL;
      if (pkx_mirror_matches(&r->state,pin->b->written,pin->b->hashed,ok,pin->src->mirror_hash)) {
         if (stats) stats[6]+=buffer_texture_span(pin->b);
         continue;
      }
      int rc=buffer_texture_upload(pin->b,why,sizeof(why));
      pkx_mirror_after(&r->state,pin->b->written,rc==0 && pin->b->hashed,ok,pin->src->mirror_hash);'''),
        ('   for (unsigned i=0; set && i<nb; i++) {',
         '''   if (stats && images && !set) stats[7]++;
   for (unsigned i=0; set && i<nb; i++) {'''),
        ('struct rwa_buffer *b=buffers[i];\n      if (!b || b->device!=device || argbuf_has_encodings(b) || !pkx_add(set,b)) set=NULL;',
         '''struct rwa_buffer *b=buffers[i];
      if (!b || b->device!=device || argbuf_has_encodings(b) || !pkx_add(set,b)) {
         if (stats) stats[8]++;
         set=NULL;
      }''')])


def metal(directory):
    decl='void (*texture_destroy)(struct rwa_texture *);'
    sym='*(void **)&mesa.texture_destroy = dlsym(mesa.handle, "rwa_texture_destroy");'
    patch(directory/'annibalemetal_mesa.inc',[
        (decl,decl+'\n    void (*pkx_private_copy)(struct rwa_texture *,unsigned);'),
        (sym,sym+'\n    *(void **)&mesa.pkx_private_copy=dlsym(mesa.handle,"rwa_pkx_private_copy");')])
    patch(directory/'annibalemetal_texture.inc',[
        ('- (id)buffer                       { return _buffer; }',r'''- (id)buffer
{
    if (_buffer && _iosurface && mesa.pkx_private_copy)
        mesa.pkx_private_copy(_texture,0);
    return _buffer;
}'''),
        ('[texture annibaleSetSurface:surface plane:plane];',r'''[texture annibaleSetSurface:surface plane:plane];
        if (mesa.pkx_private_copy && !strcmp(getprogname(),"backboardd"))
            mesa.pkx_private_copy([texture mesaTexture],1);''')])
    patch(directory/'annibalemetal_commandbuffer_submit.inc',[
        ('static uint64_t pkx_stats[6];','static uint64_t pkx_stats[9];'),
        ('a=%u b=%u l=%u m=%u ref=%u loop=%u all=%u live=%u kb=%u pull=%u full=%u',
         'a=%u b=%u tex=%u buf=%u ref=%u loop=%u skip=%u live=%u kb=%u pull=%u full=%u'),
        ('(unsigned)(rw_ticks_us(lock)/pkx_frames),(unsigned)(rw_ticks_us(stamp)/pkx_frames)',
         '(unsigned)pkx_stats[7],(unsigned)pkx_stats[8]'),
        ('(unsigned)(pkx_stats[0]/pkx_frames)','(unsigned)(pkx_stats[6]/1024/pkx_frames)')])


if __name__=='__main__':
    {"air":air,"metal":metal}[sys.argv[1]](Path(sys.argv[2]))
