"""Exercise the generated Metal code and the actual temporary image, host only."""
import json
from pathlib import Path
import subprocess
import tempfile

from pagani_driver_manifest import load
from pagani_pulse_test import packed
from pagani_stride_report import events,launch_report,ROW,TEMPO_MODULES
from pagani_stride_test import project,should_fail,milestones
from pagani_tempo_report import frame_groups,metal_windows,motion


PREAMBLE=r'''
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include <pthread.h>
#include <openssl/sha.h>
#include "pagani_tempo.h"
#define CC_SHA256_CTX SHA256_CTX
#define CC_SHA256_Init SHA256_Init
#define CC_SHA256_Update SHA256_Update
#define CC_SHA256_Final SHA256_Final
#define CC_SHA256_DIGEST_LENGTH SHA256_DIGEST_LENGTH
#define CC_LONG unsigned
#define RW_COMPUTE_BUCKETS 256
#define RW_COMPUTE_PIPE_IDLE_MAX 2
#define os_unfair_lock pthread_mutex_t
#define OS_UNFAIR_LOCK_INIT PTHREAD_MUTEX_INITIALIZER
#define os_unfair_lock_lock pthread_mutex_lock
#define os_unfair_lock_unlock pthread_mutex_unlock
struct rwa_device {unsigned index;};
struct rwa_compute {unsigned freed;};
struct rwa_compute_info {unsigned value;};
static void destroy(struct rwa_compute *p) {assert(p && !p->freed++);}
static struct {void (*compute_destroy)(struct rwa_compute *);} mesa={destroy};
'''

TEST=r'''
#include "pagani_tempo_graph.inc"
static unsigned permits;
static void *reserve(void *unused) {
    (void)unused;
    for(unsigned i=0;i<1000;i++) pkx_graph_reserve(&permits);
    return NULL;
}
static void test_graph(void) {
    unsigned char module[]={7,3,5,9},k[32],v[32];
    int args[]={0,1},branch[]={-1};
    unsigned after[]={0};
    struct rwa_stitch_node nodes[]={{module,4,"shader",2,args,0,NULL},
        {NULL,0,NULL,1,branch,1,after}};
    struct rwa_stitch_input inputs[]={{0,2,0,0},{2,1,128,1}};
    struct rwa_stitched_kernel graph={{"graph",2,nodes,UINT32_MAX},2,inputs};
    assert(pkx_graph_key(k,&graph));
#define DIFFER(field,value) do { __typeof__(field) save=(field); (field)=(value); \
    assert(pkx_graph_key(v,&graph) && memcmp(k,v,sizeof(k))); field=save; } while(0)
    DIFFER(module[1],33); DIFFER(graph.graph.name,"other");
    DIFFER(graph.graph.output,0); DIFFER(nodes[0].function,"other");
    DIFFER(nodes[0].size,3); DIFFER(nodes[1].function,"");
    DIFFER(args[0],1); DIFFER(branch[0],0); DIFFER(after[0],1);
    DIFFER(nodes[1].num_after,0); DIFFER(inputs[1].kind,1);
    DIFFER(inputs[1].binding,4); DIFFER(inputs[1].byte_offset,1ULL<<34);
    DIFFER(inputs[1].dereference,0); DIFFER(graph.num_inputs,1);
    struct rwa_stitch_input copy[2];
    memset(copy,0xa5,sizeof copy);
    for (int i=0;i<2;i++) {
        copy[i].kind=inputs[i].kind; copy[i].binding=inputs[i].binding;
        copy[i].byte_offset=inputs[i].byte_offset; copy[i].dereference=inputs[i].dereference;
    }
    graph.inputs=copy;
    assert(pkx_graph_key(v,&graph) && !memcmp(k,v,sizeof(k)));
    nodes[0].size=8388609;
    assert(!pkx_graph_key(v,&graph));
    nodes[0].size=4; graph.inputs=NULL;
    assert(!pkx_graph_key(v,&graph));
    pthread_t workers[8];
    for(int i=0;i<8;i++) assert(!pthread_create(workers+i,NULL,reserve,NULL));
    for(int i=0;i<8;i++) assert(!pthread_join(workers[i],NULL));
    assert(permits==32);
    struct rwa_device a={0},b={1};
    struct rwa_compute h[4]={0};
    struct rwa_compute_info info={1234},out={0};
    rw_compute_pipe_keep(&a,k,h,&info);
    rw_compute_pipe_keep(&a,k,h+1,&info);
    rw_compute_pipe_release(h+1);
    assert(h[1].freed && !rw_compute_pipe_find(&b,k,&out));
    assert(rw_compute_pipe_find(&a,k,&out)==h && out.value==1234);
    rw_compute_pipe_release(h);
    assert(!rw_compute_pipes_idle && !h->freed);
    rw_compute_pipe_release(h);
    assert(rw_compute_pipes_idle==1);
    rw_compute_pipe_keep(&b,k,h+2,&info);
    rw_compute_pipe_release(h+2);
    k[31]^=1;
    rw_compute_pipe_keep(&a,k,h+3,&info);
    rw_compute_pipe_release(h+3);
    assert(h->freed && !h[3].freed);
    rw_compute_pipe_forget(&a); rw_compute_pipe_forget(&b);
    assert(!rw_compute_pipes_idle && h[2].freed && h[3].freed);
}
static void test_uploads(void) {
    struct pkx_idle_uploads p={0},other={0};
    struct pkx_command_uploads u={0};
    unsigned slots[65]={0};
    for(unsigned f=0;f<16;f++) {
        assert(pkx_upload_retired(f&1,f&2,f&4,f&8)==(f==1));
        assert(pkx_plain_dispatch(f&1,f&2,f&4,f&8)==(f==1));
    }
    assert(!pkx_can_upload(NULL,NULL,128) && !pkx_can_upload(NULL,slots,0));
    assert(!pkx_can_upload(&u,slots,4097) && pkx_can_upload(&u,slots,4096));
    for (unsigned i=0;i<64;i++) {
        assert(pkx_can_upload(&u,slots,16));
        u.items[u.count++]=(struct pkx_upload){slots+i,16+i};
    }
    assert(!pkx_can_upload(&u,slots,16));
    pkx_upload_return(&p,&u);
    assert(!p.count && u.count==64);
    u.retired=true; pkx_upload_return(&p,&u);
    assert(!u.count && p.count==64 && !pkx_upload_take(&other,16));
    u.items[u.count++]=(struct pkx_upload){slots+64,16};
    pkx_upload_return(&p,&u); assert(u.count==1 && p.count==64);
    for (unsigned i=0;i<64;i++) {
        unsigned j=i*37%64;
        assert(pkx_upload_take(&p,16+j)==slots+j);
        assert(!pkx_upload_take(&p,16+j));
    }
    pkx_upload_return(&p,&u);
    assert(!u.count && pkx_upload_take(&p,16)==slots+64 && !p.count);
}
int main(void) { test_graph(); test_uploads(); return 0; }
'''


