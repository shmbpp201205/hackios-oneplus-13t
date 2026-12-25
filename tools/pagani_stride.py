"""PKX110 five-core trial. Measurements leave the filesystem operations intact."""
from pathlib import Path
import shutil


def configure(tree, edit):
    sh = Path(__file__).with_name('pagani_stride_events.h')
    shutil.copyfile(sh,tree/sh.name)
    loader = tree/'loader_return.c'
    anchor = 'static bool\nloader_keep_wanted(const char *line)\n{'
    edit(loader,anchor,'''#include "pagani_stride_events.h"
uint32_t pkx_event_rows[PKX_EVENT_ROWS][8];
unsigned pkx_event_count;
'''+anchor+'''
    if (line[0]=='P' && !os_atomic_load(&loader_log_lock_broken,relaxed)) {
        unsigned n=__atomic_load_n(&pkx_event_count,__ATOMIC_RELAXED);
        uint32_t row[8]={0};
        if (n<PKX_EVENT_ROWS && pkx_event_parse(line,row)) {
            uint64_t ns;
            absolutetime_to_nanoseconds(mach_absolute_time(),&ns);
            row[7]=(uint32_t)(ns/1000000);
            __builtin_memcpy(pkx_event_rows[n],row,sizeof(row));
            __atomic_store_n(&pkx_event_count,n+1,__ATOMIC_RELEASE);
        }
    }''')
    ap=tree/'apfs_rw.c'
    anchor='static uint64_t pkx_queue[16];'
    edit(ap,anchor,'''#include "pagani_stride_events.h"
extern uint32_t pkx_event_rows[PKX_EVENT_ROWS][8];
extern unsigned pkx_event_count;
static int pkx_events(struct sysctl_oid *oidp, void *arg1, int arg2, struct sysctl_req *req)
{
    (void)oidp; (void)arg1; (void)arg2;
    unsigned n=__atomic_load_n(&pkx_event_count,__ATOMIC_ACQUIRE);
    if (n>PKX_EVENT_ROWS) return EINVAL;
    return SYSCTL_OUT(req,pkx_event_rows,n*sizeof(pkx_event_rows[0]));
}
SYSCTL_PROC(_kern, OID_AUTO, pkx_stride_events, CTLTYPE_OPAQUE | CTLFLAG_RD | CTLFLAG_LOCKED,
    NULL, 0, pkx_events, "S,pkx_stride_events", "Numeric UI trial milestones");
uint64_t pkx_stride_io[17];
#define PKX_STRIDE_ADD(k,v) __atomic_fetch_add(&pkx_stride_io[k],(uint64_t)(v),__ATOMIC_RELAXED)
static int pkx_stride_info(struct sysctl_oid *oidp, void *arg1, int arg2, struct sysctl_req *req)
{
    (void)oidp; (void)arg1; (void)arg2;
    extern unsigned int vm_page_free_count;
    uint64_t values[18];
    for (unsigned i=0;i<17;i++) values[i]=__atomic_load_n(&pkx_stride_io[i],__ATOMIC_RELAXED);
    values[17]=vm_page_free_count;
    return SYSCTL_OUT(req,values,sizeof(values));
}
SYSCTL_PROC(_kern, OID_AUTO, pkx_stride_info, CTLTYPE_OPAQUE | CTLFLAG_RD | CTLFLAG_LOCKED,
    NULL, 0, pkx_stride_info, "S,pkx_stride_info", "Pageout, strategy and device counters");
'''+anchor)
    anchor='__atomic_fetch_add(&pkx_io[k],(uint64_t)(uio_offset(uio)-off),__ATOMIC_RELAXED);'
    edit(ap,anchor,anchor+'\n        PKX_STRIDE_ADD(4,uio_offset(uio)-off);')
    anchor='int error = buf_strategy(node->n_mount->rm_devvp, ap);'
    edit(ap,anchor,'''if (!(buf_flags(ap->a_bp)&B_READ)) {
        /* Direct-mapped fingerprint of the last submitted file, block and length.
         * Approximate reuse, never a comparison of contents or an I/O decision. */
        static uint64_t seen[4096];
        uint64_t size=buf_count(ap->a_bp);
        uint64_t key=(node->n_id*0x9e3779b97f4a7c15ULL) ^
            ((uint64_t)buf_lblkno(ap->a_bp)*0xbf58476d1ce4e5b9ULL) ^ size;
        unsigned slot=(unsigned)((key^(key>>32))&4095);
        PKX_STRIDE_ADD(0,size);
        PKX_STRIDE_ADD(1,1);
        if (buf_flags(ap->a_bp)&B_ASYNC) PKX_STRIDE_ADD(2,size);
        if (key && __atomic_exchange_n(&seen[slot],key,__ATOMIC_RELAXED)==key)
            PKX_STRIDE_ADD(3,size);
    }
    '''+anchor)
    anchor='return cluster_pageout(vp, ap->a_pl, ap->a_pl_offset, ap->a_f_offset, (int)ap->a_size, filesize, ap->a_flags);'
    edit(ap,anchor,'''PKX_STRIDE_ADD(5,ap->a_size);
    if (hakios_vm_privileged()) PKX_STRIDE_ADD(6,ap->a_size);
    int pkx_result='''+anchor[7:]+'''
    if (pkx_result) PKX_STRIDE_ADD(7,1);
    return pkx_result;''')
    ufs=tree/'ufs.c'
    anchor='uint64_t pkx_perf[20];'
    edit(ufs,anchor,anchor+'\nextern uint64_t pkx_stride_io[17];')
    for rw,k in [('write',8),('read',9)]:
        anchor=f'os_atomic_add(&ufs_var_{rw}_bytes, len, relaxed);'
        edit(ufs,anchor,anchor+f'\n        __atomic_fetch_add(&pkx_stride_io[{k}],len,__ATOMIC_RELAXED);')
    anchor='__atomic_fetch_add(&pkx_perf[part?5:4],lock_ns/1000,__ATOMIC_RELAXED);'
    edit(ufs,anchor,anchor+'''
    if (lock_ns>=8000000) {
        if (!part) __atomic_fetch_add(&pkx_stride_io[10],1,__ATOMIC_RELAXED);
        __atomic_fetch_add(&pkx_stride_io[part?12:11],lock_ns/1000,__ATOMIC_RELAXED);
    }''')
    fb=tree/'iokit/Kernel/MiniIOMobileFramebuffer.cpp'
    anchor='extern "C" uint64_t pkx_perf[20];'
    edit(fb,anchor,anchor+'\nextern "C" uint64_t pkx_stride_io[17];')
    anchor='if (layer==0 && (set&1) && fGraphics && !fOver && !pkx_native_count) PKX_SUM(14,1);'
    edit(fb,anchor,anchor+'''
            if (fSwapsShown<64 && layer==0 && (set&1) && fGraphics && !fOver)
                __atomic_fetch_add(&pkx_stride_io[14],1,__ATOMIC_RELAXED);''')
    anchor='if (scanned == NULL && !pkx_native) {\n\t\tcopyBackBuffer();'
    edit(fb,anchor,'''if (fSwapsShown<64)
        __atomic_fetch_add(&pkx_stride_io[13],1,__ATOMIC_RELAXED);
    if (scanned == NULL && !pkx_native) {
        /* Observe only the regular RAM copy source before it is presented.
         * No panel reads, modified pixels or deferred blanking. */
        if (fSwapsShown<64 && fGraphics && fBackBuffer && fBackBuffer!=fBase &&
            fPanelHeight==2640 && fPanelWidth==1216 && fRowBytes==4864) {
            unsigned lit=0;
            for (unsigned y=0;y<16;y++) for (unsigned x=0;x<16;x++) {
                const uint8_t *v=fBackBuffer+((2*y+1)*2640/32)*4864+((2*x+1)*1216/32)*4;
                lit+=(v[0]|v[1]|v[2])>=16;
            }
            __atomic_fetch_add(&pkx_stride_io[lit?16:15],1,__ATOMIC_RELAXED);
        }
        copyBackBuffer();''')
