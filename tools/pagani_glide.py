"""One-shot Glide AIR and Metal changes on top of the Tempo profile."""
from pathlib import Path
from pagani_mirror import patch

TOOLS=Path(__file__).resolve().parent

COUNTERS=r'''
/* The worker threads touch counters only, never the console or a driver
 * lock. Each exchange has its own boundary. Adjacent counts may straddle
 * a sample and should be compared across several active intervals. */
static uint64_t pkx_glide_totals[12];
static inline void pkx_glide_add(unsigned i,uint64_t amount)
{
   if (i<12) __atomic_fetch_add(&pkx_glide_totals[i],amount,__ATOMIC_RELAXED);
}
void pkx_glide_draw_add(unsigned);
void pkx_glide_draw_add(unsigned i)
{
   if (i<4) pkx_glide_add(i+4,1);
}
void rwa_pkx_glide(uint64_t *,unsigned);
__attribute__((visibility("default")))
void rwa_pkx_glide(uint64_t *v,unsigned n)
{
   if (!v || n!=12) return;
   for (unsigned i=0;i<12;i++)
      v[i]=__atomic_exchange_n(&pkx_glide_totals[i],0,__ATOMIC_RELAXED);
}
'''


def air(src,edit):
    import pagani_glide_draw,pagani_glide_read
    tex=src/'compiler/air/air_metal_texture.inc'
    head='#define PKX_MIRROR_CHUNK (32u*1024u)'
    edit(tex,head,COUNTERS+head)
    pagani_glide_read.air(src,edit)
    pagani_glide_draw.air(src,edit)
    header=(TOOLS/'pagani_glide_seed.h').read_text().replace('#pragma once','')
    anchor='struct pkx_surface_record {\n   struct rwa_buffer_texture base;'
    edit(tex,anchor,header+r'''
int rwa_pkx_glide_seed(struct rwa_buffer *,void *,void *,size_t);
__attribute__((visibility("default")))
int rwa_pkx_glide_seed(struct rwa_buffer *b,void *bytes,void *map,size_t length)
{
   RWA_LOCKED;
   int rc=pkx_glide_copy(b,bytes,map,length);
   if (rc==PKX_GLIDE_READY) {
      pkx_glide_add(8,1);
      pkx_glide_add(9,length);
   }
   return rc;
}
'''+anchor+'\n   bool glide_initial;')
    # Both download and upload invalidate the first-transfer tag. Neither
    # operation may leave an old private-copy stamp usable.
    for following in ('   /* The rows are read through the buffer','   if (bytes)\n      buffer_mirror_pull(backing->source);'):
        mark='   pkx_record(backing)->state.valid=false;\n'+following
        edit(tex,mark,'   pkx_record(backing)->glide_initial=false;\n'+mark)
    edit(tex,'''   buffer_mirror_pull(source);
   if (buffer_texture_upload(backing, why, why_size) != 0) {
      rwa_texture_destroy(texture);
      return NULL;
   }
   return texture;''','''   bool pulled=buffer_mirror_pull(source);
   uint64_t stamp=pulled ? source->mirror_hash : 0;
   if (buffer_texture_upload(backing, why, why_size) != 0) {
      rwa_texture_destroy(texture);
      return NULL;
   }
   struct pkx_surface_record *rec=pkx_record(backing);
   if (pkx_glide_prime(&rec->state,source,backing,pulled,stamp)) {
      rec->glide_initial=true;
      pkx_glide_add(10,1);
   }
   return texture;''')
    mark='         if (stats) stats[6]+=buffer_texture_span(pin->b);'
    edit(tex,mark,'''         if (r->glide_initial) {
            pkx_glide_add(11,1);
            r->glide_initial=false;
         }
'''+mark)


