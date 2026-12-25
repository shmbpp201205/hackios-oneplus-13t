"""Exercise the exact generated AIR refresh wrapper against reference resources."""
from pathlib import Path
import subprocess
import tempfile
from pagani_refresh import air

STUB = r'''
#include <stdint.h>
#include <stdbool.h>
#include <assert.h>
#include <stddef.h>
#include <string.h>
#include <stdio.h>
#define ARRAY_SIZE(a) (sizeof(a)/sizeof((a)[0]))
#define RWA_LOCKED (void)0
struct rwa_device { unsigned buffer_textures_count; };
struct rwa_buffer { struct rwa_device *device; const void *mirror,*encodings; size_t size; unsigned pulls; };
struct rwa_texture { struct rwa_device *device; void *res; struct rwa_texture *storage_owner,*chroma; };
struct rwa_buffer_texture { struct rwa_buffer *source; bool written; unsigned uploads,downloads; };
struct rwa_btex_pin { struct rwa_buffer_texture *b; struct rwa_texture *tex; struct rwa_buffer *src; };
static inline uint64_t mach_absolute_time(void) { static uint64_t t; return ++t; }
static inline bool argbuf_has_encodings(struct rwa_buffer *b) {return b->encodings!=NULL;}
static struct rwa_btex_pin pins0[4];
static unsigned writes,refs;
static struct { unsigned refreshes, uploads, unchanged; } upload_count;
static unsigned buffer_textures_collect(struct rwa_device *d, const struct rwa_buffer *filter,
      bool dirty, struct rwa_btex_pin *stack, unsigned count, struct rwa_btex_pin **out) {
   assert(!filter && !dirty && count>=4 && stack && d->buffer_textures_count==4 && !refs);
   *out=pins0;
   refs=4;
   return 4;
}
static void buffer_textures_release(struct rwa_btex_pin *p,unsigned n,struct rwa_btex_pin *stack) {
   assert(p==pins0 && n==4 && refs==4 && stack); refs=0;
}
static size_t buffer_texture_span(struct rwa_buffer_texture *b) {assert(b->source);return 16;}
static int buffer_texture_download(struct rwa_buffer_texture *b, char *why, size_t n) {
   assert(why && n==256 && b->written && writes); --writes;
   b->written=false; b->downloads++; return 0;
}
static void buffer_mirror_pull(struct rwa_buffer *b) {assert(writes==0); ++b->pulls;}
static int buffer_texture_upload(struct rwa_buffer_texture *b,char *why,size_t n) {
   assert(writes==0 && !b->written && b->source->pulls && why && n==256);
   b->uploads++;return 0;
}
'''

TEST = r'''
int main(void) {
   struct pkx_bindings table={0};
   unsigned char data[8193];
   assert(!pkx_add(&table,NULL) && pkx_contains(NULL,NULL));
   for (unsigned i=0;i<512;i++) {
      assert(pkx_add(&table,data+16*i));
      assert(pkx_add(&table,data+16*i));
   }
   assert(!pkx_add(&table,data+8192));
   assert(!pkx_contains(&table,data+8192));
   for (unsigned i=0;i<512;i++) assert(pkx_contains(&table,data+16*i));
   struct rwa_device d={4},other={0};
   struct rwa_texture tex[4]={0};
   struct rwa_buffer buffers[4]={0};
   struct rwa_buffer_texture bk[4]={0};
   for (unsigned i=0;i<4;i++) {
      tex[i].device=&d;tex[i].res=data+i;
      buffers[i].device=&d;buffers[i].size=32;buffers[i].mirror=data+i*32;
      bk[i].source=&buffers[i];pins0[i]=(struct rwa_btex_pin){&bk[i],tex+i,buffers+i};
   }
   struct rwa_texture view={.device=&d,.res=tex[0].res,.storage_owner=&tex[0]};
   struct rwa_texture *images[]={&view,&view};
   struct rwa_buffer *bufs[]={buffers+1};
   uint64_t s[6]={0};
   bk[3].written=true;writes=1;
   rwa_pkx_refresh(&d,images,2,bufs,1,s);
   assert(!refs && !writes && bk[3].downloads==1 && !bk[3].uploads);
   assert(bk[0].uploads==1 && bk[1].uploads==1 && !bk[2].uploads);
   assert(s[0]==4 && s[1]==0 && s[2]==2 && s[3]==32 && s[4]==64);
   /* The same BO in a different texture wrapper must be seen. */
   tex[2].res=tex[0].res;
   rwa_pkx_refresh(&d,images,1,bufs,0,s);
   assert(bk[0].uploads==2 && bk[2].uploads==1 && !bk[3].uploads);
   /* No live textures still means results are written back. */
   bk[0].written=bk[1].written=true;writes=2;
   rwa_pkx_refresh(&d,images,0,bufs,0,s);
   assert(!writes && !refs && bk[0].downloads==1 && bk[1].downloads==1 && s[2]==4);
   for (unsigned i=0;i<8;i++) {
      unsigned nt=1;
      view.chroma=i==0 ? &tex[0] : NULL;
      view.device=i==1 ? &other : &d;
      buffers[1].encodings=i==2 ? data : NULL;
      images[0]=i==3 ? NULL : &view;
      bufs[0]=i==4 ? NULL : buffers+1;
      if (i==5) nt=257;
      view.res=i==6 ? NULL : tex[0].res;
      rwa_pkx_refresh(&d,i==7 ? NULL : images,nt,bufs,1,s);
      assert(!refs && s[1]==i+1 && bk[3].uploads==i+1);
   }
   rwa_buffer_textures_refresh(&d);
   assert(bk[3].uploads==9 && !refs);
   rwa_buffer_textures_refresh(NULL);
   rwa_pkx_refresh(&other,images,0,bufs,0,s);
   assert(!refs);
   puts("PASS binding collisions, views, shared resources, writeback ordering and full-refresh fallbacks");
}
'''


def test():
    with tempfile.TemporaryDirectory() as directory:
        p=Path(directory)/'wrapper.c'
        fixture='''void
rwa_buffer_textures_refresh(struct rwa_device *device)
{
   if (!device || !device->buffer_textures_count) return;
   RWA_LOCKED;
   struct rwa_btex_pin stack[32], *pins = NULL;
   unsigned n=buffer_textures_collect(device,NULL,false,stack,32,&pins);
   for (unsigned i=0;i<n;i++)
      if (pins[i].b->source && pins[i].b->written) {
         char why[256]={0}; buffer_texture_download(pins[i].b,why,sizeof(why));
      }
   /* Pass 2: mirrors */
   buffer_mirror_pull(NULL); buffer_texture_upload(NULL,NULL,0);
   if (n && ++upload_count.refreshes==1024) memset(&upload_count,0,sizeof(upload_count));
   buffer_textures_release(pins,n,stack);
}

void
rwa_buffer_textures_writeback(void){}
'''
        for bound in (False,True):
            p.write_text(fixture)
            air(p,bound)
            wrapper=p.read_text().replace('#include <mach/mach_time.h>','')
            if bound:
                assert 'argbuf_has_encodings(b)' in wrapper and 'stats[5]+=' in wrapper
            p.write_text(STUB+wrapper+TEST)
            subprocess.run(['cc','-O2','-std=c11','-Wall','-Wextra','-Werror','-fsanitize=undefined',
                            '-fno-sanitize-recover=all',str(p),'-o',str(p.with_suffix(''))],check=True)
            subprocess.run([str(p.with_suffix(''))],check=True)


if __name__=='__main__':
    test()