def native(tmp,src):
    abi=(src/'air_metal_copy.h').read_text()
    cache=(src/'annibalemetal_pipecache.inc').read_text()
    code=(PREAMBLE+abi[abi.index('struct rwa_stitch_node {'):
         abi.index('struct rwa_compute;',abi.index('struct rwa_stitched_kernel {'))]
         +cache[cache.index('static void\nrw_pipe_add_bytes'):cache.index('/* The key over byte input')]
         +cache[cache.index('struct rw_compute_pipe_entry {'):cache.index('static char rw_air_sha_assoc_key;')]
         +cache[cache.index('static struct rwa_compute *\nrw_compute_pipe_find'):
                cache.index('/* The device is closing')]+TEST)
    exe=tmp/'native'
    subprocess.run(['clang','-std=gnu11','-pthread','-Wall','-Wextra','-Werror','-O2',
                    '-Wno-deprecated-declarations','-fsanitize=address,undefined','-I',src,
                    '-x','c','-','-lcrypto','-o',exe],input=code,text=True,check=True)
    subprocess.run([exe],check=True,timeout=10)
    print('PASS exact-length uploads, capacity, failed/busy fences, dispatch fallbacks, '
          'graph inputs, 8-way reserve, duplicate, device ownership and eviction')


def window_test():
    def sample(token,end):
        return [(end,f'PKX-MTL {key} {token} {end} {values}') for key,values in
                [('span','10 1200 800 230'),('work','7 270 0 100'),('pool','0 0 3 1')]]
    data=sample(129,30010)+sample(129,40020)+sample(129,50005)
    data.append((50005,'PKX-MTL build 129 50005 0 0 3 9'))
    def result(rows,lo=30010,hi=50005):
        return '\n'.join(metal_windows(rows,lo,hi))
    text=result(reversed(data))
    assert 'commits 20' in text and '75.00%' in text and '[0, 0, 3, 9]' in text
    assert 'commits 10' in result(data,30011) and not result(data,30011,50004)
    assert not result(data[:3]+data[6:]) and not result(data[:4]+data[5:])
    assert not result(data[:3]+sample(133,40020)+sample(130,50005))
    mixed=result(data+sample(130,30020)+sample(130,40010))
    assert 'iconservicesagent 32' in mixed and 'commits 20' in mixed and 'commits 10' in mixed
    saturated=data[:6]
    saturated[3]=(40020,'PKX-MTL span 129 40020 10 4294967295 800 230')
    assert not result(saturated)
    should_fail(result,data+data[:1])
    print('PASS Metal timing boundaries, gaps, incomplete rows, PID and role changes, saturation and duplicates')
    base=motion.Frame(*([0]*len(motion.Frame._fields)))
    previous=base._replace(gesture=1,prev=16700,entry=16000,start=16700,wait_start=16800,
                           ready=17000,shown=24000,copy_end=24990,done=25000,prior=1,fence=2,
                           submit_start=15000,submitted=15500,flags=motion.WINDOW)
    late=base._replace(gesture=1,prev=25000,done=50000,entry=42000,start=42000,wait_start=42100,
                       ready=42600,shown=48921,copy_end=49990,prior=2,fence=3,
                       submit_start=40000,submitted=40500,fence_us=500,transfers=3,
                       flags=motion.WINDOW|motion.TRANSFER|motion.WRITE|motion.DETAIL)
    frames=motion.parse(motion.ROW.pack(*previous)+motion.ROW.pack(*late))
    slow,quick=frame_groups(frames,{r.done:r for r in frames})
    assert '>=25ms n 1' in slow and 'tail 17000 us' in slow and 'completion wait 500 us' in slow
    assert 'before present 1' in slow and 'before target submit 1' in slow
    assert '<25ms n 1' in quick and 'tail 0 us' in quick and 'n/a' in quick
    print('PASS motion split at 25 ms, preceding frame, overlapping present and missing wait details')


