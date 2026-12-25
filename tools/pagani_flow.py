"""Build the isolated Metal plugin and verify the selected AIR library."""
import os
import json
from pathlib import Path
import shutil
import subprocess
import sys
from pagani_driver_manifest import load, FILES


def glide_driver(lib, files, previous):
    air,plist,plugin=FILES
    if (files[plist]!=previous[plist] or files[air]==previous[air] or
            files[plugin]==previous[plugin]):
        raise ValueError('Expected new Glide AIR and Metal with unchanged Info.plist')
    # Check the exported symbol after packaging. The unsigned Mesa build
    # has a different digest from the signed arm64e file in the receipt.
    names=subprocess.check_output(['llvm-nm','-gU',lib/air],text=True)
    if not any(line.split()[-2:]==['T','_rwa_pkx_glide'] for line in names.splitlines()):
        raise ValueError('Missing Glide AIR export')


def dawn_receipt(root, stage):
    # Reuse the binaries actually used by the last successful four-core
    # trial. A rebuild from the same source would be a different control.
    record=json.loads((root/'private/ios27-24B119/build/full-128/dual-tempo/flow-driver.json').read_bytes())
    receipt=Path(record['receipt'])
    _, files=load(receipt,stage)
    expected=dict(zip(FILES,(
        '4c80d360f5cb4e5580cbadf5dccabbf40a20cebeec2222a1e2de7fab0bd1fa1a',
        '48f8bc8ee2235bb9a30f108378fb81410b0b384288a90b3431984b8ab689b4eb',
        '2f4526cfac4ac4d5413e3af0e6fa158b7a76f5462ac3125691e8387efb46e766')))
    if record['files']!=files or files!=expected:
        raise ValueError('Dawn requires the original Tempo graphics binaries')
    return receipt


def build(root, previous):
    stage = Path('/tmp/ios27-24B119/graphics-k90')
    if os.getenv('PKX_STAGE')=='dawn':
        return dawn_receipt(root,stage)
    _, old = load(previous, stage)
    output = subprocess.check_output(['bash', 'tools/pagani_metal.sh', 'flow'],
                                     cwd=root, text=True)
    receipt = Path(output.strip().splitlines()[-1])
    lib, new = load(receipt, stage)
    if os.getenv('PKX_STAGE')=='glide':
        glide_driver(lib,new,old)
    elif (receipt == previous or new[FILES[-1]] == old[FILES[-1]] or
            any(new[name] != old[name] for name in FILES[:-1])):
        raise ValueError('Expected only a new plugin, with original AIR and Info.plist')
    return receipt


# Run these samples off the application main queue and outside driver locks.
# Distinguish a shared-event wait from a commit blocked on the Mesa ring, or
# a CPU wait for a submitted buffer. No object addresses or image contents.
SAMPLES = r'''
static struct {
    unsigned started, submitted, events, waiting, locked, cpu, selected, full;
} pkx_flow_counts;

#define PKX_FLOW_ADD(field, delta) \
    __atomic_fetch_add(&pkx_flow_counts.field, (delta), __ATOMIC_RELAXED)
#define PKX_FLOW_GET(field) __atomic_load_n(&pkx_flow_counts.field, __ATOMIC_RELAXED)
static void pkx_flow_sample(void *unused)
{
    char line[124];
    int n = snprintf(line, sizeof line,
        "PKX-WALL flow %d %u %u %u %u %u %u %u %u %u\n",
        getpid(), (unsigned)(rw_ticks_us(mach_absolute_time())/1000),
        PKX_FLOW_GET(started), PKX_FLOW_GET(submitted), PKX_FLOW_GET(events),
        PKX_FLOW_GET(waiting), PKX_FLOW_GET(locked), PKX_FLOW_GET(cpu),
        PKX_FLOW_GET(selected), PKX_FLOW_GET(full));
    if (n<=0 || n>=(int)sizeof line) return;
    int fd=open("/dev/console",O_WRONLY|O_NOCTTY);
    if (fd>=0) { (void)write(fd,line,(size_t)n); close(fd); }
}
static void pkx_flow_start(void)
{
    if (PKX_FLOW_ADD(started,1)) return;
    for (int i=1; i<=6; i+=5)
        dispatch_after_f(dispatch_time(DISPATCH_TIME_NOW,i*(int64_t)NSEC_PER_SEC),
            dispatch_get_global_queue(DISPATCH_QUEUE_PRIORITY_DEFAULT,0),NULL,pkx_flow_sample);
}
'''


