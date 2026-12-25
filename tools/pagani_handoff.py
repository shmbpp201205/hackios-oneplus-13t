"""Four-core startup trial. Apply after the stride counters in the test tree."""
from pathlib import Path
import shutil


def configure(tree,edit,*,relay=False):
    kit=tree/'iokit/Kernel'
    fb=kit/'MiniIOMobileFramebuffer.cpp'
    shutil.copyfile(Path(__file__).with_suffix('.h'),kit/'pagani_handoff.h')
    anchor='extern "C" uint64_t pkx_stride_io[17];'
    edit(fb,anchor,anchor+'''
#include "pagani_handoff.h"
extern "C" uint64_t pkx_handoff[5];''')
    anchor='/* the bottom layer taken away: nothing is shown, the screen is black */'
    edit(fb,anchor,'''/* The previous direct frame was copied into the RAM backbuffer above.
             * Only skip its clear. All swap accounting, presentation, surface
             * releases, and later display requests still run as usual. */
            if (!layer && (set&1) && fGraphics && !fOver && !fComposing &&
                fBase && fBackBuffer && fBackBuffer!=fBase && !fFlipCount &&
                !hakios_backlight_soft() && hakios_backlight_dim()>=256 &&
                pkx_boot_window(fSwapsShown,pkx_native_count,
                    (unsigned)__atomic_load_n(&pkx_handoff[0],__ATOMIC_RELAXED),
                    micros(began),__atomic_load_n(&pkx_press_us,__ATOMIC_ACQUIRE),fPKXDirect)) {
                bool empty=true;
                for (unsigned j=0;j<SWAP_LAYERS;j++)
                    if (surfaces[j] || swapWord(swap,SWAP_SURFACE(j))) empty=false;
                if (empty && pkx_boot_pixels(fBackBuffer,fPanelWidth,fPanelHeight,fRowBytes)) {
                    __atomic_fetch_add(&pkx_handoff[0],1,__ATOMIC_RELAXED);
                    continue;
                }
            }
            '''+anchor)
    ap=tree/'apfs_rw.c'
    anchor='uint64_t pkx_stride_io[17];'
    edit(ap,anchor,anchor+'''
uint64_t pkx_handoff[5];
static thread_t pkx_periodic;
#define PKX_HOFF(k,n) __atomic_fetch_add(&pkx_handoff[k],(uint64_t)(n),__ATOMIC_RELAXED)''')
    edit(ap,'uint64_t values[18];','uint64_t values[23];')
    anchor='values[17]=vm_page_free_count;'
    edit(ap,anchor,anchor+'''
    for (unsigned i=0;i<5;i++) values[18+i]=__atomic_load_n(&pkx_handoff[i],__ATOMIC_RELAXED);''')
    # Only attribute synchronous callbacks on the periodic committer itself.
    # Exclude the final return-time push and pageouts on unrelated workers.
    anchor='(void)rw_commit(rm, true);'
    edit(ap,anchor,'''uint64_t pkx_begin=mach_absolute_time();
                __atomic_store_n(&pkx_periodic,current_thread(),__ATOMIC_RELEASE);
                '''+anchor+'''
                __atomic_store_n(&pkx_periodic,THREAD_NULL,__ATOMIC_RELEASE);
                PKX_HOFF(3,rw_us(pkx_begin));''')
    anchor='PKX_STRIDE_ADD(5,ap->a_size);'
    edit(ap,anchor,anchor+'''
    if (__atomic_load_n(&pkx_periodic,__ATOMIC_ACQUIRE)==current_thread()) {
        PKX_HOFF(1,ap->a_size);
        PKX_HOFF(2,1);
    }''')
    anchor='(void)ubc_msync(vp, 0, ubc_getsize(vp), NULL, UBC_PUSHDIRTY | UBC_SYNC);'
    edit(ap,anchor,'''int pkx_sync_error=ubc_msync(vp, 0, ubc_getsize(vp), NULL, UBC_PUSHDIRTY | UBC_SYNC);
        if (pkx_sync_error && __atomic_load_n(&pkx_periodic,__ATOMIC_ACQUIRE)==current_thread())
            PKX_HOFF(4,1);''')
    if relay:
        ufs=tree/'ufs.c'
        edit(ufs,'#include "pagani_pages.h"','#define PKX_RELAY 1\n#include "pagani_pages.h"')
        anchor='if (metric==1) return __atomic_load_n(&pkx_reads.hits,__ATOMIC_RELAXED);'
        edit(ufs,anchor,anchor+'''
    if (metric==3) return __atomic_load_n(&pkx_pages.ahead_hits,__ATOMIC_RELAXED);''')
        edit(fb,'#include "pagani_handoff.h"','''#define PKX_RELAY 1
#include "pagani_handoff.h"
static unsigned pkx_logo_checks;''')
        anchor='if (empty && pkx_boot_pixels(fBackBuffer,fPanelWidth,fPanelHeight,fRowBytes)) {'
        edit(fb,anchor,'''__atomic_fetch_or(&pkx_logo_checks,empty ? 3u : 1u,__ATOMIC_RELAXED);
                '''+anchor)
        edit(fb,r'PKX-PERF repeat n=%llu next=%llu\n",',
             r'PKX-PERF repeat n=%llu next=%llu logo=%u ahead=%u\n",')
        anchor='__atomic_load_n(&pkx_repeats[1],__ATOMIC_RELAXED));'
        edit(fb,anchor,anchor[:-2]+''',
        __atomic_load_n(&pkx_logo_checks,__ATOMIC_RELAXED),pkx_read_count(3));''')
