"""PKX110 one-shot pulse profile. Applied after the validated signal transforms."""
from pathlib import Path
import shutil

TOOLS=Path(__file__).resolve().parent


def catalogs(root,rows):
    """Prefer the actual small CoreUI catalogs over only the two BOM pages."""
    out=[]
    seen=set()
    for path,offset,length,kind in rows:
        if kind==1 and path.endswith('/Assets.car'):
            f=root/path[1:]
            if not f.is_file() or f.is_symlink():
                raise ValueError(path)
            size=f.stat().st_size
            if 0<size<=2*1024**2:
                if path in seen:
                    continue
                seen.add(path)
                offset,length=0,size
        out.append((path,offset,length,kind))
    extra=[]
    for f in sorted((root/'System/Library/PreferenceBundles').glob('*.bundle/Assets.car')):
        if f.is_symlink() or f.parent.is_symlink() or not f.is_file():
            continue
        if 0<f.stat().st_size<=320*1024:
            path='/'+f.relative_to(root).as_posix()
            if path not in seen:
                extra.append((path,0,f.stat().st_size,1))
    if not 4<=len(seen)<=10 or not extra:
        raise ValueError('Review the 24B119 catalog list')
    # Never spend the short boot read budget on a single large catalog before
    # the home icons, localized names and small shared lookups have run.
    out.sort(key=lambda row:row[3]==1 and row[0] in seen and row[2]>131072)
    out.extend(extra)
    if sum(r[3]==1 for r in out)>80 or sum(r[2] for r in out)>20*1024**2:
        raise ValueError('Pulse prefetch limit')
    return out


