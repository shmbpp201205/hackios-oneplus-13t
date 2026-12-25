"""One-shot PKX110 Metal changes on top of pulse. Keep the existing AIR ABI."""
from pathlib import Path
import shutil

TOOLS=Path(__file__).resolve().parent


def configure(tree,edit):
    edit(tree/'pagani_stride_events.h','#define PKX_EVENT_ROWS 320u',
         '#define PKX_TEMPO 1\n#define PKX_EVENT_ROWS 448u')


def metal(src):
    def change(unit,old,new,count=1):
        p=src/('annibalemetal_'+unit+'.inc' if unit else 'annibalemetal.m')
        text=p.read_text()
        if text.count(old)!=count:
            raise ValueError((p.name,old[:94],text.count(old)))
        p.write_text(text.replace(old,new))

    for file in ('pagani_tempo.h','pagani_tempo_device.inc','pagani_tempo_upload.inc',
                 'pagani_tempo_timing.inc','pagani_tempo_graph.inc'):
        shutil.copyfile(TOOLS/file,src/file)
    # Only command-private copies, never public MTLBuffers. All take/return
    # operations transfer an existing +1 without retain/release under lock.
    anchor='@interface AnnibaleMetalDevice : _MTLDevice {'
    change('',anchor,'''#include <os/lock.h>
#include "pagani_tempo.h"
static uint64_t pkx_create_ticks;
static unsigned pkx_builds[4];
'''+anchor+'''
    unsigned _pkxGraphs;
    os_unfair_lock _pkxIdleLock;
    struct pkx_idle_uploads _pkxIdle;''')
    anchor='/* Not part of any Metal protocol: how this driver'
    change('',anchor,'''- (id)pkxTakeUpload:(NSUInteger)length;
- (void)pkxReturnUploads:(struct pkx_command_uploads *)uploads;
'''+anchor)
    anchor='- (void)recordWork:(AnnibaleMetalWork *)work;'
    change('',anchor,anchor+'\n- (id)pkxUpload:(const void *)bytes length:(NSUInteger)length;')
    change('device','@implementation AnnibaleMetalDevice\n',
           '@implementation AnnibaleMetalDevice\n#include "pagani_tempo_device.inc"\n')
    change('device','\t\trw_pipe_forget(_mesa);','''        while (_pkxIdle.count)
            [(id)_pkxIdle.entry[--_pkxIdle.count].object release];
\t\trw_pipe_forget(_mesa);''')
    cb='commandbuffer'
    sub='commandbuffer_submit'
    change(cb,'BOOL _pkxWait, _pkxSignal, _pkxRender;', '''BOOL _pkxWait, _pkxSignal, _pkxRender, _pkxCompute;
    struct pkx_command_uploads *_pkxUploads;''')
    change(cb,'\t[_work release];','''\t[_work release];
    if (_pkxUploads) {
        if (_pkxUploads->retired) [[_queue device] pkxReturnUploads:_pkxUploads];
        while (_pkxUploads->count)
            [(id)_pkxUploads->items[--_pkxUploads->count].object release];
        free(_pkxUploads);
    }''')
    change(cb,'- (void)enqueue { }','#include "pagani_tempo_upload.inc"\n- (void)enqueue { }')
    change(cb,'if (work->render != nil) _pkxRender = YES;', '''if (work->render != nil) _pkxRender = YES;
    if (work->pipeline != nil) _pkxCompute = YES;''')
    anchor='if (fence != NULL) {\n\t\tmesa.fence_release(device, fence);'
    change('completion',anchor,'''if (_pkxUploads)
        _pkxUploads->retired=pkx_upload_retired(fence!=NULL,wait_failed,_failed,_error!=nil);
    '''+anchor)
    for stage,unit in [('Vertex','renderencoder'),('Fragment','renderencoder'),('','compute_argencoder')]:
        change(unit,'''id buffer = [[self device] newBufferWithBytes:bytes length:length options:0];

\tif (buffer != nil) {
\t\t[self set'''+stage+'''Buffer:[buffer autorelease] offset:0 atIndex:index];''',
               '''id buffer = [_commandBuffer pkxUpload:bytes length:length];

\tif (buffer != nil) {
\t\t[self set'''+stage+'''Buffer:buffer offset:0 atIndex:index];''')

    # Extend the existing backboardd path only to explicit icon work.
    # Reject argument buffers even before AIR checks their encodings.
    change('','- (BOOL)groupFree;','- (BOOL)groupFree;\n- (BOOL)pkxExplicitBindings;')
    change('buffer_pipeline','- (BOOL)groupFree { return _info.group_free != 0; }',
           '''- (BOOL)groupFree { return _info.group_free != 0; }
- (BOOL)pkxExplicitBindings { return _info.argbuf_mask==0 && _imageblockDataSize==0; }''')
    change(sub,'bool pkx_select=(pkx_trace || explicit_render) && mesa.pkx_refresh!=NULL;',
           '''const bool icon_compute=_pkxCompute && pkx_prog && !strcmp(pkx_prog,"iconservicesagent");
    bool pkx_select=(pkx_trace || explicit_render || icon_compute) && mesa.pkx_refresh!=NULL;''')
    change(sub,'if (!pkx_trace && (mark->pipeline ||',
           '''if (!pkx_trace && ((mark->pipeline && (!icon_compute ||
            !pkx_plain_dispatch([mark->pipeline pkxExplicitBindings],mark->split,
                                mark->imageblockSize[0],mark->imageblockSize[1]))) ||''')
    # A mixed buffer must still be fully synced if it contains an unsupported
    # blit, a rotation, a split grid or implicit imageblock storage.
    change(sub,'if (mesa.buffer_textures_refresh != NULL) {',
           '''bool pkx_scoped=false;
    if (mesa.buffer_textures_refresh != NULL) {''')
    change(sub,'refresh_us = rw_ticks_us(mach_absolute_time() - refresh_began);',
           '''refresh_us = rw_ticks_us(mach_absolute_time() - refresh_began);
        pkx_scoped=pkx_select && pkx_stats[1]==pkx_full_at_entry;''')
    # No change to either synchronous writeback or GPU completion.
    # Sample time inside the actual create calls, excluding cache hits.
    change('device','uint64_t pkx_call=pkx_scope_begin();','''uint64_t pkx_call=pkx_scope_begin();
        uint64_t create_at=mach_absolute_time();''')
    change('device','pkx_scope_done(1,pkx_call);','''__atomic_fetch_add(&pkx_create_ticks,mach_absolute_time()-create_at,__ATOMIC_RELAXED);
        __atomic_fetch_add(&pkx_builds[0],1,__ATOMIC_RELAXED);
        pkx_scope_done(1,pkx_call);''')
    # A failed pipeline wrapper must release its cache reference just as a
    # successful one does. The cache destroys unindexed handles itself.
    change('buffer_pipeline','mesa.compute_destroy(compute);','rw_compute_pipe_release(compute);')
    change('','#include "annibalemetal_pipecache.inc"',
           '#include "annibalemetal_pipecache.inc"\n#include "pagani_tempo_graph.inc"')
    change('device_caps','''if (valid && mesa.compute_create_stitched != NULL)
\t\t\tcompute = mesa.compute_create_stitched(_mesa, &kernel, &info, why, sizeof(why));''',
           '''if (valid && mesa.compute_create_stitched != NULL) {
            bool cacheable=pkx_graph_key(key,&kernel);
            if (cacheable) compute=rw_compute_pipe_find(_mesa,key,&info);
            if (compute) {
                __atomic_fetch_add(&pkx_builds[3],1,__ATOMIC_RELAXED);
            } else {
                uint64_t create_at=mach_absolute_time();
                compute=mesa.compute_create_stitched(_mesa,&kernel,&info,why,sizeof(why));
                __atomic_fetch_add(&pkx_create_ticks,mach_absolute_time()-create_at,__ATOMIC_RELAXED);
                __atomic_fetch_add(&pkx_builds[2],1,__ATOMIC_RELAXED);
                if (compute && cacheable && pkx_graph_reserve(&_pkxGraphs))
                    rw_compute_pipe_keep(_mesa,key,compute,&info);
            }
        }''')
    anchor='''compute = create_fn(_mesa, [air bytes], [air length],
\t\t\t\t[[function name] UTF8String], &info, why, sizeof(why));'''
    change('device_caps',anchor,'''uint64_t create_at=mach_absolute_time();
            '''+anchor+'''
            __atomic_fetch_add(&pkx_create_ticks,mach_absolute_time()-create_at,__ATOMIC_RELAXED);
            __atomic_fetch_add(&pkx_builds[1],1,__ATOMIC_RELAXED);''')
    timing='timing'
    change(timing,'} rw_timing;','} rw_timing;\n#include "pagani_tempo_timing.inc"')
    change(timing,'uint64_t refresh_us, uint64_t flush_us)', '''uint64_t refresh_us, uint64_t flush_us,
                 uint64_t front,uint64_t draw,const struct pkx_command_uploads *u,
                 bool compute,bool scoped)''')
    change(timing,'rw_timing.commits++;','''rw_timing.commits++;
    pkx_mtl.commits++;
    pkx_mtl.encode+=encode_us;
    pkx_mtl.refresh+=refresh_us;
    pkx_mtl.flush+=flush_us;
    pkx_mtl.front+=front;
    pkx_mtl.draw+=draw;
    if (u) { pkx_mtl.uploads+=u->count; pkx_mtl.hits+=u->hits; }
    if (compute) { if (scoped) pkx_mtl.selected++; else pkx_mtl.full++; }''')
    change(timing,'rw_timing.completions++;','rw_timing.completions++;\n    pkx_mtl.fence+=fence_us;')
    change(cb,'rw_timing_dump(now);','rw_timing_dump(now);\n                pkx_mtl_sample(now);')
    change(sub,'rw_timing_commit(commit_count, encode_us, refresh_us, flush_us);',
           '''rw_timing_commit(commit_count, encode_us, refresh_us, flush_us,
        rw_ticks_us(pkx_enter-started),rw_ticks_us(pkx_rd_draw),_pkxUploads,_pkxCompute,pkx_scoped);''')
