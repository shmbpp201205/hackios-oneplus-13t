"""Compare independent Metal inputs in parallel without mapping guest pages."""
from pathlib import Path
from pagani_mirror import patch
import sys


def air(path,lanes):
    assert lanes in (2,3)
    header=Path(__file__).with_suffix('.h').read_text().replace('#pragma once','')
    body=path.read_text()
    group=body[body.index("   uint64_t pull_start=stats"):body.index("   if (stats) stats[5]+=")]
    assert group.count("buffer_mirror_pull(src)")==1
    assert "RWA_LOCKED;" in body[body.index("struct pkx_bindings *set,struct rwa_device"):body.index(group)]
    begin=group.index('   for (unsigned i=0; i<n; i++) {')
    end=group.index('      bool match=false;')
    prefix=group[begin:end]
    assert 'pkx_contains(set,pin->src)' in prefix and 'pin->b->source' in prefix
    # Use the very same binding predicate as upload, and complete all
    # comparisons before any of the original (serial) guarded copies.
    anchor='   /* Pass 2: every referenced texture, view and direct buffer. */'
    code=r'''   static struct pkx_batch jobs;
   unsigned accepted=0,position=0;
   if (stats && n>=2 && n<=PKX_JOB_LIMIT) {
      pkx_begin_jobs(&jobs);
'''+prefix+r'''      if (src!=pin->src || src->pkx_retained || src->pkx_owner!=PKX_SOLE ||
          !src->map || !src->mirror || !src->mirror_hashed || pin->b->written) continue;
      pkx_add_job(&jobs,i,src->mirror,src->size,src->mirror_hash);
   }
      if (jobs.n>=2 && jobs.bytes>=2u*1024u*1024u) {
         dispatch_apply_f(PKX_LANES,DISPATCH_APPLY_AUTO,&jobs,pkx_batch_worker);
         accepted=jobs.n;
         stats[20]+=jobs.bytes;
         stats[21]++;
      }
      pkx_end_jobs(&jobs,&pkx_main_reader);
   }
'''
    patch(path,[
        ('#undef PKX_MIRROR_CHUNK','#undef PKX_MIRROR_CHUNK\n#include <dispatch/dispatch.h>\n'
         +f'#define PKX_LANES {lanes}\n'+header),
        (anchor,code+anchor),
        ('      pkx_record(pin->b)->readable=match || buffer_mirror_pull(src);',
         '''      if (position<accepted && jobs.job[position].slot==i) {
         const struct pkx_job *j=&jobs.job[position++];
         match=j->same && src==pin->src && src->pkx_owner==PKX_SOLE &&
               src->map && src->mirror && src->mirror_hashed && !pin->b->written &&
               j->size==src->size && j->previous==src->mirror_hash;
      }
      pkx_record(pin->b)->readable=match || buffer_mirror_pull(src);''')])


def metal(src):
    patch(src/'annibalemetal_commandbuffer_submit.inc',[
        ('static uint64_t pkx_stats[20];','static uint64_t pkx_stats[22];'),
        ('retry=%u fail=%u\\n','retry=%u fail=%u par=%u batch=%u\\n'),
        ('(unsigned)pkx_stats[18],(unsigned)pkx_stats[19]);',
         '''(unsigned)pkx_stats[18],(unsigned)pkx_stats[19],
                        (unsigned)(pkx_stats[20]/1024/pkx_live_count),(unsigned)pkx_stats[21]);''')])


if __name__=='__main__':
    if sys.argv[1]=='air':
        air(Path(sys.argv[2]),int(sys.argv[3]))
    elif sys.argv[1]=='metal':
        metal(Path(sys.argv[2]))
    else:
        raise SystemExit(2)