def transport(tmp):
    from pagani_crash import images
    assert len(set(TEMPO_MODULES))==64
    assert set(TEMPO_MODULES[32:])<={Path(i).name for i in images.values()}
    milestones(tmp)
    probe=tmp/'probe-tempo'
    subprocess.run(['clang','-Wall','-Wextra','-Werror','-fsanitize=address,undefined',
                    '-DPKX_TEMPO=1','-I',project/'tools',tmp/'probe.c','-o',probe],check=True)
    lines=['PKX-GAL site 2 200 244883 16385 0 0',
           'PKX-MTL span 129 70020 40 1200 800 230',
           'PKX-MTL work 129 70020 7 270 0 100',
           'PKX-MTL pool 802 90000 100 67 23 6',
           'PKX-MTL build 802 90000 7 3 25 6']
    bad=[lines[0].replace('16385','65'),lines[1].replace('129','128'),
         lines[1].replace('129','2'),lines[2].replace('70020','285001'),
         lines[3].replace('100','66'),lines[4]+' 2']
    data=subprocess.check_output([probe],input=('\n'.join(lines+bad)+'\n').encode())
    decoded=events(data,tempo=True)
    assert [s for _,s in decoded]==lines
    report=list(launch_report(decoded))
    assert 'RealityFoundation' in report[0] and 'backboardd 32' in report[1]
    assert 'iconservicesagent 200' in report[3] and 'stitched cache hits 6' in report[4]
    should_fail(lambda b:events(b,pulse=True),data[ROW.size:])
    for row in [(21,129,80000,5,6,0,0,90000),(19,128,80000,5,0,0,0,90000),
                (18,1,201,30000,65,0,0,30070)]:
        should_fail(lambda b:events(b,tempo=True),ROW.pack(*row))
    assert len(events(data[:ROW.size]*448,tempo=True))==448
    should_fail(lambda b:events(b,tempo=True),data[:ROW.size]*449)
    print('PASS 32 additional modules in 24B119, 4 Metal event types, invalid inputs and row caps')


if __name__=='__main__':
    window_test()
    with tempfile.TemporaryDirectory() as temp:
        d=Path(temp)
        rec=project/'private/ios27-24B119/build/full-128/dual-tempo/flow-driver.json'
        lib,_=load(json.loads(rec.read_bytes())['receipt'],Path('/tmp/ios27-24B119/graphics-k90'))
        native(d,lib.parent/'src')
        transport(d)
        packed(d,'tempo')
