"""Offline preparation of the PKX110 early resource and duplicate-swap trial."""
import plistlib
import shutil
import struct
from pathlib import Path


def catalog_parts(path):
    """Visit the BOM index even on short catalogs. Never read an entire large index."""
    size = path.stat().st_size
    with path.open('rb') as f:
        header = f.read(32)
    if len(header) != 32 or header[:8] != b'BOMStore':
        raise ValueError(path)
    a, n, b, m = struct.unpack('>4I', header[16:])
    if not (n and m and 32 <= min(a,b) and max(a+n,b+m) <= size):
        raise ValueError(path)
    # Use page-aligned spans so the lookup tables share the same pages as CoreUI.
    start = min(a,b) & ~16383
    end = min(size, (max(a+n,b+m)+16383) & ~16383)
    head = min(size, 16384)
    if start <= head:
        return [(0, min(end, 65536))]
    return [(0, head), (start, min(65536, end-start))]


def resources(full, rows):
    from pagani_prefetch import APPS
    catalogs, pngs, names = [], {}, {}
    for name, offset, size, kind in rows:
        if kind != 1 or offset:
            continue
        path = full/name[1:]
        if path.is_symlink() or not path.is_file() or not 0 < size <= path.stat().st_size:
            raise ValueError(name)
        if name.endswith('.car'):
            catalogs.extend((name, pos, length, 1) for pos, length in catalog_parts(path))
        elif name.endswith('.png'):
            pngs[path.parent.stem] = (name, 0, size, 1)
        else:
            catalogs.append((name, 0, min(16384,size), 1))
    if set(pngs) != set(APPS):
        raise ValueError('unexpected stock icon set')
    for app in APPS:
        name = f'/Applications/{app}.app/InfoPlist.loctable'
        path = full/name[1:]
        if path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size <= 262144:
            raise ValueError(name)
        data = path.read_bytes()
        if not data.startswith(b'bplist00') or not {'zh_CN','zh_CN~iphone'}.intersection(plistlib.loads(data)):
            raise ValueError(name)
        names[app] = (name, 0, len(data), 1)
    # Shared resources first, then give each app a chance to warm both its name and art.
    entries = catalogs + [item for app in APPS for item in (pngs[app], names[app])]
    if len(set(entries)) != len(entries) or sum(x[2] for x in entries) > 4*1024**2:
        raise ValueError('unexpected resource footprint')
    return [item for item in rows if item[3] != 1] + entries


def configure(tree, edit):
    """Only the presenter touches the last direct swap. The queue is read under its lock."""
    kit = tree/'iokit/Kernel'
    fb = kit/'MiniIOMobileFramebuffer.cpp'
    shutil.copyfile(Path(__file__).with_suffix('.h'), kit/'pagani_early.h')
    anchor = '#include "pagani_deadline.h"'
    edit(fb, anchor, anchor+'''
#include "pagani_early.h"
static uint64_t pkx_repeats[2];''')
    anchor = 'uint64_t began = mach_absolute_time(), nanos, ready, shown, composed, drawn;'
    edit(fb, anchor, anchor+'''
    static uint32_t lastSid, lastFence;
    bool lone = fPKXDirect && fShowFresh == 1 && surfaces[0] &&
        swapWord(swap,SWAP_SURFACE(0))==surfaces[0]->sid;
    for (unsigned j=1;lone && j<SWAP_LAYERS;++j)
        if (surfaces[j] || swapWord(swap,SWAP_SURFACE(j))) lone=false;''')
    anchor = 'const uint64_t waitStart = mach_absolute_time();'
    edit(fb, anchor, anchor+'''
            bool repeat = lone && !layer && lastSid && lastSid==s->sid &&
                lastFence && lastFence==fShown[slot].drawn;
            if (repeat) __atomic_fetch_add(&pkx_repeats[0],1,__ATOMIC_RELAXED);
            unsigned checkAt = 8334;''')
    anchor = 'unsigned step = pkx_poll_us(micros(mach_absolute_time()-waitStart),polls,SWAP_NEW_MS*1000u);'
    edit(fb, anchor, '''uint64_t spent = micros(mach_absolute_time()-waitStart);
                unsigned step = pkx_poll_us(spent,polls,SWAP_NEW_MS*1000u);
                if (step && repeat && spent>=checkAt) {
                    checkAt=(unsigned)spent+1000;
                    bool newer=false;
                    IOLockLock(fSwapLock);
                    if (fSwapsWaiting==2) {
                        const unsigned next=(fSwapFirst+1)%SWAP_QUEUE;
                        MiniIOSurface *p=fSwapSurfaces[next][0];
                        if (p && fSwapFresh[next]==1 && swapWord(fSwap[next],SWAP_SURFACE(0))==p->sid) {
                            uint32_t id=p->sid, fence=__atomic_load_n(&p->drawn,__ATOMIC_ACQUIRE);
                            for (unsigned j=0;j<SHOWN_SLOTS;++j) {
                                if (fShown[j].sid==id) {
                                    newer=pkx_newer_slot(lastSid,lastFence,id,fShown[j].drawn,fence);
                                    break;
                                }
                            }
                            for (unsigned j=1;newer && j<SWAP_LAYERS;++j)
                                if (fSwapSurfaces[next][j] || swapWord(fSwap[next],SWAP_SURFACE(j))) newer=false;
                        }
                    }
                    IOLockUnlock(fSwapLock);
                    if (newer && __atomic_load_n(&s->drawn,__ATOMIC_ACQUIRE)==lastFence) {
                        __atomic_fetch_add(&pkx_repeats[1],1,__ATOMIC_RELAXED);
                        break;
                    }
                }''')
    anchor = 'fPKXDirect=pkx_native;'
    edit(fb, anchor, anchor+'''
    lastFence=pkx_native && !strcmp(pkx_waited[0].who,"backboardd") ? pkx_waited[0].fence : 0;
    lastSid=lastFence && surfaces[0] ? surfaces[0]->sid : 0;''')
    anchor = 'adreno8_say("PKX-PERF poll n='
    edit(fb, anchor, r'''adreno8_say("PKX-PERF repeat n=%llu next=%llu\n",
        __atomic_load_n(&pkx_repeats[0],__ATOMIC_RELAXED),__atomic_load_n(&pkx_repeats[1],__ATOMIC_RELAXED));
    '''+anchor)