def configure(tree,edit):
    kit=tree/'iokit/Kernel'
    gpu=kit/'AnnibaleGPU.cpp'
    fb=kit/'MiniIOMobileFramebuffer.cpp'
    submit=kit/'AnnibaleGPUSubmit.inc'
    shutil.copyfile(TOOLS/'pagani_pulse.h',kit/'pagani_pulse.h')
    anchor='#include "pagani_signal_wait.h"'
    edit(gpu,anchor,anchor+'''
#include "pagani_pulse.h"
extern "C" uint64_t pkx_press_us,pkx_motion_us,pkx_release_us;
static uint32_t pkx_last_icon;
unsigned pkx_icon_paced;
static bool pkx_pulse_recent(uint64_t time)
{
    uint64_t ns;
    absolutetime_to_nanoseconds(time,&ns);
    return pkx_pulse_active(ns/1000,__atomic_load_n(&pkx_press_us,__ATOMIC_ACQUIRE),
        __atomic_load_n(&pkx_motion_us,__ATOMIC_ACQUIRE),
        __atomic_load_n(&pkx_release_us,__ATOMIC_ACQUIRE));
}
/* Called with fSwapLock. Never sleep or block for the GPU in that order.
 * The candidate must be an already completed write by the compositor. */
bool pkx_pulse_ready(MiniIOSurface *,uint32_t,MiniIOSurface *,uint32_t);
bool pkx_pulse_ready(MiniIOSurface *s,uint32_t old,MiniIOSurface *p,uint32_t fence)
{
    if (!gGPULock || !IOLockTryLock(gGPULock)) return false;
    bool ok=false;
    const pkx_client &owner=pkx_owners[fence&255];
    if (!gGPUReported && owner.fence==fence && !strcmp(owner.who,"backboardd") &&
        __atomic_load_n(&s->drawn,__ATOMIC_ACQUIRE)==old &&
        __atomic_load_n(&p->drawn,__ATOMIC_ACQUIRE)==fence &&
        annibale_gpu_ready() && annibale_gpu_done(fence)) {
        for (unsigned i=0;i<owner.n && i<12;i++)
            if (owner.writes[i]==p->sid) ok=true;
    }
    IOLockUnlock(gGPULock);
    return ok;
}''')
    edit(submit,'uint8_t pkx_role;', '''uint8_t pkx_role;
    unsigned pkx_submit_group=20;''')
    edit(submit,'acq = ioLock(io, kMsmGemSubmit);', '''pkx_submit_group=pkx_group();
    acq = ioLock(io, kMsmGemSubmit);''')
    anchor='target = annibale_gpu_depth_target(slot, depth);'
    edit(submit,anchor,'''if (pkx_submit_group==12 && depth==2 && (slot==0 || slot==-1) && pkx_pulse_recent(roomed)) {
                uint32_t prior=annibale_gpu_depth_target(slot,1);
                if (pkx_pulse_limit(pkx_submit_group,depth,slot,prior,pkx_last_icon,true)
                    && !annibale_gpu_done(prior)) {
                    depth=1;
                    __atomic_fetch_add(&pkx_icon_paced,1,__ATOMIC_RELAXED);
                }
            }
            '''+anchor)
    edit(submit,'seg_sub = mach_absolute_time();','''seg_sub = mach_absolute_time();
    if ((slot==0 || slot==-1) && request->fence)
        pkx_last_icon=pkx_submit_group==12 ? request->fence : 0;''')
    edit(submit,'unsigned group=pkx_group();','unsigned group=pkx_submit_group;')
    # A driver read may be queued behind the writer's ioctl. Read the fence
    # after acquiring the publishing lock so the just-finished submit is seen.
    edit(gpu,'if (marks) marks->locked=mach_absolute_time();','''fence=__atomic_load_n(&surface->drawn,__ATOMIC_ACQUIRE);
        if (marks) marks->locked=mach_absolute_time();''')
    anchor='static uint64_t pkx_repeats[2];'
    edit(fb,anchor,anchor+'''
#include "pagani_pulse.h"
extern unsigned pkx_icon_paced;
extern bool pkx_pulse_ready(MiniIOSurface *,uint32_t,MiniIOSurface *,uint32_t);
static unsigned pkx_superseded,pkx_checked;''')
    edit(fb,'unsigned checkAt = 8334;', '''const uint32_t old=fShown[slot].drawn;
            const bool reconsider=lone && !layer && lastSid && lastFence &&
                pkx_pulse_active(micros(waitStart),__atomic_load_n(&pkx_press_us,__ATOMIC_ACQUIRE),
                    __atomic_load_n(&pkx_motion_us,__ATOMIC_ACQUIRE),
                    __atomic_load_n(&pkx_release_us,__ATOMIC_ACQUIRE));
            unsigned checkAt = 8334;''')
    anchor='if (step && repeat && spent>=checkAt) {'
    edit(fb,anchor,'''if (step && reconsider && spent>=checkAt) {
                    checkAt=(unsigned)spent+1500;
                    IOLockLock(fSwapLock);
                    bool readyNext=false;
                    if (fSwapsWaiting==2) {
                        const unsigned next=(fSwapFirst+1)%SWAP_QUEUE;
                        MiniIOSurface *p=fSwapSurfaces[next][0];
                        bool direct=p && fSwapFresh[next]==1 &&
                            swapWord(fSwap[next],SWAP_SURFACE(0))==p->sid &&
                            swapWord(swap,SWAP_ENABLED(0)) && swapWord(fSwap[next],SWAP_ENABLED(0)) &&
                            !memcmp(swap+SWAP_SOURCE(0),fSwap[next]+SWAP_SOURCE(0),16) &&
                            !memcmp(swap+SWAP_DEST(0),fSwap[next]+SWAP_DEST(0),16);
                        for (unsigned j=1;direct && j<SWAP_LAYERS;++j)
                            if (fSwapSurfaces[next][j] || swapWord(fSwap[next],SWAP_SURFACE(j))) direct=false;
                        if (direct) {
                            __atomic_fetch_add(&pkx_checked,1,__ATOMIC_RELAXED);
                            uint32_t fence=__atomic_load_n(&p->drawn,__ATOMIC_ACQUIRE);
                            for (unsigned j=0;j<SHOWN_SLOTS;j++) if (fShown[j].sid==p->sid) {
                                readyNext=pkx_pulse_newer(s->sid,old,lastSid,lastFence,p->sid,
                                    fShown[j].drawn,fence) && pkx_pulse_ready(s,old,p,fence);
                                break;
                            }
                        }
                    }
                    if (readyNext && __atomic_load_n(&s->drawn,__ATOMIC_ACQUIRE)==old) {
                        /* The presenter owns this slot's references and drops
                         * them after show(). The next slot takes the normal
                         * fence, coherency, geometry and panel path. */
                        fSwapFirst=(fSwapFirst+1)%SWAP_QUEUE;
                        --fSwapsWaiting;
                        __atomic_fetch_add(&pkx_superseded,1,__ATOMIC_RELAXED);
                        IOLockWakeup(fSwapLock,&fSwapsWaiting,true);
                        IOLockUnlock(fSwapLock);
                        return;
                    }
                    IOLockUnlock(fSwapLock);
                } else '''+anchor)
    edit(fb,'if (repeat && checkAt<until)', 'if ((repeat || reconsider) && checkAt<until)')
    anchor='    adreno8_say("PKX-PERF poll n='
    edit(fb,anchor,r'''    adreno8_say("PKX-PERF pulse paced=%u inspected=%u superseded=%u\n",
        __atomic_load_n(&pkx_icon_paced,__ATOMIC_RELAXED),
        __atomic_load_n(&pkx_checked,__ATOMIC_RELAXED),__atomic_load_n(&pkx_superseded,__ATOMIC_RELAXED));
'''+anchor)


