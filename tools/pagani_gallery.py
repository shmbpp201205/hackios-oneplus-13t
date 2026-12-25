"""PKX110 full-system trial. Change only the disposable tree and build sources."""
from pathlib import Path
import plistlib
import re
import shutil
from urllib.parse import unquote
from pagani_wallpaper import PANEL_CLASS

NEAREST = '402w-874h@3x~iphone'
ANIMATED = {'Clownfish~iphone.wallpaperCollection': (7420, 3),
            'iOS_17~iphone.wallpaperCollection': (7565, 2)}
GENERIC = {'Bokeh.wallpaperCollection': 9, 'Stripe.wallpaperCollection': 7}
STOCK = Path('/hakios/wall-stock')
SHADERS = ('System/Library/Frameworks/MetalPerformanceShaders.framework/Frameworks',
           'System/Library/PrivateFrameworks/RenderBox.framework',
           'System/Library/Frameworks/CoreImage.framework',
           'System/Library/PrivateFrameworks/IconRendering.framework')


def expand_collections(src, dst):
    """Keep all original variants. Add one panel descriptor per layered family."""
    for name in (*GENERIC, *ANIMATED):
        original, target = src/name, dst/name
        if (not target.is_symlink() or target.readlink() != STOCK/name or
                not original.is_dir() or original.is_symlink() or
                any(p.is_symlink() for p in original.rglob('*'))):
            raise ValueError(f'expected stock collection and fresh overlay link for {name}')
        target.unlink()
        if name in GENERIC:
            desc = list(original.glob('Wallpapers/*/Wallpaper.plist'))
            if (len(desc) != GENERIC[name] or
                    any(plistlib.loads(p.read_bytes())['logicalScreenClass'] != 'any' for p in desc)):
                raise ValueError('unknown device-independent wallpaper')
            shutil.copytree(original, target)
            continue
        ident, layers = ANIMATED[name]
        shutil.copytree(original, target, ignore=shutil.ignore_patterns('assets'))
        for assets in original.glob('Wallpapers/*.wallpaper/*.ca/assets'):
            (dst/assets.relative_to(src)).symlink_to(STOCK/assets.relative_to(src))
        choices = list((original/'Wallpapers').glob(f'{ident}.*-{NEAREST}.wallpaper'))
        if len(choices) != 1:
            raise ValueError('ambiguous source variant')
        folder, = choices
        meta = plistlib.loads((folder/'Wallpaper.plist').read_bytes())
        spec = meta['assets']['lockAndHome']['default']
        keys = ('backgroundAnimationFileName', 'floatingAnimationFileNameKey',
                'foregroundAnimationFileName')[:layers]
        if (meta['logicalScreenClass'] != NEAREST or meta['identifier'] != ident or
                spec['identifier'] != ident or spec['type'] != 'LayeredAnimation' or
                'productTypes' in meta or set(folder.iterdir()) !=
                {folder/'Wallpaper.plist', *(folder/spec[k] for k in keys)}):
            raise ValueError('unexpected layered animation')
        new = target/'Wallpapers'/folder.name.replace(NEAREST, PANEL_CLASS)
        new.mkdir()
        for key in keys:
            old = spec[key]
            if Path(old).name != old or not old.endswith(f'-{NEAREST}.ca'):
                raise ValueError('invalid animation path')
            ca = folder/old
            if not (ca/'assets').is_dir() or not (ca/'index.xml').is_file():
                raise ValueError('incomplete layer')
            refs = re.findall(r'src="assets/([^"]+)"', (ca/'main.caml').read_text())
            for ref in map(unquote, refs):
                if Path(ref).name != ref or not (ca/'assets'/ref).is_file():
                    raise ValueError('invalid image reference')
            spec[key] = old.replace(NEAREST, PANEL_CLASS)
            # All paths inside CAML remain relative to the original asset set.
            shutil.copytree(ca, new/spec[key], ignore=shutil.ignore_patterns('assets'))
            (new/spec[key]/'assets').symlink_to(STOCK/ca.relative_to(src)/'assets')
        meta['logicalScreenClass'] = PANEL_CLASS
        (new/'Wallpaper.plist').write_bytes(plistlib.dumps(meta, fmt=plistlib.FMT_BINARY))


def restore_frameworks(full, root, stage):
    """Validate every supplemental shader against the full volume before removing a mount."""
    mounts = [s for s in stage.splitlines(True) if 'mount("bindfs"' in s and '/hakios/shaders/' in s]
    if len(mounts) != len(SHADERS):
        raise ValueError('unexpected shader mounts')
    count = hidden = 0
    for rel in SHADERS:
        line, = [s for s in mounts if f'"/{rel}",MNT_RDONLY,(void *)"/hakios/shaders/{rel}"' in s]
        stage = stage.replace(line, '')
        stock, overlay = full/rel, root/'shaders'/rel
        info = 'MPSCore.framework/Info.plist' if rel==SHADERS[0] else 'Info.plist'
        if not (stock/info).is_file() or not (overlay/info).is_file():
            raise ValueError(rel)
        for p in overlay.rglob('*.metallib'):
            if p.is_symlink() or p.read_bytes() != (stock/p.relative_to(overlay)).read_bytes():
                raise ValueError(f'inconsistent shader {p.name}')
            count += 1
        hidden += sum(p.is_file() and not (overlay/p.relative_to(stock)).exists() for p in stock.rglob('*'))
    if count != 15 or hidden != 68 or '/hakios/shaders/' in stage:
        raise ValueError((count, hidden))
    # Keep the verified build inputs outside the temporary APFS and the boot payload.
    (root/'shaders').rename(root.parent/'verified-shaders')
    return stage.replace('15 shader files mounted ro', '15 shader files on full system volume')


