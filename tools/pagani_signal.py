"""Submission wakeups and bounded IOSurface tracking for dual-signal only."""
from pathlib import Path
import shutil
import plistlib

TOOLS = Path(__file__).parent


def pack_animation_assets(full, dest):
    """Make just the two new panel variants self-contained for bundle copies."""
    from pagani_gallery import ANIMATED,PANEL_CLASS,NEAREST,STOCK
    original=full/'Library/Wallpaper/Collections'
    overlay=dest/'root/wall/Collections'
    plan=[]
    for name,(ident,count) in ANIMATED.items():
        variants=(overlay/name/'Wallpapers').glob(f'{ident}.*-{PANEL_CLASS}.wallpaper')
        variant,=variants
        meta=plistlib.loads((variant/'Wallpaper.plist').read_bytes())
        if meta['identifier']!=ident or meta['logicalScreenClass']!=PANEL_CLASS:
            raise ValueError('unexpected animated panel variant')
        targets=sorted(variant.glob('*.ca/assets'))
        if len(targets)!=count:
            raise ValueError('incomplete layer list')
        for target in targets:
            rel=Path(target.relative_to(overlay).as_posix().replace(PANEL_CLASS,NEAREST))
            source=original/rel
            if (not target.is_symlink() or target.readlink()!=STOCK/rel or
                    source.is_symlink() or not source.is_dir() or
                    source.resolve()!=source or any(not p.is_file() or p.is_symlink() for p in source.iterdir())):
                raise ValueError(f'unexpected stock image directory {rel}')
            plan.append((target,source))
    files=[p for _,source in plan for p in source.iterdir()]
    if len(plan)!=5 or len(files)!=24 or sum(p.stat().st_size for p in files)>15*1024**2:
        raise ValueError('review 24B119 wallpaper package size')
    for target,source in plan:
        target.unlink()
        shutil.copytree(source,target)


