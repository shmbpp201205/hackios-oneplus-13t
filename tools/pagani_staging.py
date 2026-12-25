"""Read WC buffer spans in blocks and track both planes of sampled textures."""
from pathlib import Path
from pagani_mirror import patch
import sys


def air(path):
    text=path.read_text()
    a=text.index("static uint64_t\nrows_hash(")
    b=text.index("/* How many refreshes",a)
    assert "0x100000001b3ull" in text[a:b]
    header=Path(__file__).with_suffix(".h").read_text().replace("#pragma once","")
    text=text[:a]+header+'''
static uint64_t
rows_hash(const char *bytes, size_t size)
{
   return pkx_staged_hash(bytes,size);
}

'''+text[b:]
    path.write_text(text)
    # Views point to the texture that owns the resource. RGB2P and YUV
    # combine a luma storage owner AND a chroma texture. Bind both. Stop
    # on any unknown layout and retain the original global synchronization.
    a='void\nrwa_pkx_refresh('
    assert text.count(a)==2
    pos=text.index(a)
    helper=r'''static unsigned
pkx_bind_image(struct pkx_bindings *set,struct rwa_device *device,
               struct rwa_texture *t,unsigned depth)
{
   if (!t) return 1;
   if (depth>3) return 2;
   if (t->device!=device) return 4;
   if (!t->res) return 8;
   if (!pkx_add(set,t) || !pkx_add(set,t->res)) return 16;
   if (t->storage_owner) {
      unsigned fault=pkx_bind_image(set,device,t->storage_owner,depth+1);
      if (fault) return fault;
   }
   if (t->chroma) return pkx_bind_image(set,device,t->chroma,depth+1);
   return 0;
}
'''
    path.write_text(text[:pos]+helper+text[pos:])
    patch(path,[
        ('''if (!t || t->device!=device || t->chroma ||
          !pkx_add(set,t->storage_owner ? t->storage_owner : t) ||
          !pkx_add(set,t->res)) set=NULL;''',
         '''unsigned err=pkx_bind_image(set,device,t,0);
      if (err) {
         if (stats) stats[9]|=err;
         set=NULL;
      }'''),
        ('   if (stats && images && !set) stats[7]++;',
         '''   if (stats && images && !set) stats[7]++;
   if (stats && !images) stats[9]|=32;'''),
        ('if (stats) stats[8]++;','if (stats) { stats[8]++; stats[9]|=64; }'),
        ('if (pkx_mirror_matches(&r->state,',
         '''if (stats) {
         if (r->state.private_copy) stats[10]+=buffer_texture_span(pin->b);
         if (ok) stats[11]+=buffer_texture_span(pin->b);
      }
      if (pkx_mirror_matches(&r->state,''')])


def metal(directory):
    patch(directory/'annibalemetal_commandbuffer_submit.inc',[
        ('static uint64_t pkx_stats[9];','static uint64_t pkx_stats[12];'),
        ('char msg[144];','char msg[180];'),
        ('a=%u b=%u tex=%u buf=%u ref=%u loop=%u skip=%u live=%u kb=%u pull=%u full=%u',
         'a=%u why=%u priv=%u read=%u ref=%u loop=%u skip=%u live=%u kb=%u pull=%u full=%u'),
        ('''(unsigned)(rw_ticks_us(binds)/pkx_frames),
                    (unsigned)pkx_stats[7],(unsigned)pkx_stats[8]''',
         '''(unsigned)pkx_stats[9],
                    (unsigned)(pkx_stats[10]/1024/pkx_frames),(unsigned)(pkx_stats[11]/1024/pkx_frames)''')])


if __name__=='__main__':
    {"air":air,"metal":metal}[sys.argv[1]](Path(sys.argv[2]))