def metal(src):
    bridge=src/'annibalemetal_mesa.inc'
    a='    void (*pkx_buffer_use)(struct rwa_buffer *,unsigned);'
    b='    *(void **)&mesa.pkx_buffer_use=dlsym(mesa.handle,"rwa_pkx_buffer_use");'
    patch(bridge,[(a,a+'''
    void (*pkx_glide)(uint64_t *,unsigned);
    int (*pkx_glide_seed)(struct rwa_buffer *,void *,void *,size_t);'''),
                  (b,b+'''
    *(void **)&mesa.pkx_glide=dlsym(mesa.handle,"rwa_pkx_glide");
    *(void **)&mesa.pkx_glide_seed=dlsym(mesa.handle,"rwa_pkx_glide_seed");''')])
    buf=src/'annibalemetal_buffer_pipeline.inc'
    original='''\tif (own != NULL)
\t\t_mesa = own, _owner = device, _length = length, _contents = (void *)bytes;
\telse if (bytes != NULL && _contents != NULL)
\t\tmemcpy(_contents, bytes, length);
\tif (own == NULL && _mesa != NULL && mesa.buffer_set_mirror != NULL) mesa.buffer_set_mirror(_mesa, (void *)bytes);
\t_callerBytes = (void *)bytes;
    if (!own && _mesa && _callerBytes && mesa.pkx_buffer_use && !strcmp(getprogname(),"backboardd"))
        mesa.pkx_buffer_use(_mesa,1);'''
    patch(buf,[(original,'''    const char *role=getprogname();
    bool track=role && (!strcmp(role,"backboardd") || !strcmp(role,"iconservicesagent"));
    if (own != NULL) {
        _mesa = own, _owner = device, _length = length, _contents = (void *)bytes;
    } else {
        int seeded=0;
        if (track && bytes && _contents && _mesa && mesa.buffer_set_mirror && mesa.pkx_glide_seed)
            seeded=mesa.pkx_glide_seed(_mesa,(void *)bytes,_contents,length);
        if (seeded<0) { [self release]; return nil; }
        if (!seeded) {
            if (bytes && _contents) memcpy(_contents,bytes,length);
            if (_mesa && mesa.buffer_set_mirror) mesa.buffer_set_mirror(_mesa,(void *)bytes);
        }
    }
    _callerBytes = (void *)bytes;
    if (!own && _mesa && _callerBytes && mesa.pkx_buffer_use && track)
        mesa.pkx_buffer_use(_mesa,1);''')])
    sample=src/'pagani_tempo_timing.inc'
    mark='    close(fd);'
    patch(sample,[('    uint64_t commits,encode,refresh,flush,front,fence,draw,uploads,hits,selected,full;',
                   '    uint64_t commits,encode,refresh,flush,front,fence,draw,uploads,hits,selected,full;\n'
                   '    uint64_t slow,slow_refresh,slow_draw,slow_mutex;'),
                  ('    if (!s.commits && !s.fence && !compile && !any) return;',
                   '''    uint64_t g[12]={0};
    if (mesa.pkx_glide) mesa.pkx_glide(g,12);
    if (!s.commits && !s.fence && !compile && !any && !g[8] && !g[10]) return;'''),
                  (mark,'''    if (mesa.pkx_glide) {
        pkx_mtl_line(fd,"read",token,end,g[0]>>10,g[1]>>10,g[2],g[3]>>10);
        pkx_mtl_line(fd,"state",token,end,g[4],g[5],g[6],g[7]);
        pkx_mtl_line(fd,"seed",token,end,g[8],g[9]>>10,g[10],g[11]);
    }
    pkx_mtl_line(fd,"late",token,end,s.slow,s.slow_refresh,s.slow_draw,s.slow_mutex);
'''+mark)])
    patch(src/'annibalemetal_timing.inc',[
        ('                 bool compute,bool scoped)','                 bool compute,bool scoped,uint64_t mutex_us)'),
        ('    pkx_mtl.draw+=draw;','''    pkx_mtl.draw+=draw;
    if (encode_us+flush_us>RW_TIMING_FRAME_US) {
        pkx_mtl.slow++;
        pkx_mtl.slow_refresh+=refresh_us;
        pkx_mtl.slow_draw+=draw;
        pkx_mtl.slow_mutex+=mutex_us;
    }''')])
    patch(src/'annibalemetal_commandbuffer_submit.inc',[
        ('    pthread_mutex_lock(&rw_commit_lock);',
         '''    uint64_t glide_begin=mach_absolute_time();
    pthread_mutex_lock(&rw_commit_lock);
    uint64_t glide_mutex=rw_ticks_us(mach_absolute_time()-glide_begin);'''),
        ('_pkxUploads,_pkxCompute,pkx_scoped);','_pkxUploads,_pkxCompute,pkx_scoped,glide_mutex);')])