def metal(src):
    def change(name,before,after,count=1):
        p=src/('annibalemetal_'+name+'.inc')
        s=p.read_text()
        if s.count(before)!=count:
            raise ValueError((p.name,before[:96],s.count(before)))
        p.write_text(s.replace(before,after))

    # Keep the exact on-disk format. Only the single writer sees the fd,
    # truncation recovery and mutable record count. Prewarm reads as before.
    warm='prewarm'
    shutil.copyfile(TOOLS/'pagani_pulse_cache.inc',src/'pagani_pulse_cache.inc')
    text=(src/'annibalemetal_prewarm.inc').read_text()
    change(warm,text[text.index('Writes are one write()'):text.index('\n */\nstatic int rw_harvest_fd')],
           'The bounded utility writer owns the file and publishes immutable keys.')
    a=text.index('static void\nrw_harvest_record(')
    b=text.index('\tpthread_mutex_lock(&rw_harvest_lock);',a)
    c=text.index('\t{\n\t\tuint32_t vname_len',b)
    d=text.index('\t\tuint32_t checksum = rw_harvest_fnv1a(record, length - 4);',c)
    end=text.index('\n}',d)
    encode=text[c:d]
    if encode.count('goto done;')!=3 or encode.count('free(record);')!=1:
        raise ValueError('Review harvest serialization')
    limit=encode.index('\t\tif (wide > RW_HARVEST_MAX_BLOB)')
    encode=encode[:limit]+'''        if (wide>RW_HARVEST_MAX_BLOB || wide>PKX_CACHE_BYTES) return;
        uint32_t length=(uint32_t)wide;
        if (!pkx_cache_reserve(length)) return;
        uint8_t *record=malloc(length);
        if (!record) {
            pkx_cache_return(NULL,length);
            return;
        }
'''+encode[encode.index('\t\tuint8_t *p = record;',limit):]
    encode=encode.replace('free(record);','pkx_cache_return(record,length);').replace('goto done;','return;')
    change(warm,text[a:end],'#include "pagani_pulse_cache.inc"\n'+text[a:b]+
           '    if (pkx_cache_known(key)) return;\n'+encode+'        pkx_cache_enqueue(record,length);\n    }')
    # Delay speculative builds until the active renderer has released the
    # submission lock. Do not claim a key then sleep while another caller
    # builds its own copy because it cannot wait on a utility thread.
    a=text.index('\t\t\t/* Step aside briefly')
    b=text.index('\t\t\tif (rec.num_linked != 0 &&',a)
    change(warm,text[a:b],'')
    anchor='\t\t\tif (rw_pipe_present(job->device, key)) {'
    change(warm,anchor,text[a:b]+anchor)

    # Parallel index chains. Keep original eviction order and device matching.
    cache='pipecache'
    change(cache,'struct rw_pipe_entry *next;', 'struct rw_pipe_entry *next, *by_key, *by_render;')
    anchor='static struct rw_pipe_entry *rw_pipes;'
    change(cache,anchor,anchor+'''
static struct rw_pipe_entry *pkx_keys[256],*pkx_handles[256];
static unsigned pkx_render_slot(struct rwa_render *render)
{
    uintptr_t h=(uintptr_t)render;
    return (unsigned)(((h>>4)^(h>>12))&255);
}
/* All index changes occur under the original rw_pipes_lock. */
static void pkx_pipe_index(struct rw_pipe_entry *item)
{
    unsigned key=item->key[0],handle=pkx_render_slot(item->render);
    item->by_key=pkx_keys[key];
    item->by_render=pkx_handles[handle];
    pkx_keys[key]=pkx_handles[handle]=item;
}
static void pkx_pipe_unindex(struct rw_pipe_entry *item)
{
    struct rw_pipe_entry **a=&pkx_keys[item->key[0]],**b=&pkx_handles[pkx_render_slot(item->render)];
    while (*a && *a!=item) a=&(*a)->by_key;
    while (*b && *b!=item) b=&(*b)->by_render;
    if (*a) *a=item->by_key;
    if (*b) *b=item->by_render;
}''')
    change(cache,'struct rw_pipe_entry *e = rw_pipes; e != NULL; e = e->next',
           'struct rw_pipe_entry *e = pkx_keys[key[0]]; e != NULL; e = e->by_key',2)
    change(cache,'struct rw_pipe_entry *cur = rw_pipes; cur != NULL; cur = cur->next',
           'struct rw_pipe_entry *cur = pkx_keys[key[0]]; cur != NULL; cur = cur->by_key')
    change(cache,'e->next = rw_pipes;', 'pkx_pipe_index(e);\n\te->next = rw_pipes;')
    change(cache,'for (e = rw_pipes; e != NULL; e = e->next)',
           'for (e = pkx_handles[pkx_render_slot(render)]; e != NULL; e = e->by_render)')
    anchor='*oldest = drop->next;\n\t\trw_pipes_idle--;'
    change(cache,anchor, 'pkx_pipe_unindex(drop);\n\t\t'+anchor)
    change(cache,'*at = e->next;\n\t\t\te->next = mine;',
           'pkx_pipe_unindex(e);\n\t\t\t*at = e->next;\n\t\t\te->next = mine;')
    # getenv may itself take locks. Read the optional override before the
    # cache lock, and only once even when pipeline releases race.
    text=(src/'annibalemetal_pipecache.inc').read_text()
    a=text.index('\tstatic int configured = -1;')
    b=text.index('\n}',a)
    change(cache,text[a:b],'''    static dispatch_once_t once;
    static unsigned cap;
    dispatch_once(&once,^{
        const char *env=getenv("ANNIBALE_PIPE_IDLE_MAX");
        int requested=env ? atoi(env) : RW_PIPE_IDLE_MAX;
        cap=requested>0 ? (unsigned)requested : 1u;
    });
    return cap;''')
    change(cache,'struct rw_pipe_entry *e, *drop = NULL;',
           'const unsigned cap=rw_pipe_idle_max();\n\tstruct rw_pipe_entry *e, *drop = NULL;')
    change(cache,'if (rw_pipes_idle > rw_pipe_idle_max())','if (rw_pipes_idle > cap)')
    change(cache,'''if (!said_evict) {
\t\t\tsaid_evict = YES;
\t\t\trw_print("pipeline cache:''','''if (!__atomic_exchange_n(&said_evict, YES, __ATOMIC_RELAXED)) {
\t\t\trw_print("pipeline cache:''')
    # The completion lock also protects the sole fence worker. Block_copy
    # invokes arbitrary capture retain helpers, so run it before taking that
    # lock, including for handlers registered after the phase transition.
    for name,ivar,phase in [('Scheduled','scheduled','SCHEDULED'),('Completed','completed','FINISHED')]:
        text=(src/'annibalemetal_completion.inc').read_text()
        a=text.index('- (void)annibaleAdd'+name+':')
        b=text.index('\n}',a)
        if text[a:b].count('[handler copy]')!=2:
            raise ValueError('review handler ownership')
        change('completion',text[a:b],text[a:text.index('{',a)+1]+f'''
    if (!handler) return;
    id saved=[handler copy];
    BOOL later=NO;
    pthread_mutex_lock(&rw_completion_lock);
    if (__atomic_load_n(&_phase,__ATOMIC_ACQUIRE)<RW_CB_PHASE_{phase}) {{
        if (!_{ivar}) _{ivar}=[[NSMutableArray alloc] init];
        [_{ivar} addObject:saved];
    }} else later=YES;
    pthread_mutex_unlock(&rw_completion_lock);
    if (later) [self annibaleDeliverLater:@[ saved ]];
    [saved release];''')
    change('completion','''\tdispatch_queue_t queue = [_queue annibaleCompletionQueue];

\tif ([handlers count] == 0) {
\t\treturn;
\t}''','''    if (![handlers count]) return;
    dispatch_queue_t queue = [_queue annibaleCompletionQueue];''')
    # Use a bounded build queue for the asynchronous API in any app.
    # Preserve synchronous entry points and only hand copied descriptors
    # or retained functions to the worker. Deliver even a fallback's error
    # away from the caller's locks and from the serial compiler.
    p=src/'pagani_signal_pipeline.inc'
    s=p.read_text()
    a=s.index('static id pkx_pipeline_snapshot(')
    b=s.index('    static dispatch_once_t once;',a)
    s=s[:a]+'''static id pkx_pulse_request(id descriptor,BOOL function)
{
    if (!descriptor || (!function && ![descriptor respondsToSelector:@selector(copyWithZone:)]))
        return nil;
'''+s[b:]
    s=s.replace('for (int i=1;i<=61;i+=30)','''const char *name=getprogname();
        if (name && (pkx_flow_resources(name) || !strcmp(name,"backboardd")))
        for (int i=1;i<=61;i+=30)''')
    s=s.replace('id snapshot=[descriptor copy];','id snapshot=function ? [descriptor retain] : [descriptor copy];')
    s=s.replace('snapshot && snapshot!=descriptor','snapshot && (function || snapshot!=descriptor)')
    s+='''
static id pkx_pipeline_snapshot(id descriptor)
{
    return [descriptor isKindOfClass:[MTLRenderPipelineDescriptor class]]
           ? pkx_pulse_request(descriptor,NO) : nil;
}
'''
    p.write_text(s)
    # A transient preview extension should not replay its entire saved library
    # in parallel with building the first preview. On-demand caching stays on.
    change('device','\t\trw_prewarm_start(self, _mesa);','''        const char *process=getprogname();
        if (!process || (strcmp(process,"WeatherPoster") && strcmp(process,"AegirPoster")))
            rw_prewarm_start(self, _mesa);''')
    for unit in ('commandbuffer_submit','completion'):
        change(unit,'pkx_flow_resources(getprogname());','''pkx_flow_resources(getprogname()) ||
        (getprogname() && (!strcmp(getprogname(),"WeatherPoster") || !strcmp(getprogname(),"AegirPoster")));''')
    for descriptor in (False,True):
        args='state, reflection, error' if descriptor else 'state, error'
        kind='Descriptor' if descriptor else 'Function'
        opts=' options:options reflection:&reflection' if descriptor else ''
        ref='id reflection=nil;' if descriptor else ''
        anchor='- (void)newComputePipelineStateWith'+kind+':'
        text=(src/'annibalemetal_device_caps.inc').read_text()
        a=text.index(anchor)
        b=text.index('{',a)+1
        sig=text[a:b]
        request=('([descriptor isKindOfClass:[MTLComputePipelineDescriptor class]] ? '
                 'pkx_pulse_request(descriptor,NO) : nil)' if descriptor else 'pkx_pulse_request(function,YES)')
        change('device_caps',sig,sig+f'''
    id saved=handler ? {request} : nil;
    if (saved) {{
        dispatch_async(pkx_pipeline_queue, ^{{
            @autoreleasepool {{
                NSError *error=nil;
                {ref}
                id state=[self newComputePipelineStateWith{kind}:saved{opts} error:&error];
                pkx_pipeline_finished();
                dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0), ^{{
                    @autoreleasepool {{ handler({args}); }}
                }});
                [state release];
            }}
        }});
        [saved release];
        return;
    }}''')
        for unit in ('device','device_caps'):
            call=f'\t\thandler({args});'
            change(unit,call,f'''        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0), ^{{
            @autoreleasepool {{ handler({args}); }}
        }});''')
    change('device','\t\thandler(nil, nil, error);','''        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0), ^{
            @autoreleasepool { handler(nil,nil,error); }
        });''')
    change('stitch','\thandler(library, error);','''    if (handler) dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0), ^{
        @autoreleasepool { handler(library,error); }
    });''')
    # Route the options variant through the same reflection and error paths.
    anchor='- (id)newComputePipelineStateWithFunction:(id)function error:(NSError **)error'
    change('device_caps',anchor,'''- (id)newComputePipelineStateWithFunction:(id)function
    options:(NSUInteger)options reflection:(id *)reflection error:(NSError **)error
{
    if (reflection) *reflection=nil;
    Class internal=objc_getClass("MTLComputePipelineDescriptorInternal");
    id descriptor=internal!=Nil ? [[internal alloc] init] : (id)[[MTLComputePipelineDescriptor alloc] init];
    if (!descriptor) return [self fail:error with:@"no compute pipeline descriptor"];
    [descriptor setComputeFunction:function];
    id state=[self newComputePipelineStateWithDescriptor:descriptor options:options
                      reflection:reflection error:error];
    [descriptor release];
    return state;
}

- (void)newComputePipelineStateWithFunction:(id)function options:(NSUInteger)options
    completionHandler:(void (^)(id, id, NSError *))handler
{
    if (!handler) return;
    id saved=pkx_pulse_request(function,YES);
    void (^build)(id)=^(id input){
        @autoreleasepool {
            NSError *error=nil;
            id reflection=nil;
            id state=[self newComputePipelineStateWithFunction:input options:options
                              reflection:&reflection error:&error];
            if (saved) pkx_pipeline_finished();
            dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0), ^{
                @autoreleasepool { handler(state,reflection,error); }
            });
            [state release];
        }
    };
    if (!saved) { build(function); return; }
    dispatch_async(pkx_pipeline_queue, ^{ build(saved); });
    [saved release];
}

'''+anchor)
