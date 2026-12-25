"""Apply only to the manual demand build after cadence."""
import shutil


def display_wait(kit, edit):
    wait=kit/'AnnibaleGPUWait.inc'
    edit(wait,'short_waits < 8','short_waits < 32')
    edit(wait,'limit = 500;', 'limit = 250;')


def configure(root, board, tree, edit):
    ufs = tree/'ufs.c'
    shutil.copyfile(board/'ufs.c', ufs)
    shutil.copyfile(root/'tools/pagani_demand.h', tree/'pagani_demand.h')
    edit(ufs, 'static int\nufs_request(', '''#include "pagani_demand.h"
static struct pkx_read_cache pkx_reads;
static unsigned pkx_completions;
unsigned pkx_read_count(unsigned metric);
unsigned pkx_read_count(unsigned metric)
{
    if (metric==1) return __atomic_load_n(&pkx_reads.hits,__ATOMIC_RELAXED);
    if (metric==2) return __atomic_load_n(&pkx_reads.extended,__ATOMIC_RELAXED);
    return __atomic_load_n(&pkx_completions,__ATOMIC_RELAXED);
}
static int
ufs_request(''')
    edit(ufs, 'ufs_requests++;', 'ufs_requests++;\n\t__atomic_fetch_add(&pkx_completions,1,__ATOMIC_RELAXED);')
    edit(ufs, 'static int\nufs_read_mailbox(', '''static int pkx_fetch(uint64_t first, unsigned count, uint8_t *dst)
{
    return ufs_request(BLOCK_OP_READ,0,first,count,dst,NULL);
}
static int
ufs_read_mailbox(''')
    edit(ufs, 'ufs_seq = ufs_page->answer.answered;', '''/* Only the single read-only DSU partition advertised by this loader. */
    if (ufs_parts==1 && ufs_page->part[0].flags==2 && !ufs_page->write_part_plus_one &&
        ufs_page->part[0].block_size==PKX_BLOCK && ufs_buffer_size>=PKX_BLOCK*PKX_SPAN &&
        !strncmp((const char *)ufs_page->part[0].name,"dsu",4))
        pkx_reads.bytes=kalloc_data(PKX_STORAGE,Z_WAITOK);
    ufs_seq = ufs_page->answer.answered;''')
    edit(ufs, 'if (skip == 0 && take == count * nbs) {', '''if (pkx_reads.bytes && !part && !ufs_dead && !ufs_closing &&
            !skip && count<=PKX_SPAN && take==count*nbs) {
            error=pkx_small_read(&pkx_reads,ufs_page->part[0].blocks,first,(unsigned)count,dst,pkx_fetch);
        } else if (skip == 0 && take == count * nbs) {''')
    kit=tree/'iokit/Kernel'
    display_wait(kit,edit)
    # Retain the same CIVAC operations and the trailing system barrier.
    gmu=tree/'bsd/dev/adreno8/adreno8_gmu.c'
    loop='for (vm_offset_t line = start & ~(vm_offset_t)63; line < start + size; line += 64) {'
    edit(gmu, loop, '#pragma clang loop unroll_count(8)\n\t'+loop)
    fb=kit/'MiniIOMobileFramebuffer.cpp'
    edit(fb,'static pkx_wait_sum pkx_wait_rows[2];','''static pkx_wait_sum pkx_wait_rows[2];
extern "C" unsigned pkx_read_count(unsigned);
static unsigned pkx_io_bins[4];''')
    edit(fb,'    pkx_present_sample(&pkx_pace,pkx_last_us,','''    static unsigned last_read;
    unsigned reads=pkx_read_count(0);
    uint64_t prev=pkx_pace.prev;
    unsigned before=pkx_pace.drag.count+pkx_pace.release.count;
    pkx_present_sample(&pkx_pace,pkx_last_us,''')
    edit(fb,'    }\n    if (pkx_pace.drag.count>previous_drag) {','''    if (pkx_pace.drag.count+pkx_pace.release.count>before) {
        unsigned idx=(reads!=last_read ? 2u : 0u)+(pkx_last_us-prev>=25000);
        __atomic_fetch_add(&pkx_io_bins[idx],1,__ATOMIC_RELAXED);
    }
    if (pkx_pace.prev!=prev) last_read=reads;
    }
    if (pkx_pace.drag.count>previous_drag) {''')
    anchor='    if (pkx_pace.sequence) pkx_write_times("drag",&pkx_pace.drag);'
    edit(fb,anchor,r'''    unsigned bins[4];
    for (unsigned i=0;i<4;++i) bins[i]=__atomic_load_n(&pkx_io_bins[i],__ATOMIC_RELAXED);
    adreno8_say("PKX-ART warm io %u,%u,%u,%u,%u,%u,%u\n",pkx_read_count(0),pkx_read_count(1),
        pkx_read_count(2),bins[0],bins[1],bins[2],bins[3]);
'''+anchor)
