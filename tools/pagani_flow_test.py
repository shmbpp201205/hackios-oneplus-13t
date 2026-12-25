"""Host-only concurrency, driver provenance and packed dual-flow checks."""
from pathlib import Path
import hashlib
import json
import shutil
import subprocess
import tempfile
from pagani_driver_manifest import FILES, load
from pagani_flow import apply
from pagani_stride_test import readback, project
from pagani_gallery_test import check
from pagani_graphics_report import preview_flow


HOST = r'''
#include <assert.h>
#include <pthread.h>
#include <stdint.h>
#include <stdatomic.h>
typedef void *dispatch_queue_t;
struct rwa_buffer { atomic_uint calls, ready; };
#include "pagani_flow.h"

static struct pkx_flow_lane a,b;
static pthread_mutex_t lock=PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t changed=PTHREAD_COND_INITIALIZER;
static unsigned waiting, signal_value, done;
static void *consumer(void *unused)
{
    (void)unused;
    pthread_mutex_lock(&lock);
    waiting=1;
    pthread_cond_signal(&changed);
    while (!signal_value) pthread_cond_wait(&changed,&lock);
    assert(signal_value==1 && !done);
    pkx_flow_pop(&a);
    assert(pkx_flow_defer(&a,false));
    done=1;
    pkx_flow_pop(&a);
    pthread_mutex_unlock(&lock);
    return NULL;
}
static struct rwa_buffer resource;
static unsigned char shared;
static pthread_barrier_t entered;
static void expose(struct rwa_buffer *r, unsigned fresh)
{
    assert(r==&resource && !fresh);
    atomic_fetch_add(&r->calls,1);
    /* Both first readers must reach AIR before either can return. */
    pthread_barrier_wait(&entered);
    atomic_store(&r->ready,1);
}
static void *reader(void *unused)
{
    (void)unused;
    pkx_flow_expose(&shared,&resource,expose);
    assert(atomic_load(&resource.ready));
    return NULL;
}
int main(void)
{
    pthread_t worker, other;
    assert(!pkx_flow_defer(&a,false) && pkx_flow_defer(&a,true));
    pkx_flow_push(&a);
    assert(!pthread_create(&worker,NULL,consumer,NULL));
    pthread_mutex_lock(&lock);
    while (!waiting) pthread_cond_wait(&changed,&lock);
    assert(pkx_flow_defer(&a,false));
    pkx_flow_push(&a);
    /* With a single process-wide pending count the producer cannot run. */
    assert(!pkx_flow_defer(&b,false));
    assert(!done);
    signal_value=1;
    pthread_cond_signal(&changed);
    pthread_mutex_unlock(&lock);
    assert(!pthread_join(worker,NULL));
    assert(done && !pkx_flow_defer(&a,false));
    pkx_flow_expose(&shared,NULL,expose);
    pkx_flow_expose(&shared,&resource,NULL);
    assert(!shared);
    assert(!pthread_barrier_init(&entered,NULL,2));
    assert(!pthread_create(&worker,NULL,reader,NULL));
    assert(!pthread_create(&other,NULL,reader,NULL));
    assert(!pthread_join(worker,NULL) && !pthread_join(other,NULL));
    pthread_barrier_destroy(&entered);
    for (unsigned i=0; i<100000; i++) pkx_flow_expose(&shared,&resource,expose);
    assert(atomic_load(&resource.calls)==2);
    assert(!pkx_flow_resources(NULL) && !pkx_flow_resources("UnrelatedApp"));
    assert(!pkx_flow_resources("CollectionsPoster2") && pkx_flow_resources("Preferences"));
    assert(pkx_flow_preview("CollectionsPoster") && pkx_flow_preview("PosterBoard"));
    assert(!pkx_flow_preview("SpringBoard") && pkx_flow_resources("SpringBoard"));
    const char *names[]={NULL,"glass_background_h","glass_foreground_a","narrow_blur_y",
        "variable_blur_x","downsample2","upsample1","inplace_copy_color"};
    for (unsigned i=0;i<8;i++) assert(pkx_flow_kind(names[i])==i);
    assert(pkx_flow_kind("glassBackground_v1")==1 && pkx_flow_kind("glassForeground_v1")==2);
    assert(!pkx_flow_kind("glassBackground_v11") && !pkx_flow_kind("glass_foreground"));
    return 0;
}
'''