def apply(src):
    def edit(name, before, after, n=1):
        path = src / ('annibalemetal_' + name + '.inc' if name else 'annibalemetal.m')
        text = path.read_text()
        if text.count(before) != n:
            raise ValueError(f'Review {path.name}: {before[:100]}')
        path.write_text(text.replace(before, after))

    queue, commit = 'queue', 'commandbuffer_submit'
    shutil.copyfile(Path(__file__).with_suffix('.h'), src/'pagani_flow.h')
    edit('', '@class AnnibaleMetalCommandQueue;', '''#include <dispatch/dispatch.h>
#include "pagani_flow.h"
@class AnnibaleMetalCommandQueue;''')
    anchor = '@interface AnnibaleMetalCommandQueue : _MTLCommandQueue'
    edit('', anchor, anchor+'\n- (struct pkx_flow_lane *)pkxFlowLane;')
    anchor = '@implementation AnnibaleMetalCommandQueue {'
    edit(queue, anchor, anchor+'\n\tstruct pkx_flow_lane _pkxLane;')
    anchor = '- (id)device { return _owner; }'
    edit(queue, anchor, anchor+'\n- (struct pkx_flow_lane *)pkxFlowLane { return &_pkxLane; }')
    edit(queue, '[_completionQueue release];',
         'if (_pkxLane.worker) dispatch_release(_pkxLane.worker);\n\t[_completionQueue release];')
    # A worker resumes precisely the buffer it retained. A nested commit
    # on the same thread must still take the ordinary admission path.
    anchor = '#include "annibalemetal_timing.inc"'
    edit('commandbuffer', anchor, anchor+'\n'+SAMPLES)
    edit(commit, '- (void)commit\n{', '''- (void)commit
{
    [self pkxCommitDeferred:NO];
}

- (void)pkxCommitDeferred:(BOOL)on_defer_q
{''')
    edit(commit, '''\tstatic dispatch_queue_t defer_q;
\tstatic dispatch_once_t defer_once;
\tstatic unsigned defer_pending;
\tstatic _Thread_local BOOL on_defer_q;''', '''
    struct pkx_flow_lane *lane = [_queue pkxFlowLane];
    const bool preview = pkx_flow_preview(getprogname());
    BOOL needs_defer = NO;
    if (preview && !on_defer_q) pkx_flow_start();''')
    edit(commit, '\t\tBOOL needs_defer = __atomic_load_n(&defer_pending, __ATOMIC_ACQUIRE) != 0;',
         '\t\t/* Check external events without holding the submission lock. */')
    path = src/'annibalemetal_commandbuffer_submit.inc'
    text = path.read_text()
    a = text.index('\t\tif (needs_defer) {')
    b = text.index('\n\t}\n\tif (on_defer_q && _pkxWait)', a)
    old = text[a:b]
    if old.count('[self annibaleReturnSlot]') != 1 or old.count('defer_pending') != 2:
        raise ValueError('Review slot ownership')
    edit(commit, old, '')
    wait = '''\t\t\t\t[(id<AnnibaleSharedEventSPI>)w->sharedEvent
\t\t\t\t    waitUntilSignaledValue:w->sharedEventValue timeoutMS:5000];'''
    edit(commit, wait, '''                if (preview) { PKX_FLOW_ADD(events,1); PKX_FLOW_ADD(waiting,1); }
'''+wait+'''
                if (preview) PKX_FLOW_ADD(waiting,-1);''')
    edit(commit, '\tpthread_mutex_lock(&rw_commit_lock);', '''    if (preview) PKX_FLOW_ADD(locked,1);
    pthread_mutex_lock(&rw_commit_lock);
    if (preview) PKX_FLOW_ADD(locked,-1);''')
    anchor = '__atomic_add_fetch(&hb_commit, 1, __ATOMIC_RELAXED);'
    edit(commit, anchor, '''/* Queue-local FIFO. Both the pending check and dispatch publication
     * are inside the commit lock. No worker waits for an event under it. */
    if (!on_defer_q && pkx_flow_defer(lane,needs_defer)) {
        if (!lane->worker) lane->worker=pkx_ui_serial("annibale.metal.flow.eventwait");
        __atomic_store_n(&_status, RW_CB_COMMITTED, __ATOMIC_RELEASE);
        __atomic_store_n(&_phase, RW_CB_PHASE_COMMITTED, __ATOMIC_RELEASE);
        [self annibaleReturnSlot];
        pkx_flow_push(lane);
        AnnibaleMetalCommandBuffer *retained=[self retain];
        dispatch_async(lane->worker, ^{
            @autoreleasepool {
                [retained pkxCommitDeferred:YES];
                pkx_flow_pop(lane);
                [retained release];
            }
        });
        pthread_mutex_unlock(&rw_commit_lock);
        return;
    }
    '''+anchor)
    # The global commit number is also the IOSurface completion watermark.
    # Publish into the completion FIFO in that order. The original fallback
    # may block on a fence, so release the lock first on that path too.
    text = path.read_text()
    a = text.index('\t/* The handlers run outside the lock:')
    b = text.index('\t[self annibaleCompleteLater:', a)
    if text[a:b].count('pthread_mutex_unlock(&rw_commit_lock);') != 1:
        raise ValueError('Review completion lock handoff')
    edit(commit, text[a:b], '''    if (preview) PKX_FLOW_ADD(submitted,1);
    /* annibaleCompleteLater releases rw_commit_lock after FIFO publication. */
''')
    edit('completion', '\t\tfree(item);\n\t\t[buffer annibaleCompleteWithFence:',
         '\t\tfree(item);\n\t\tpthread_mutex_unlock(&rw_commit_lock);\n\t\t[buffer annibaleCompleteWithFence:')
    anchor = 'pthread_cond_signal(&rw_completion_more);\n\tpthread_mutex_unlock(&rw_completion_lock);'
    edit('completion', anchor, anchor+'\n\tpthread_mutex_unlock(&rw_commit_lock);')
    anchor = 'pthread_cond_wait(&rw_completion_done, &rw_completion_lock);'
    edit('completion', anchor, '''bool preview=pkx_flow_preview(getprogname());
        if (preview) PKX_FLOW_ADD(cpu,1);
        '''+anchor+'''
        if (preview) PKX_FLOW_ADD(cpu,-1);''')
    # New clients only take the explicit bindings path for render work.
    # AIR itself rejects argument encodings, aliases it cannot resolve,
    # chroma planes, foreign devices and binding-set overflow.
    edit(commit, 'bool pkx_select=pkx_trace && mesa.pkx_refresh!=NULL;',
         '''const bool explicit_render = _pkxRender && pkx_flow_resources(pkx_prog);
    bool pkx_select=(pkx_trace || explicit_render) && mesa.pkx_refresh!=NULL;''')
    edit(commit, 'if (mark->copyKind==RW_COPY_ROTATION_LOAD ||',
         '''if (!pkx_trace && (mark->pipeline ||
            (mark->copyKind!=RW_COPY_NONE && mark->copyKind!=RW_COPY_CLEAR &&
             mark->copyKind!=RW_COPY_WAIT_EVENT && mark->copyKind!=RW_COPY_SIGNAL_EVENT)))
            pkx_select=false;
        if (mark->copyKind==RW_COPY_ROTATION_LOAD ||''')
    edit(commit, 'if (pkx_trace && mesa.pkx_refresh)',
         'if ((pkx_trace || pkx_select) && mesa.pkx_refresh)')
    anchor = 'refresh_us = rw_ticks_us(mach_absolute_time() - refresh_began);'
    edit(commit, anchor, anchor+'''
        if (preview) {
            if (pkx_select && pkx_stats[1]==pkx_full_at_entry) PKX_FLOW_ADD(selected,1);
            else PKX_FLOW_ADD(full,1);
        }''')
    # _mesa is fixed after construction. An AIR exposure is monotonic,
    # whereas the contents remain mutable and still refresh on each commit.
    edit('', 'void *_callerBytes;', 'unsigned char _pkxShared;\n\tvoid *_callerBytes;')
    edit('buffer_pipeline', 'if (_callerBytes && mesa.pkx_buffer_use) mesa.pkx_buffer_use(_mesa,0);',
         'if (_callerBytes) pkx_flow_expose(&_pkxShared,_mesa,mesa.pkx_buffer_use);', 3)
    edit('commandbuffer', 'vertex_buffers[i] = [work->vertexBuffers[i] mesaBuffer];',
         '''vertex_buffers[i] = (stream_mask & (1u << i)) ?
            [work->vertexBuffers[i] mesaBuffer] : vertex_table[i].buffer;''')
    # Frame accounting used to convert the same fragment name to UTF-8
    # and query the same IOSurface for every draw while holding the ring.
    # Retained works pin their attachments only for this command buffer.
    edit('', 'NSString *_fragmentName;', 'NSString *_fragmentName;\n\tunsigned _pkxFlowKind;')
    edit('', '- (NSString *)fragmentFunctionName;', '''- (NSString *)fragmentFunctionName;
- (unsigned)pkxFlowKind;''')
    anchor = '_fragmentName = frag != nil ? [[frag name] copy] : nil;'
    edit('buffer_pipeline', anchor, anchor+'''
    if (getprogname() && !strcmp(getprogname(),"backboardd"))
        _pkxFlowKind=pkx_flow_kind([_fragmentName UTF8String]);''')
    anchor = '- (NSString *)fragmentFunctionName { return _fragmentName; }'
    edit('buffer_pipeline', anchor, anchor+'\n- (unsigned)pkxFlowKind { return _pkxFlowKind; }')
    edit(commit, 'static unsigned pkx_names, pkx_last,', '''id pkx_target=nil;
    uint32_t pkx_target_sid=0;
    unsigned pkx_target_h=0,pkx_target_w=0;
    static unsigned pkx_last,''')
    text = path.read_text()
    a = text.index('                uint32_t sid=0;')
    b = text.index('                    if (pkx_sid &&', a)
    old = text[a:b]
    if (old.count('pkx_passes[kind]++')!=1 or old.count('rw_damage_is_display_surface')!=1
            or 'if (0 && !(pkx_names' not in old or 'PKX_COPY' not in old):
        raise ValueError('Review per-draw diagnostics')
    edit(commit, old, '''                unsigned kind=[work->render pkxFlowKind];
                unsigned glass=kind<=2 ? kind : 0;
                pkx_glass |= glass;
                if (kind==7) pkx_event(PKX_COPY,NULL);
                else if (kind) {
                    pkx_effect|=1u<<kind;
                    pkx_passes[kind]++;
                }
                if (work->color[0]!=pkx_target) {
                    pkx_target=work->color[0];
                    pkx_target_sid=0;
                    if (rw_damage_is_display_surface(pkx_target,&pkx_target_sid,&pkx_target_h))
                        pkx_target_w=(unsigned)[pkx_target width];
                }
                if (pkx_target_sid) {
                    unsigned sid=pkx_target_sid,width=pkx_target_w,height=pkx_target_h;
''')


if __name__ == '__main__':
    apply(Path(sys.argv[1]))
    if os.getenv('PKX_STAGE') in ('signal','pulse','tempo','glide'):
        from pagani_signal import metal
        metal(Path(sys.argv[1]))
        if os.getenv('PKX_STAGE') in ('pulse','tempo','glide'):
            from pagani_pulse import metal as pulse_metal
            pulse_metal(Path(sys.argv[1]))
            if os.getenv('PKX_STAGE') in ('tempo','glide'):
                from pagani_tempo import metal as tempo_metal
                tempo_metal(Path(sys.argv[1]))
                if os.getenv('PKX_STAGE')=='glide':
                    from pagani_glide import metal as glide_metal
                    glide_metal(Path(sys.argv[1]))