def configure(tree, edit):
    kit=tree/'iokit/Kernel'
    gpu=kit/'AnnibaleGPU.cpp'
    fb=kit/'MiniIOMobileFramebuffer.cpp'
    submit=kit/'AnnibaleGPUSubmit.inc'
    shutil.copyfile(TOOLS/'pagani_signal_wait.h',kit/'pagani_signal_wait.h')
    anchor='#include "AnnibaleGPUWait.inc"'
    edit(gpu,anchor,anchor+'\n#include "pagani_signal_wait.h"')
    edit(submit,'b->surface->drawn = request->fence;',
         'pkx_draw_publish(b->surface,request->fence);')
    edit(gpu,'uint32_t fence = surface->drawn;',
         'uint32_t fence = __atomic_load_n(&surface->drawn,__ATOMIC_ACQUIRE);')
    anchor='#include "pagani_deadline.h"'
    edit(fb,anchor,anchor+'''
extern bool pkx_wait_submission(MiniIOSurface *,uint32_t,uint64_t);''')
    # Keep the existing stale-frame and repeat tests. Bound sleeps by the
    # original absolute cutoff, even if a swap-queue inspection was slow.
    edit(fb,'''                delay_for_interval(step, NSEC_PER_USEC);
                ++polls;''','''                unsigned until=SWAP_NEW_MS*1000u;
                if (repeat && checkAt<until) until=checkAt;
                if (spent+4000u<until) until=(unsigned)spent+4000u;
                uint64_t ticks;
                nanoseconds_to_absolutetime((uint64_t)until*NSEC_PER_USEC,&ticks);
                if (!pkx_wait_submission(s,fShown[slot].drawn,waitStart+ticks)) {
                    /* No contention on fSwapLock while waiting on the GPU. */
                    uint64_t now=micros(mach_absolute_time()-waitStart);
                    if (now<until) {
                        if (step>until-now) step=(unsigned)(until-now);
                        delay_for_interval(step,NSEC_PER_USEC);
                    }
                }
                ++polls;''')
    # Preserve the full 64-bit exit reason as two numeric fields in Data.
    # Use only identifiers for the existing, explicitly selected processes.
    anchor='''                ns/1000000,app,proc_getpid(p),WIFSIGNALED(rv) ? WTERMSIG(rv) : 0,
                exit_reason ? exit_reason->osr_namespace : 0,exit_reason ? exit_reason->osr_code : 0ull);
            loader_log_line(line);'''
    edit(tree/'kern_exit.c',anchor,anchor+r'''
            unsigned who=!strcmp(app,"Preferences")?1:!strcmp(app,"PosterBoard")?2:
                !strcmp(app,"CollectionsPoster")?3:!strcmp(app,"MercuryPosterExtension")?4:
                !strcmp(app,"AegirPoster")?5:6;
            uint64_t code=exit_reason ? exit_reason->osr_code : 0;
            snprintf(line,sizeof line,"PKX-GAL stop %u %d %d %u %u %u\n",
                who,proc_getpid(p),WIFSIGNALED(rv) ? WTERMSIG(rv) : 0,
                exit_reason ? exit_reason->osr_namespace : 0,(unsigned)code,(unsigned)(code>>32));
            loader_log_line(line);''')
    loader=tree/'loader_return.c'
    edit(tree/'pagani_stride_events.h','#define PKX_EVENT_ROWS 192u','#define PKX_EVENT_ROWS 320u')
    # Numeric-only records have their own transport. Keep the EFI
    # budget available for the existing human-readable lines.
    anchor='__atomic_store_n(&pkx_event_count,n+1,__ATOMIC_RELEASE);'
    edit(loader,anchor,anchor+'''
            if (row[0]>=13 && row[0]!=15) return false;''')
    # Same-task numeric hints only. No port lookup, thread suspension, or
    # dereference of IPC objects. A second check rejects a changing sample.
    anchor='unsigned pkx_current_main_hint(void);'
    edit(loader,anchor,anchor+'''
void pkx_current_main_detail(uint32_t *);
void pkx_current_main_detail(uint32_t *out)
{
    task_t task=current_task();
    thread_t th;
    if (!task_lock_try(task)) return;
    queue_iterate(&task->threads,th,thread_t,task_threads) {
        if (!(thread_get_tag(th)&THREAD_TAG_MAINTHREAD)) continue;
        unsigned hint=thread_get_block_hint(th);
        uint64_t at=__atomic_load_n(&th->last_run_time,__ATOMIC_RELAXED);
        int state=__atomic_load_n(&th->state,__ATOMIC_RELAXED);
        unsigned info=((state&TH_WAIT)?1:0) | ((state&TH_SUSP)?2:0) |
                      ((state&TH_RUN)?4:0) | ((task->suspend_count || task->user_stop_count)?8:0);
        if ((state&TH_WAIT) && hint==kThreadWaitPortReceive) {
            uint64_t opt=__atomic_load_n(&th->ith_option,__ATOMIC_RELAXED);
            if (opt&MACH_RCV_SYNC_WAIT) info|=16;
            if (opt&MACH_RCV_TIMEOUT) info|=32;
            if (opt&MACH_SEND_MSG) info|=64;
        }
        uint64_t now=mach_absolute_time(), ns;
        if (at && at<=now && at==__atomic_load_n(&th->last_run_time,__ATOMIC_RELAXED) &&
            state==__atomic_load_n(&th->state,__ATOMIC_RELAXED) && hint==thread_get_block_hint(th)) {
            absolutetime_to_nanoseconds(now-at,&ns);
            out[0]=hint;
            out[1]=info;
            out[2]=(uint32_t)(ns/1000000);
        }
        break;
    }
    task_unlock(task);
}''')
    anchor='static int pkx_main_hint(struct sysctl_oid *oidp, void *arg1, int arg2, struct sysctl_req *req)'
    edit(tree/'apfs_rw.c',anchor,'''static int pkx_main_detail(struct sysctl_oid *oidp, void *arg1, int arg2, struct sysctl_req *req)
{
    (void)oidp; (void)arg1; (void)arg2;
    extern void pkx_current_main_detail(uint32_t *);
    uint32_t out[3]={255,0,0};
    pkx_current_main_detail(out);
    return SYSCTL_OUT(req,out,sizeof(out));
}
SYSCTL_PROC(_kern, OID_AUTO, pkx_main_detail, CTLTYPE_OPAQUE | CTLFLAG_RD | CTLFLAG_LOCKED,
    NULL, 0, pkx_main_detail, "S,pkx_main_detail", "Main thread scheduling and receiver flags");
'''+anchor)


