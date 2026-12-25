"""Read retained IOSurface allocations without Mach VM copies on every frame.

rw_surface_through_copy retains the surface before allocating a buffer,
and relinquishes that retain only from the buffer's deallocator. The latter
detaches its mirror under the same AIR lock as refresh. Plain caller buffers
keep the protected read path, including for an unchanged hash.
"""
from pathlib import Path
import sys
from pagani_mirror import patch


def air(path):
    hdr=Path(__file__).with_suffix(".h").read_text().replace('#pragma once','')
    patch(path.with_name('air_metal_resource_private.h'),[
        ('   unsigned char pkx_owner;', '   unsigned char pkx_owner;\n   bool pkx_retained;')])
    patch(path,[
        ('   buffer->mirror = mirror;', '   buffer->pkx_retained=false;\n   buffer->mirror = mirror;'),
        ('struct pkx_surface_record {',hdr+r'''
void rwa_pkx_retained(struct rwa_texture *,const void *,size_t);
void
rwa_pkx_retained(struct rwa_texture *tex,const void *base,size_t length)
{
   if (!tex) return;
   RWA_LOCKED;
   RWA_BTEX_LOCKED;
   struct rwa_buffer_texture *b=tex->backing;
   if (!b || b->unlinked || !b->source) return;
   struct rwa_buffer *src=b->source;
   src->pkx_retained=pkx_surface_extent(base,length,src->mirror,src->size) &&
                     src->mirror_hashed && src->pkx_owner==PKX_SOLE;
}
struct pkx_surface_record {'''),
        ('      pkx_record(pin->b)->readable=buffer_mirror_pull(pin->b->source);',r'''      struct rwa_buffer *src=pin->b->source;
      bool match=false;
      if (stats && src==pin->src && src->pkx_retained && src->pkx_owner==PKX_SOLE &&
          src->map && src->mirror && src->mirror_hashed && !pin->b->written) {
         uint64_t current=XXH3_64bits(src->mirror,src->size);
         match=pkx_retained_match(src->pkx_retained,src->pkx_owner==PKX_SOLE,
                                 src->mirror_hashed,pin->b->written,src->mirror_hash,current);
         stats[12]+=src->size;
         if (match) stats[13]+=src->size;
      } else if (stats && src->mirror) {
         stats[14]+=src->size;
         if (src->size>stats[15]) stats[15]=src->size;
      }
      pkx_record(pin->b)->readable=match || buffer_mirror_pull(src);''')])


def metal(src):
    buffer=(src/'annibalemetal_buffer_pipeline.inc').read_text()
    dest=buffer[buffer.index('- (void)dealloc'):]
    assert dest.index('mesa.buffer_set_mirror(_mesa, NULL)')<dest.index('block(_callerBytes, _length)')
    f=src/'annibalemetal_texture.inc'
    body=f.read_text()
    pos=body.index('CFRetain(surface);\n\tbuffer = [device newBufferWithBytesNoCopy:allocation_base')
    assert 'CFRelease(surface);' in body[pos:body.index('[texture annibaleSetSurface:surface plane:plane];',pos)]
    a='void (*pkx_buffer_use)(struct rwa_buffer *,unsigned);'
    b='*(void **)&mesa.pkx_buffer_use=dlsym(mesa.handle,"rwa_pkx_buffer_use");'
    patch(src/'annibalemetal_mesa.inc',[
        (a,a+'\n    void (*pkx_retained)(struct rwa_texture *,const void *,size_t);'),
        (b,b+'\n    *(void **)&mesa.pkx_retained=dlsym(mesa.handle,"rwa_pkx_retained");')])
    a='[texture annibaleSetSurface:surface plane:plane];'
    patch(f,[(a,a+r'''
        if (mesa.pkx_retained && !strcmp(getprogname(),"backboardd") && surface &&
            IOSurfaceGetBaseAddress((IOSurfaceRef)surface)==allocation_base &&
            IOSurfaceGetAllocSize((IOSurfaceRef)surface)==selected->size) {
            mesa.pkx_retained([texture mesaTexture],allocation_base,selected->size);
        }''')])
    a='static uint64_t pkx_stats[12];'
    b='memset(pkx_stats,0,sizeof(pkx_stats));'
    patch(src/'annibalemetal_commandbuffer_submit.inc',[
        (a,'static uint64_t pkx_stats[16];'),
        (b,r'''uint64_t pkx_live_count=pkx_frames;
            if (sec>=125 && sec<175 && pkx_live_count) {
                int fd=open("/dev/console",O_WRONLY|O_NOCTTY);
                if (fd>=0) {
                    char text[105];
                    int n=snprintf(text,sizeof text,"PKX-FX held=%u hit=%u vm=%u large=%u\n",
                        (unsigned)(pkx_stats[12]/1024/pkx_live_count),
                        (unsigned)(pkx_stats[13]/1024/pkx_live_count),
                        (unsigned)(pkx_stats[14]/1024/pkx_live_count),
                        (unsigned)(pkx_stats[15]/1024));
                    if (n>0 && n<(int)sizeof text) write(fd,text,(size_t)n);
                    close(fd);
                }
            }
            '''+b)])


if __name__=="__main__":
    {"air":air,"metal":metal}[sys.argv[1]](Path(sys.argv[2]))
