"""Bound the tail of the read-only comparisons in a backboardd commit."""
from pathlib import Path
import sys
from pagani_mirror import patch


def dock_log(tree,edit):
    # The loader has a fixed 980-byte FX pool. Save all fourteen
    # measurements in order without consuming space for repeated keys.
    fb=tree/"iokit/Kernel/MiniIOMobileFramebuffer.cpp"
    for name in ("dock","later"):
        key="PKX-FX "+name+" "
        fields="n g m d b w f j rep lo hi dt r s".split()
        edit(fb,key+" ".join(f+"=%u" for f in fields)+r"\n",
             key+",".join(["%u"]*len(fields))+r"\n")


def air(path):
    body=path.read_text()
    # Every producer and consumer of a live mirror must agree on the
    # fingerprint. Nothing outside this translation unit sees it.
    for anchor in ('   buffer->mirror_hash = h;','         src->mirror_hash = h;',
                   'uint64_t current=XXH3_64bits(src->mirror,src->size);',
                   'uint64_t pull_start=stats ? mach_absolute_time() : 0;'):
        if body.count(anchor)!=1:
            raise ValueError("Review AIR mirror lifecycle: "+anchor)
    header=Path(__file__).with_suffix(".h").read_text().replace("#pragma once","")
    start="static bool\nmirror_read("
    old='''         dispatch_apply_f(PKX_LANES,DISPATCH_APPLY_AUTO,&jobs,pkx_batch_worker);
         accepted=jobs.n;
         stats[20]+=jobs.bytes;
         stats[21]++;'''
    patch(path,[
        ('#define PKX_LANES 3','#define PKX_LANES 4'),
        (start,header+"\n"+start),
        ('return pkx_read_mirror(from,size,hash,into);',
         'return pkx_sliced_read(from,size,hash,into);'),
        ('src==pin->src && src->pkx_retained && src->pkx_owner==PKX_SOLE &&',
         'src==pin->src && src->pkx_retained && pkx_parts(src->size)==1 && src->pkx_owner==PKX_SOLE &&'),
        (old,'''         static struct pkx_split work;
         if (pkx_prepare_parts(&work,&jobs)) {
            dispatch_apply_f(PKX_LANES,DISPATCH_APPLY_AUTO,&work,pkx_slice_worker);
            stats[22]+=pkx_finish_parts(&work);
            stats[23]+=work.count-jobs.n;
            accepted=jobs.n;
            stats[20]+=jobs.bytes;
            stats[21]++;
         } else stats[24]++;''')])


def metal(src):
    # Counts for all successful backboardd display commits in two fixed
    # windows, including release animations. Neither is a frame rate.
    file=src/'annibalemetal_commandbuffer_submit.inc'
    head="    static uint64_t pkx_stats[22];"
    mark="        if (sec>=270 && sec<284) pkx_scope_done(2,started);"
    patch(file,[(head,'''    static uint64_t pkx_stats[25];
    const uint64_t pkx_equal_bytes=pkx_stats[22],pkx_parts_before=pkx_stats[23];
    const uint64_t pkx_full_before=pkx_stats[24],pkx_faults_before=pkx_stats[19];'''),
        (mark,r'''        {
            static struct pkx_slice_record {
                uint64_t n,refresh,draws,flush,bytes,extra,lost;
            } totals[2];
            static unsigned printed;
            if ((sec>=112 && sec<128) || (sec>=188 && sec<204)) {
                struct pkx_slice_record *r=totals+(sec>=188);
                ++r->n;
                r->refresh+=refresh_us;
                r->draws+=rw_ticks_us(pkx_encoded-pkx_loop);
                r->flush+=flush_us;
                r->bytes+=pkx_stats[22]-pkx_equal_bytes;
                r->extra+=pkx_stats[23]-pkx_parts_before;
                r->lost+=(pkx_stats[24]-pkx_full_before)+(pkx_stats[19]-pkx_faults_before);
            } else if (sec>=204 && totals[0].n && totals[1].n &&
                       !__atomic_exchange_n(&printed,1,__ATOMIC_RELAXED)) {
                char line[128];
#define PKX_READ_SAMPLE(r) (unsigned)(r).n,(unsigned)((r).refresh/(r).n), \
    (unsigned)((r).draws/(r).n),(unsigned)((r).flush/(r).n), \
    (unsigned)((r).bytes/1024/(r).n),(unsigned)((r).extra/(r).n),(unsigned)(r).lost
                int n=snprintf(line,sizeof line,
                    "PKX-FX slices a=%u,%u,%u,%u,%u,%u,%u b=%u,%u,%u,%u,%u,%u,%u\n",
                    PKX_READ_SAMPLE(totals[0]),PKX_READ_SAMPLE(totals[1]));
#undef PKX_READ_SAMPLE
                if (n>0 && n<(int)sizeof line) {
                    int fd=open("/dev/console",O_WRONLY|O_NOCTTY);
                    if (fd>=0) { (void)write(fd,line,(size_t)n); close(fd); }
                }
            }
        }
'''+mark)])


if __name__=="__main__":
    {"air":air,"metal":metal}[sys.argv[1]](Path(sys.argv[2]))
