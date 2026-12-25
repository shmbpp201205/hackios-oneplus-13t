"""Reuse read-only mirror comparisons within one AIR refresh."""
from pathlib import Path


def air(src,edit):
    tex=src/'compiler/air/air_metal_texture.inc'
    header=Path(__file__).with_suffix('.h').read_text().replace('#pragma once','')
    text=tex.read_text()
    for required in ('#define PKX_MIRROR_CHUNK (32u*1024u)','#define PKX_LANES 4',
                     'src!=pin->src || src->pkx_retained || src->pkx_owner!=PKX_SOLE',
                     'pkx_add_job(&jobs,i,src->mirror,src->size,src->mirror_hash);',
                     'if (position<accepted && jobs.job[position].slot==i)',
                     'dispatch_apply_f(PKX_LANES,DISPATCH_APPLY_AUTO,&work,pkx_slice_worker);'):
        if text.count(required)!=1:
            raise ValueError('Review protected comparison path: '+required)

    # Hash the scratch block only after a complete VM read. If the first
    # attempt required a retry at page granularity, keep the streaming path.
    edit(tex,'''    XXH3_INITSTATE(&state);
    if (!from || !stamp || XXH3_64bits_reset(&state)!=XXH_OK) return false;''',
         '''    if (!from || !stamp) return false;
    if (!size) { *stamp=XXH3_64bits(block,0); return true; }''')
    update='        if (XXH3_64bits_update(&state,block,n)!=XXH_OK) return false;'
    edit(tex,update,'''        if (!off) {
            if (n==size && limit==PKX_MIRROR_CHUNK) {
                *stamp=XXH3_64bits(block,n);
                if (into) memcpy(into,block,n);
                pkx_glide_add(2,1);
                return true;
            }
            XXH3_INITSTATE(&state);
            if (XXH3_64bits_reset(&state)!=XXH_OK) return false;
        }
'''+update)
    edit(tex,'struct pkx_piece {',header+'\nstruct pkx_piece {')
    edit(tex,'    unsigned first[PKX_JOB_LIMIT],count;',
         '''    unsigned first[PKX_JOB_LIMIT],count,merged;
    bool shared[PKX_JOB_LIMIT];''')
    edit(tex,'    s->count=0;', '''    struct pkx_glide_index index={0};
    s->merged=s->count=0;''')
    anchor='        if (n>PKX_SLICE_LIMIT-s->count) return false;'
    edit(tex,anchor,'''        unsigned first=pkx_glide_first(&index,b,j);
        s->shared[j]=first!=j;
        if (first!=j) {
            s->first[j]=s->first[first];
            s->merged++;
            continue;
        }
'''+anchor)
    # One two-piece image with an alias has count==n. The original flat
    # worker would incorrectly process both jobs as single pieces.
    edit(tex,'if (s->count==b->n) {','if (!s->merged && s->count==b->n) {')
    edit(tex,'if (s->count==b->n) return 0;',
         'if (!s->merged && s->count==b->n) return 0;\n    uint64_t saved=0;')
    anchor='        if (n>1 && job->same) bytes+=job->size;\n    }\n    return bytes;'
    edit(tex,anchor,'''        if (s->shared[j] && ok) saved+=job->size;
        if (n>1 && job->same) bytes+=job->size;
    }
    if (saved) pkx_glide_add(0,saved);
    return bytes;''')

    edit(tex,'   if (stats && n>=2 && n<=PKX_JOB_LIMIT) {',
         '''   const bool collect=stats && n && n<=PKX_JOB_LIMIT;
   if (collect) {''')
    edit(tex,'if (jobs.n>=2 && jobs.bytes>=2u*1024u*1024u) {',
         'if (pkx_glide_parallel(&jobs)) {')
    edit(tex,'            stats[23]+=work.count-jobs.n;',
         '''            stats[23]+=work.count+work.merged-jobs.n;
            pkx_glide_add(3,jobs.bytes);
            if (jobs.n==1) pkx_glide_add(1,jobs.bytes);''')
    # Keep source pointers through the serial recheck, then erase them
    # before uploads. A failed or changed comparison calls the old reader.
    edit(tex,'      pkx_end_jobs(&jobs,&pkx_main_reader);\n','')
    edit(tex,'match=j->same && src==pin->src && src->pkx_owner==PKX_SOLE &&',
         '''match=j->same && src==pin->src && !src->pkx_retained &&
               j->from==src->mirror && src->pkx_owner==PKX_SOLE &&''')
    anchor='   if (stats) stats[5]+=mach_absolute_time()-pull_start;'
    edit(tex,anchor,'   if (collect) pkx_end_jobs(&jobs,&pkx_main_reader);\n'+anchor)