def prepare(full, dest, stage, rows):
    root = dest/'root'
    stage = restore_frameworks(full, root, stage)
    expand_collections(full/'Library/Wallpaper/Collections', root/'wall/Collections')
    # The second pass is independent. Warm shared symbols and catalog headers before
    # asking for megabytes from any single application. Keep the original byte cap.
    small, large = [], []
    for path, offset, size, kind in rows:
        if kind != 1:
            continue
        n = min(size, 65536)
        small.append((path, offset, n, kind))
        if size > n:
            large.append((path, offset+n, size-n, kind))
    small.sort(key=lambda r: r[0].endswith('.png'))
    large.sort(key=lambda r: r[2])
    rows[:] = [r for r in rows if r[3] in (0, 2)] + small + large
    return stage


def kernel(tree, edit):
    """Correlate waits with the process that actually issued the driver call."""
    ap = tree/'apfs_rw.c'
    anchor = 'static uint64_t pkx_queue[16];'
    edit(ap, anchor, r'''uint64_t pkx_gpu_times[24];
static int pkx_gallery(struct sysctl_oid *oidp, void *arg1, int arg2, struct sysctl_req *req)
{
    (void)oidp; (void)arg1; (void)arg2;
    uint64_t values[24];
    for (unsigned i=0;i<24;i++) values[i]=__atomic_load_n(&pkx_gpu_times[i],__ATOMIC_RELAXED);
    return SYSCTL_OUT(req,values,sizeof(values));
}
SYSCTL_PROC(_kern, OID_AUTO, pkx_gallery, CTLTYPE_OPAQUE | CTLFLAG_RD | CTLFLAG_LOCKED,
    NULL, 0, pkx_gallery, "S,pkx_gallery", "Aggregate submit and wait times");

/* Caller only, best effort. Sample a hint without waiting for the task lock.
 * Zero means no specific hint. It does not imply that the thread is running. */
static int pkx_main_hint(struct sysctl_oid *oidp, void *arg1, int arg2, struct sysctl_req *req)
{
    (void)oidp; (void)arg1; (void)arg2;
    extern unsigned pkx_current_main_hint(void);
    unsigned hint=pkx_current_main_hint();
    return SYSCTL_OUT(req,&hint,sizeof(hint));
}
SYSCTL_PROC(_kern, OID_AUTO, pkx_main_hint, CTLTYPE_OPAQUE | CTLFLAG_RD | CTLFLAG_LOCKED,
    NULL, 0, pkx_main_hint, "S,pkx_main_hint", "Hint for the current task's main thread");
''' + anchor)
    edit(tree/'loader_return.c', '#include <kern/task.h>', '''#include <kern/task.h>
unsigned pkx_current_main_hint(void);
unsigned pkx_current_main_hint(void)
{
    task_t task=current_task();
    thread_t th;
    unsigned hint=255;
    if (task_lock_try(task)) {
        queue_iterate(&task->threads,th,thread_t,task_threads) {
            if (thread_get_tag(th)&THREAD_TAG_MAINTHREAD) {
                hint=thread_get_block_hint(th);
                break;
            }
        }
        task_unlock(task);
    }
    return hint;
}''')
    kit = tree/'iokit/Kernel'
    gpu = kit/'AnnibaleGPU.cpp'
    anchor = '#include "AnnibaleGPUWait.inc"'
    edit(gpu, anchor, r'''extern "C" uint64_t pkx_gpu_times[24];
static unsigned pkx_group()
{
    char who[32]={};
    proc_selfname(who,sizeof(who));
    if (!strcmp(who,"SpringBoard")) return 0;
    if (!strcmp(who,"Preferences")) return 4;
    if (!strcmp(who,"backboardd")) return 8;
    if (!strncmp(who,"iconservicesage",15)) return 12;
    if (!strcmp(who,"PosterBoard") || !strncmp(who,"MercuryPoster",13) ||
        !strncmp(who,"CollectionsPost",15) || !strcmp(who,"AegirPoster") ||
        !strcmp(who,"WeatherPoster")) return 16;
    return 20;
}
static void pkx_gpu_add(unsigned i, uint64_t ticks)
{
    uint64_t ns;
    absolutetime_to_nanoseconds(ticks,&ns);
    __atomic_fetch_add(&pkx_gpu_times[i],ns/1000,__ATOMIC_RELAXED);
}
''' + anchor)
    edit(gpu, 'if (gpuWait(fence, patience)) {', '''uint64_t pkx_began=mach_absolute_time();
    bool complete=gpuWait(fence, patience);
    uint64_t delta=mach_absolute_time()-pkx_began;
    if (patience) {
        unsigned group=pkx_group();
        if (group<20) pkx_gpu_add(group+3,delta);
    }
    if (complete) {''')
    fb = kit/'MiniIOMobileFramebuffer.cpp'
    anchor = 'extern "C" uint64_t pkx_perf[20];'
    edit(fb,anchor,anchor+'\nextern "C" uint64_t pkx_gpu_times[24];')
    anchor = 'PKX_SUM(7,1); PKX_SUM(8,gap);'
    edit(fb,anchor,'''pkx_wait_sum detail={};
            pkx_measure_wait(detail,pkx_marks,pkx_gpu_start,ready,micros);
            if (detail.n) {
                __atomic_fetch_add(&pkx_gpu_times[20],1,__ATOMIC_RELAXED);
                __atomic_fetch_add(&pkx_gpu_times[21],detail.lock,__ATOMIC_RELAXED);
                __atomic_fetch_add(&pkx_gpu_times[22],detail.fence,__ATOMIC_RELAXED);
                __atomic_fetch_add(&pkx_gpu_times[23],detail.cache,__ATOMIC_RELAXED);
            }
            '''+anchor)
    anchor = 'seg_end = mach_absolute_time();\n\tioUnlock(io, acq);'
    edit(kit/'AnnibaleGPUSubmit.inc',anchor,anchor+'''
    if (request->fence) {
        unsigned group=pkx_group();
        if (group<20) {
            __atomic_fetch_add(&pkx_gpu_times[group],1,__ATOMIC_RELAXED);
            pkx_gpu_add(group+1,seg_end-entered);
            pkx_gpu_add(group+2,seg_room-roomed);
        }
    }''')
    log = tree/'loader_return.c'
    edit(log, '"PKX-ART ", "PKX-EXIT ",','"PKX-GAL ", "PKX-ART ", "PKX-EXIT ",')
    edit(log, '''        if (!__builtin_strncmp(s,"asset ",6) ||
            !__builtin_strncmp(s,"metal MercuryPosterExtension ",29)) return false;
        if (!__builtin_strncmp(s,"format ",7) || !__builtin_strncmp(s,"used ",5) ||
            !__builtin_strncmp(s,"draw ",5)) return false;''',
         '''        if (!__builtin_strncmp(s,"asset ",6)) return false;''')
    anchor = '        if (app && (!strcmp(app,"Preferences") || !strncmp(app,"iconservicesage",15))) {'
    edit(tree/'kern_exit.c',anchor,r'''        if (app && (!strcmp(app,"PosterBoard") || !strcmp(app,"CollectionsPoster") ||
                !strcmp(app,"MercuryPosterExtension") || !strcmp(app,"AegirPoster") ||
                !strcmp(app,"WeatherPoster") || !strcmp(app,"Preferences"))) {
            extern void loader_log_line(const char *);
            char line[124];
            uint64_t ns;
            absolutetime_to_nanoseconds(mach_absolute_time(),&ns);
            snprintf(line,sizeof line,"PKX-GAL exit %llu %.24s %d %d %u %#llx\n",
                ns/1000000,app,proc_getpid(p),WIFSIGNALED(rv) ? WTERMSIG(rv) : 0,
                exit_reason ? exit_reason->osr_namespace : 0,exit_reason ? exit_reason->osr_code : 0ull);
            loader_log_line(line);
        }
''' + anchor)