def host(tmp):
    sample='PKX-WALL flow 382 203876 70 65 4 1 2 3 40 25\n'
    marker='PAGANI-TRIAL pkx-flow-128\n'
    assert preview_flow(sample)==[] and preview_flow(marker+sample[:-5])==[]
    assert preview_flow(marker+'PAGANI-TRIAL pkx-frames-128\n'+sample)==[]
    row,=preview_flow(marker*3+sample)
    assert row['pid']==382 and row['in_event']==1 and row['at_commit_lock']==2
    assert row['in_completion_wait']==3 and row['selected']==40 and row['full']==25
    binary=tmp/'policy'
    subprocess.run(['clang','-std=gnu11','-Wall','-Wextra','-Werror','-O2','-pthread',
                    '-fsanitize=address,undefined','-I',project/'tools','-x','c','-','-o',binary],
                   input=HOST,text=True,check=True)
    subprocess.run([binary],timeout=8,check=True)
    print('PASS independent event producer, FIFO drain, concurrent exposure, clients and shader tags')


def verify(tmp):
    folder=project/'private/ios27-24B119/build/full-128/dual-flow'
    record=json.loads((folder/'flow-driver.json').read_bytes())
    base=Path('/tmp/ios27-24B119/graphics-k90')
    lib, files=load(record['receipt'],base)
    before, old=load(base/'metal.o7t7Y764/graphics.json',base)
    assert files==record['files'] and files[FILES[-1]]!=old[FILES[-1]]
    assert all(files[k]==old[k] for k in FILES[:-1])
    # Re-apply to the last tested source. Catch drift in the staged plugin.
    staged=tmp/'source'
    shutil.copytree(before.parent/'src',staged)
    apply(staged)
    def manifest(tree):
        return {p.name:hashlib.sha256(p.read_bytes()).digest() for p in tree.iterdir() if p.is_file()}
    assert manifest(staged)==manifest(lib.parent/'src')
    def fragment(name):
        return (staged/('annibalemetal_'+name+'.inc')).read_text()
    s=fragment('commandbuffer_submit')
    assert 'defer_pending' not in s and '_Thread_local' not in s
    assert s.index('timeoutMS:5000')<s.index('pthread_mutex_lock(&rw_commit_lock)')<s.index('pkx_flow_defer(')
    assert s.index('pkx_flow_push(')<s.index('dispatch_async(lane->worker')<s.index('pkx_flow_pop(')
    assert s.count('annibaleReturnSlot]')==2 and '[retained pkxCommitDeferred:YES]' in s
    assert 'if ((pkx_trace || pkx_select) && mesa.pkx_refresh)' in s
    assert 'else mesa.buffer_textures_refresh' in s and 'if (!pkx_trace && (mark->pipeline' in s
    assert 'mesa.buffer_textures_writeback' in s and 'mesa.fence_take' in s
    c=fragment('completion')
    normal=c[c.index('- (void)annibaleCompleteLater:'):c.index('/* On the completion thread. */')]
    assert normal.count('pthread_mutex_unlock(&rw_commit_lock)')==2
    assert normal.index('pthread_mutex_unlock(&rw_commit_lock)')<normal.index('[buffer annibaleCompleteWithFence:')
    assert normal.index('*rw_completion_tail = item;')<normal.rindex('pthread_mutex_unlock(&rw_commit_lock)')
    assert 'dispatch_async(queue != nil ? queue : rw_handler_queue()' in c
    assert 'setSignaledValue:work->sharedEventValue' in c and 'pthread_cond_wait(&rw_completion_done' in c
    for name,digest in files.items():
        data=subprocess.check_output(['/tmp/ios27-24B119/bin/apfs-tool','cat',
                                      folder/'root-phone.apfs','/lib/'+name])
        assert hashlib.sha256(data).hexdigest()==digest
        if name==FILES[-1]:
            for tag in [b'pkxCommitDeferred:', b'annibale.metal.flow.eventwait',
                        b'PKX-WALL flow ', b'pkxFlowKind', b'rwa_pkx_refresh']:
                assert tag in data
    assert b'PKX-WALL flow ' in (folder/'loader.efi').read_bytes()
    print('PASS staged source replay, wait placement, ordered completion, packed plugin, AIR and loader')


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as temp:
        host(Path(temp))
        verify(Path(temp))
    args=readback('flow')
    assert args==readback('frames')
    assert {'cpus=4','bootcpu=2','thermal=1','loader_return_after=300'}<=set(args)
    check('flow')
    print('PASS four-core dual-flow payload, unchanged boot arguments and 300s return')