def metal(src):
    def edit(name, before, after):
        path=src/('annibalemetal_'+name+'.inc')
        text=path.read_text()
        if text.count(before)!=1:
            raise ValueError(f'Review {path}: {before[:100]}')
        path.write_text(text.replace(before,after))

    complete='completion'
    command='commandbuffer'
    submit='commandbuffer_submit'
    shutil.copyfile(TOOLS/'pagani_signal_surface.h',src/'pagani_signal_surface.h')
    text=(src/'annibalemetal_completion.inc').read_text()
    first=text.index('struct rw_completion {')
    node=text[first:text.index('\n};',first)+3]
    # One single-use buffer owns its own FIFO node. The queue retains it,
    # and the worker saves next before releasing the buffer. Avoid an
    # allocation failure overtaking older pending fences on a direct path.
    edit(complete,node,'')
    anchor='@implementation AnnibaleMetalCommandBuffer {'
    edit(command,anchor,node+'\n\n'+anchor+'\n\tstruct rw_completion _pkxItem;')
    edit(complete,'struct rw_completion *item = calloc(1, sizeof(*item));',
         'struct rw_completion *item = &_pkxItem;')
    edit(complete,'if (item == NULL || !worker_ready) {','if (!worker_ready) {')
    edit(complete,'\t\tfree(item);\n\t\tpthread_mutex_unlock(&rw_commit_lock);',
         '''        pthread_mutex_unlock(&rw_commit_lock);
        /* Thread creation failed for this client. Serialize fallback
         * completions after dropping the encoder lock. */
        pthread_mutex_lock(&rw_completion_lock);
        while ((uint32_t)rw_completed_commit != commit-1u)
            pthread_cond_wait(&rw_completion_done,&rw_completion_lock);
        pthread_mutex_unlock(&rw_completion_lock);''')
    edit(complete,'\t\t\tfree(item);\n\t\t\titem = next;', '\t\t\titem = next;')
    edit(complete,'item->buffer = [self retain];','item->next = NULL;\n\titem->buffer = [self retain];')
    a=text.index('#define RW_SURFACE_WRITES 256')
    b=text.index('static void\nrw_surface_commit_mark',a)
    edit(complete,text[a:b],'''#include "pagani_signal_surface.h"
static struct pkx_sid_table pkx_sid;
static uint64_t rw_completed_commit;

''')
    a=text.index('\tfor (;;) {',b)
    b=text.index('\tpthread_mutex_unlock(&rw_completion_lock);',a)
    if 'deadline.tv_sec += 4' not in text[a:b]:
        raise ValueError('unexpected surface publication')
    edit(complete,text[a:b],'''    pkx_sid_mark(&pkx_sid,sid,pkx_sid_serial(rw_completed_commit,commit),rw_completed_commit);
    __atomic_store_n(&pkx_sid_peak,pkx_sid.peak,__ATOMIC_RELAXED);
    __atomic_store_n(&pkx_sid_spills,pkx_sid.spills,__ATOMIC_RELAXED);
''')
    a=text.index('\tunsigned target = 0;',b)
    b=text.index('\t\tstruct timespec deadline;',a)
    edit(complete,text[a:b],'''    uint64_t target=pkx_sid_target(&pkx_sid,sid);
    if (target>rw_completed_commit) {
        __atomic_fetch_add(&pkx_sid_waits,1,__ATOMIC_RELAXED);
        uint64_t began=rw_now_us();
''')
    anchor='if (pthread_cond_timedwait(&rw_completion_done, &rw_completion_lock, &deadline) != 0) {'
    edit(complete,anchor,anchor+'''
                __atomic_fetch_add(&pkx_sid_expired,1,__ATOMIC_RELAXED);''')
    anchor='\t}\n\tpthread_mutex_unlock(&rw_completion_lock);\n}\n\nstatic dispatch_queue_t'
    edit(complete,anchor,'''        uint64_t elapsed=rw_now_us()-began;
        if (elapsed>__atomic_load_n(&pkx_sid_longest,__ATOMIC_RELAXED))
            __atomic_store_n(&pkx_sid_longest,(unsigned)(elapsed>0xffffffffu ? 0xffffffffu : elapsed),__ATOMIC_RELAXED);
'''+anchor)
    edit(complete,'rw_completed_commit = commit;',
         'rw_completed_commit = pkx_sid_serial(rw_completed_commit,commit);')
    # Sample off the main thread after a first render and after long idle
    # gaps. Stop after four pairs per process, including failed requests.
    anchor='static void pkx_flow_sample(void *unused)'
    edit(command,anchor,'''static unsigned pkx_sid_peak,pkx_sid_spills,pkx_sid_waits,pkx_sid_expired,pkx_sid_longest;
'''+anchor)
    anchor='if (fd>=0) { (void)write(fd,line,(size_t)n); close(fd); }\n}\nstatic void pkx_flow_start(void)\n{\n    if (PKX_FLOW_ADD(started,1)) return;'
    edit(command,anchor,r'''if (fd<0) return;
    (void)write(fd,line,(size_t)n);
#define PKX_SID_READ(x) __atomic_load_n(&pkx_sid_##x,__ATOMIC_RELAXED)
    n=snprintf(line,sizeof line,"PKX-WALL sid %d %u %u %u %u %u\n",getpid(),
        PKX_SID_READ(peak),PKX_SID_READ(spills),PKX_SID_READ(waits),
        PKX_SID_READ(expired),PKX_SID_READ(longest));
#undef PKX_SID_READ
    if (n>0 && n<(int)sizeof line) (void)write(fd,line,(size_t)n);
    close(fd);
}
static void pkx_flow_start(uint64_t started)
{
    static unsigned last_ms, pairs;
    unsigned ms=(unsigned)(rw_ticks_us(started)/1000);
    unsigned first=!PKX_FLOW_ADD(started,1);
    unsigned old=__atomic_exchange_n(&last_ms,ms,__ATOMIC_RELAXED);
    if (!first && (ms<=old || ms-old<10000)) return;
    if (__atomic_fetch_add(&pairs,1,__ATOMIC_RELAXED)>=4) return;''')
    edit(submit,'if (preview && !on_defer_q) pkx_flow_start();',
         'if (preview && !on_defer_q) pkx_flow_start(started);')
    # The same processes are counted at commit and at completion.
    edit(submit,'const bool preview = pkx_flow_preview(getprogname());',
         'const bool preview = pkx_flow_resources(getprogname());')
    edit(complete,'bool preview=pkx_flow_preview(getprogname());',
         'bool preview=pkx_flow_resources(getprogname());')
    # Only callback-based render pipeline creation. Snapshot all descriptor
    # state on the caller, then let the same driver do the actual creation.
    # Do not run a caller callback on the serial compiler queue.
    anchor='@implementation AnnibaleMetalDevice'
    helper=TOOLS/'pagani_signal_pipeline.inc'
    shutil.copyfile(helper,src/helper.name)
    edit('device',anchor,'#include "pagani_signal_pipeline.inc"\n'+anchor)
    text=(src/'annibalemetal_device.inc').read_text()
    a=text.index(' * Building synchronously and calling the handler')
    b=text.index(' */',a)
    edit('device',text[a:b],' * UI clients can also enqueue a copy on the bounded compiler queue.\n')
    for extra in (False,True):
        sig='id, id, NSError *' if extra else 'id, NSError *'
        anchor=('- (void)newRenderPipelineStateWithDescriptor:(id)descriptor\n'+
                ('\t\t\t\t     options:(NSUInteger)options\n' if extra else '')+
                '\t\t\t   completionHandler:(void (^)('+sig+'))handler\n{\n\tNSError *error = nil;')
        options='options:options reflection:&reflection ' if extra else ''
        args='state, reflection, error' if extra else 'state, error'
        reflection='id reflection=nil;' if extra else ''
        edit('device',anchor,anchor[:-len('\tNSError *error = nil;')]+f'''    id snapshot=handler ? pkx_pipeline_snapshot(descriptor) : nil;
    if (snapshot) {{
        dispatch_async(pkx_pipeline_queue, ^{{
            @autoreleasepool {{
                NSError *error=nil;
                {reflection}
                id state=[self newRenderPipelineStateWithDescriptor:snapshot {options}error:&error];
                pkx_pipeline_finished();
                dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0), ^{{
                    @autoreleasepool {{ handler({args}); }}
                }});
                [state release];
            }}
        }});
        [snapshot release];
        return;
    }}
    NSError *error = nil;''')