def journal(path, edit, *, early=False):
    # Keep the 13,500-byte transport ceiling. Divide app time, lifecycle, and
    # preview records so that a run of Home stalls cannot erase later events.
    old = [2780,285,177,1160,735,95,345,706,130,196,700,755,0,230,0,240,762,0,0,0,0,967,854,1160,63,516,205,42,160,205]
    new = old.copy()
    for k, n in {0:520, 3:475, 7:340, 10:380, 11:380, 16:1024, 21:470, 22:280, 25:850, 26:320}.items():
        new[k] = n
    new += [520,520,960,1040,800]
    if early:
        new.append(530)
    if sum(new)>13500: raise ValueError(sum(new))
    def array(values):
        return 'unsigned remaining[] = {'+','.join(map(str,values))+'};'
    edit(path, array(old), array(new))
    anchor = 'if (HAS("PKX-ART ")) return 25;'
    slow = 'if (HAS("PKX-GAL slow ")) return 35;\n    ' if early else ''
    edit(path, anchor, slow+'''if (HAS("PKX-ART cost 0 ")) return 30;
    if (HAS("PKX-ART cost 1 ")) return 31;
    if (HAS("PKX-GAL beat ")) return 32;
    if (HAS("PKX-WALL draw ") || HAS("PKX-WALL metal ") || HAS("PKX-WALL refuse ") ||
        HAS("PKX-WALL used ") || HAS("PKX-WALL format ")) return 33;
    if (HAS("PKX-GAL exit ")) return 34;
    '''+anchor)
