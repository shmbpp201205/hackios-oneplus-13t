"""Instrumentation and immutable reads for the temporary latency build only."""
from pathlib import Path
import shutil

def configure(tree,edit):
    ufs=tree/'ufs.c';fb=tree/'iokit/Kernel/MiniIOMobileFramebuffer.cpp'
    shutil.copyfile(Path(__file__).with_name('pagani_pages.h'),tree/'pagani_pages.h')
    edit(ufs,'SYSCTL_DECL(_kern_hakios);','''SYSCTL_DECL(_kern_hakios);
#include "pagani_pages.h"
static struct pkx_pages pkx_pages;
uint64_t pkx_perf[20];
static int pkx_stats(struct sysctl_oid *oidp, void *arg1, int arg2, struct sysctl_req *req) {
    (void)oidp; (void)arg1; (void)arg2;
    uint64_t values[20];
    for(unsigned i=0;i<20;i++) values[i]=__atomic_load_n(&pkx_perf[i],__ATOMIC_RELAXED);
    return SYSCTL_OUT(req,values,sizeof(values));
}
SYSCTL_PROC(_kern_hakios, OID_AUTO, pkx_latency, CTLTYPE_OPAQUE | CTLFLAG_RD | CTLFLAG_LOCKED,
            NULL, 0, pkx_stats, "S,pkx_latency", "PKX110 cumulative timing counters");''')
    edit(ufs,'ufs_dead = true;', '__atomic_store_n(&ufs_dead,true,__ATOMIC_RELEASE);')
    edit(ufs,'ufs_closing = true;', '__atomic_store_n(&ufs_closing,true,__ATOMIC_RELEASE);')
    edit(ufs,'ufs_seq = ufs_page->answer.answered;', '''pkx_pages.data=kalloc_data(PKX_PAGE_BYTES*PKX_PAGE_SLOTS,Z_WAITOK);
    ufs_seq = ufs_page->answer.answered;''')
    edit(ufs,'ufs_wait_us += ns / 1000;', '''ufs_wait_us += ns / 1000;
        __atomic_fetch_add(&pkx_perf[op==BLOCK_OP_WRITE?3:part?2:1],ns/1000,__ATOMIC_RELAXED);''')
    edit(ufs,'error = ufs_read_mailbox(part, offset, dst, len);','''bool immutable=part==0 && len && len<=65536 && !((offset|len)&4095) &&
        offset<ufs_part_bytes(0) && len<=ufs_part_bytes(0)-offset &&
        !__atomic_load_n(&ufs_dead,__ATOMIC_ACQUIRE) && !__atomic_load_n(&ufs_closing,__ATOMIC_ACQUIRE);
    if (immutable && pkx_pages_transfer(&pkx_pages,offset>>12,(unsigned)(len>>12),dst,0)) {
        __atomic_fetch_add(&pkx_perf[0],1,__ATOMIC_RELAXED);
        return 0;
    }
    error = ufs_read_mailbox(part, offset, dst, len);
    if (!error && immutable) pkx_pages_transfer(&pkx_pages,offset>>12,(unsigned)(len>>12),dst,1);''')
    edit(ufs,'lck_mtx_lock(&ufs_lock);\n\tif (ufshc_list_in()) {\n\t\t/* this kernel\'s own transfer list', '''uint64_t lock_start=mach_absolute_time(), lock_ns;
    lck_mtx_lock(&ufs_lock);
    absolutetime_to_nanoseconds(mach_absolute_time()-lock_start,&lock_ns);
    __atomic_fetch_add(&pkx_perf[part?5:4],lock_ns/1000,__ATOMIC_RELAXED);
    if (ufshc_list_in()) {
        /* this kernel's own transfer list''')
    edit(fb,'static unsigned pkx_io_bins[4];','''static unsigned pkx_io_bins[4];
extern "C" uint64_t pkx_perf[20];
#define PKX_SUM(i,n) __atomic_fetch_add(&pkx_perf[i],(uint64_t)(n),__ATOMIC_RELAXED)''')
    edit(fb,'/* the bottom layer taken away: nothing is shown, the screen is black */','''if (layer==0 && (set&1) && fGraphics && !fOver && !pkx_native_count) PKX_SUM(14,1);
            /* the bottom layer taken away: nothing is shown, the screen is black */''')
    edit(fb,'const uint8_t *pixels=s->pixels();','''const uint8_t *pixels=s->pixels();
                if (pkx_native_count<48) {
                    unsigned lit=0;
                    for(unsigned y=0;y<16;y++) for(unsigned x=0;x<16;x++) {
                        const uint8_t *v=pixels+((2*y+1)*fPanelHeight/32)*fRowBytes+((2*x+1)*fPanelWidth/32)*4;
                        lit+=(v[0]|v[1]|v[2])>=16;
                    }
                    if (!lit) PKX_SUM(15,1);
                    if (!pkx_native_count) PKX_SUM(16,pkx_copy_begin);
                    if (lit && !__atomic_load_n(&pkx_perf[17],__ATOMIC_RELAXED)) PKX_SUM(17,pkx_copy_begin);
                }''')
    edit(fb,'pkx_physical_fence=pkx_waited[0].fence;', '''pkx_physical_fence=pkx_waited[0].fence;
        static uint64_t last_present;
        PKX_SUM(6,1);
        uint64_t gap=pkx_last_us-last_present, gpu_us=micros(ready-pkx_gpu_start), copy_us=micros(drawn-shown);
        if (last_present && gap>=25000 && gap<=250000) {
            PKX_SUM(7,1); PKX_SUM(8,gap); PKX_SUM(9,gpu_us); PKX_SUM(10,copy_us);
            PKX_SUM(11,micros(pkx_gpu_start-pkx_start)); PKX_SUM(12,micros(shown-ready));
            if (gpu_us>=gap/2) PKX_SUM(13,1);
        }
        last_present=pkx_last_us;
        PKX_SUM(18,gpu_us); PKX_SUM(19,copy_us);''')
