"""Offline pulse regression. Compile the cache code from the actual build."""
from pathlib import Path
import hashlib
import json
import shutil
import struct
import subprocess
import tempfile

from pagani_driver_manifest import FILES,load
from pagani_gallery_test import check
from pagani_pulse import catalogs,configure,metal
from pagani_stride_report import events,launch_report,ROW,MODULES
from pagani_stride_test import project,readback,milestones,should_fail

HEADER=r'''
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <stdbool.h>
#include <stdlib.h>
#include <errno.h>
#include <pthread.h>
#include <assert.h>
#include "pagani_pulse.h"
#define CC_SHA256_DIGEST_LENGTH 32
#define RW_HARVEST_MAX_RECORDS 512
static unsigned char rw_harvest_keys[512][32];
static int rw_harvest_fd;
static unsigned rw_harvest_nkeys,opens,attempts,total;
static bool rw_harvest_ready,rw_harvest_off,fail;
static void rw_harvest_open(void){opens++;rw_harvest_nkeys=1;}
static uint32_t rw_harvest_fnv1a(const uint8_t *p,size_t n){assert(n==60);return p[8]+123;}
static ssize_t fake_write(int fd,uint8_t *p,size_t n){
    assert(fd==0 && p && n);
    if (!attempts++){errno=EINTR;return -1;}
    if (fail) return 0;
    unsigned step=n>7?7:n;total+=step;return step;
}
#define write fake_write
#define os_unfair_lock pthread_mutex_t
#define OS_UNFAIR_LOCK_INIT PTHREAD_MUTEX_INITIALIZER
#define os_unfair_lock_lock pthread_mutex_lock
#define os_unfair_lock_unlock pthread_mutex_unlock
#define BOOL bool
#define YES true
#define rw_print(...) ((void)0)
static unsigned rw_pipe_idle_max(void){return 16;}
struct rwa_render_info{unsigned value;};
struct rwa_render{unsigned id;};
struct rwa_device{unsigned id;};
static unsigned destroyed[1024];
static void destroy(struct rwa_render *p){assert(!destroyed[p->id]++);}
static struct {void (*render_destroy)(struct rwa_render *);} mesa={destroy};
'''

BODY=r'''
static struct rwa_render renders[1024];
static struct rwa_device dev[2];
static void *worker(void *arg){
    unsigned n=(uintptr_t)arg;
    struct rwa_render_info info={0};
    unsigned char key[32]={13};
    for (unsigned j=0;j<10000;j++){
        unsigned id=(j+n)%128;
        key[1]=id/2;
        struct rwa_render *p=rw_pipe_find(&dev[id%2],key,&info);
        assert(p==&renders[id] && info.value==id);
        rw_pipe_release(p);
        if (pkx_cache_reserve(1250000)) pkx_cache_return(NULL,1250000);
    }
    return NULL;
}
static void render_test(void){
    unsigned char key[32]={13};
    for (unsigned i=0;i<128;i++){
        key[1]=i/2;
        renders[i].id=i;
        struct rwa_render_info info={i};
        rw_pipe_keep(&dev[i%2],key,&renders[i],&info);
        assert(rw_pipe_present(&dev[i%2],key));
    }
    struct rwa_render_info info={0};
    renders[128].id=128;
    rw_pipe_keep(&dev[1],key,&renders[128],&info);
    rw_pipe_release(&renders[128]);
    assert(destroyed[128]==1);
    pthread_t t[8];
    for (uintptr_t k=0;k<8;k++) assert(!pthread_create(t+k,NULL,worker,(void *)k));
    for (int k=0;k<8;k++) assert(!pthread_join(t[k],NULL));
    assert(!pkx_cache_jobs && !pkx_cache_bytes && !rw_pipes_idle);
    for (unsigned i=0;i<127;i++) rw_pipe_release(&renders[i]);
    assert(rw_pipes_idle==16);
    for (unsigned i=0;i<127;i++) assert(destroyed[i]==(i<111));
    rw_pipe_forget(&dev[0]);
    assert(!rw_pipe_present(&dev[0],key));
    assert(rw_pipe_present(&dev[1],key));
    rw_pipe_forget(&dev[1]);
    assert(!destroyed[127] && !rw_pipes_idle);
    rw_pipe_release(&renders[127]);
    rw_pipe_forget(&dev[1]);
    assert(!rw_pipes && !rw_pipes_idle);
    for (unsigned i=0;i<129;i++) assert(destroyed[i]==1);
    for (unsigned i=0;i<256;i++) assert(!pkx_keys[i] && !pkx_handles[i]);
}
static void writer_test(void){
    assert(!pkx_cache_reserve(0) && !pkx_cache_reserve(PKX_CACHE_BYTES+1));
    assert(pkx_cache_reserve(PKX_CACHE_BYTES) && !pkx_cache_reserve(1));
    pkx_cache_return(NULL,PKX_CACHE_BYTES);
    for (unsigned i=0;i<96;i++) assert(pkx_cache_reserve(64));
    assert(!pkx_cache_reserve(1));
    for (unsigned i=0;i<96;i++) pkx_cache_return(NULL,64);
    uint8_t blob[64]={0};
    pkx_cache_write(blob,64);
    assert(!attempts && opens==1);
    blob[8]=1;
    pkx_cache_write(blob,64);
    uint32_t sum=0;
    memcpy(&sum,blob+60,4);
    assert(total==64 && sum==124 && attempts==11 && pkx_cache_known(blob+8));
    pkx_cache_write(blob,64);
    assert(opens==1 && total==64 && rw_harvest_nkeys==2);
    blob[8]=2;fail=true;
    pkx_cache_write(blob,64);
    assert(pkx_cache_failed && rw_harvest_nkeys==2 && pkx_cache_known(blob+8));
}
static void timing_test(void){
    assert(!pkx_pulse_active(0,0,0,0));
    assert(!pkx_pulse_active(1,2,3,4));
    assert(pkx_pulse_active(180000,1,0,0) && !pkx_pulse_active(180001,1,0,0));
    assert(pkx_pulse_active(130000,0,1,0) && !pkx_pulse_active(130001,0,1,0));
    assert(pkx_pulse_active(240000,0,0,1) && !pkx_pulse_active(240001,0,0,1));
    for (int slot=-2;slot<5;slot++) for (unsigned group=0;group<=20;group++)
    for (unsigned depth=0;depth<5;depth++) for (unsigned active=0;active<2;active++)
    for (unsigned a=0;a<4;a++) for (unsigned b=0;b<4;b++)
        assert(pkx_pulse_limit(group,depth,slot,a,b,active)==
               (group==12 && depth==2 && active && (slot==0 || slot==-1) && a && a==b));
    assert(pkx_pulse_newer(4,2,5,8,6,4,9));
    assert(!pkx_pulse_newer(4,2,5,8,4,4,9));
    assert(!pkx_pulse_newer(4,2,5,8,5,4,9));
    assert(!pkx_pulse_newer(4,2,5,8,6,4,8));
    assert(!pkx_pulse_newer(4,2,5,8,6,4,264));
    assert(!pkx_pulse_newer(4,2,5,8,6,0,9));
    assert(!pkx_pulse_newer(4,2,5,UINT32_MAX,6,4,1));
}
int main(void){timing_test();render_test();writer_test();}
'''

def presenter(tmp):
    # Compile the exact transform fragments with mock locks and fence states.
    kit=tmp/'iokit/Kernel'
    kit.mkdir(parents=True)
    edits={}
    configure(tmp,lambda path,old,new:edits.update({old:new}))
    gpu=edits['#include "pagani_signal_wait.h"']
    gpu=gpu[gpu.index('bool pkx_pulse_ready('):]
    swap=edits['if (step && repeat && spent>=checkAt) {'].split(' else if (step && repeat')[0]
    code=r'''
#include <cassert>
#include <cstring>
#include "pagani_pulse.h"
struct MiniIOSurface {uint32_t sid,drawn;};
struct pkx_client {uint32_t fence; const char *who; unsigned n; uint32_t writes[12];};
static pkx_client pkx_owners[256];
static bool busy,done,ready,gGPUReported,swapLocked,gpuLocked;
static int gGPULock=1,fSwapLock=2;
static bool IOLockTryLock(int k){
    assert(k==1 && swapLocked && !gpuLocked);
    return gpuLocked=!busy;
}
static void IOLockUnlock(int k){
    if (k==1){assert(gpuLocked);gpuLocked=false;}
    else {assert(swapLocked && !gpuLocked);swapLocked=false;}
}
static void IOLockLock(int k){assert(k==2 && !swapLocked);swapLocked=true;}
static bool annibale_gpu_ready(){return ready;}
static bool annibale_gpu_done(uint32_t f){assert(gpuLocked && f==11);return done;}
''' +gpu+r'''
#define SWAP_QUEUE 2
#define SWAP_LAYERS 4
#define SHOWN_SLOTS 2
#define SWAP_SURFACE(n) (0x54+4*(n))
#define SWAP_SOURCE(n) (0x64+16*(n))
#define SWAP_ENABLED(n) (0xa4+4*(n))
#define SWAP_DEST(n) (0xc4+16*(n))
static unsigned swapWord(const uint8_t *buf,unsigned off){return buf[off];}
static unsigned wakes,pkx_checked,pkx_superseded,fSwapFirst,fSwapsWaiting,fSwapFresh[2];
static uint8_t fSwap[2][0x46c];
static MiniIOSurface *fSwapSurfaces[2][4],fShown[2]={{1,7},{3,8}};
static void IOLockWakeup(int k,unsigned *p,bool one){
    assert(k==2 && swapLocked && *p==1 && one);wakes++;
}
static void show(MiniIOSurface *s,bool reconsider,unsigned spent){
    unsigned checkAt=8334,step=1,old=7,lastSid=2,lastFence=10;
    auto *swap=fSwap[fSwapFirst];
''' +swap+r'''
}
int main(){
    for (unsigned first=0;first<2;first++) for (unsigned test=0;test<18;test++){
        MiniIOSurface a{1,7},b{3,11};
        unsigned next=1-first;
        memset(fSwap,0,sizeof fSwap);
        memset(fSwapSurfaces,0,sizeof fSwapSurfaces);
        fSwapFirst=first;fSwapsWaiting=2;fSwapFresh[next]=1;
        fSwapSurfaces[next][0]=&b;
        fSwap[first][SWAP_ENABLED(0)]=fSwap[next][SWAP_ENABLED(0)]=1;
        fSwap[next][SWAP_SURFACE(0)]=3;
        auto &c=pkx_owners[11];c={11,"backboardd",1,{3}};
        pkx_superseded=wakes=0;busy=test==1;ready=test!=2;done=test!=3;gGPUReported=test==4;
        switch(test){
            case 5:c.who="Preferences";break;
            case 6:c.writes[0]=4;break;
            case 7:c.fence=267;break;
            case 8:fSwap[next][SWAP_SOURCE(0)+15]=1;break;
            case 9:fSwap[next][SWAP_DEST(0)]=1;break;
            case 10:fSwapSurfaces[next][2]=&b;break;
            case 11:fSwap[next][SWAP_ENABLED(0)]=0;break;
            case 12:fSwapFresh[next]=0;break;
            case 13:a.drawn=12;break;
            case 14:fSwapsWaiting=1;break;
            case 15:fSwapSurfaces[next][0]=nullptr;break;
        }
        unsigned before=fSwapsWaiting;
        show(&a,test!=16,test==17 ? 8333:8334);
        assert(!swapLocked && !gpuLocked && wakes==(test==0) && pkx_superseded==wakes);
        assert(fSwapFirst==(test==0?next:first) && fSwapsWaiting==before-wakes);
    }
}
'''
    exe=tmp/'show'
    subprocess.run(['clang++','-std=c++17','-Wall','-Wextra','-Werror','-O2',
                    '-fsanitize=address,undefined','-I',project/'tools','-x','c++','-','-o',exe],
                   input=code,text=True,check=True)
    subprocess.run([exe],timeout=5,check=True)
    print('PASS 36 presenter cases, both queue slots, owner, geometry, layers, lock and fence guards')


def host(src,tmp):
    c=(src/'annibalemetal_pipecache.inc').read_text()
    writer=(src/'pagani_pulse_cache.inc').read_text().split('static void pkx_cache_enqueue')[0]
    code=(HEADER+writer+c[c.index('struct rw_pipe_entry {'):c.index('static void\nrw_pipe_add_bytes')]
          +c[c.index('static struct rwa_render *\nrw_pipe_find'):c.index('/*\n * In-flight creation')]
          +c[c.index('static void\nrw_pipe_keep'):c.index('/*\n * Compute pipeline cache')]
          +c[c.index('static void\nrw_pipe_forget'):]+BODY)
    exe=tmp/'pulse'
    subprocess.run(['clang','-std=gnu11','-pthread','-Wall','-Wextra','-Werror','-O2',
                    '-fsanitize=address,undefined','-I',project/'tools','-x','c','-','-o',exe],
                   input=code,text=True,check=True)
    subprocess.run([exe],timeout=15,check=True)
    print('PASS pacing gates, stale/current/wrap, 80k concurrent lookups, eviction, duplicate, partial writes and limits')
    presenter(tmp)
    milestones(tmp)
    assert len(MODULES)==32
    site='PKX-GAL site 2 198 122498 1281 0 0'
    good=[site,'PKX-WALL used WeatherPoster v=1','PKX-WALL used AegirPoster v=1']
    bad=[site+' 1',site.replace('1281','33'),site.replace('1281','65537'),
         site.replace('1281','0'),site.replace(' 2 ',' 0 ')]
    raw=subprocess.check_output([tmp/'probe'],input=('\n'.join(good+bad)+'\n').encode())
    decoded=events(raw,pulse=True)
    assert [s for _,s in decoded]==good
    assert 'libsystem_kernel.dylib / libxpc.dylib' in next(launch_report(decoded))
    should_fail(events,raw)
    for x in (0,33,65537,0xffffffff):
        should_fail(lambda b:events(b,pulse=True),ROW.pack(18,1,201,30000,x,0,0,30070))
    print('PASS late UI module samples, extension IDs, legacy format and malformed inputs')


def poster_abi(poster):
    """Check exactly the class methods used by the 24B119 adapter."""
    from pagani_crash import base,header,images,read_cache,tables,pos,io,so,symbols
    va,=[k for k,path in images.items() if path.endswith('/PosterUIFoundation.framework/PosterUIFoundation')]
    first,n=tables[va]
    label=b'__OBJC_$_CLASS_METHODS_PUIImageOnDiskFormat\0'
    for i in range(first,first+n):
        k,_,_,_,address=struct.unpack_from('<IBBHQ',symbols,pos+io+i*16)
        if symbols[pos+so+k:pos+so+k+len(label)]==label:
            break
    else:
        raise AssertionError('missing snapshot class metadata')
    opts=base+struct.unpack_from('<Q',header,0x1d0)[0]
    names=base+struct.unpack('<Q',read_cache(opts+48,8))[0]
    entry,count=struct.unpack('<II',read_cache(address,8))
    assert entry==0xe000000f and count==5
    methods={}
    for i in range(count):
        name,typ,_=struct.unpack('<iii',read_cache(address+8+12*i,12))
        methods[read_cache(names+name,64).split(b'\0')[0]]=read_cache(names+typ,64).split(b'\0')[0]
    assert methods[b'png']==methods[b'defaultATX']==b'@16@0:8'
    selector=b'atxWithBlockSize:twiddling:'
    assert methods[selector]==b'@24@0:8I16B20'
    assert selector in poster and methods[selector] in poster
    print('PASS original D83 24B119 snapshot metadata and packed uint32/bool adapter')


def packed(tmp,profile='pulse'):
    assert profile in ('pulse','tempo','glide','dawn')
    stage=Path('/tmp/ios27-24B119/graphics-k90')
    folder=project/'private/ios27-24B119/build/full-128'/('dual-'+profile)
    record=json.loads((folder/'flow-driver.json').read_bytes())
    lib,files=load(record['receipt'],stage)
    old,prev=load(json.loads((folder.parent/'dual-signal/flow-driver.json').read_bytes())['receipt'],stage)
    assert files==record['files'] and files[FILES[-1]]!=prev[FILES[-1]]
    if profile=='glide':
        from pagani_flow import glide_driver
        previous=json.loads((folder.parent/'dual-tempo/flow-driver.json').read_bytes())
        glide_driver(lib,files,previous['files'])
    else:
        assert all(files[k]==prev[k] for k in FILES[:-1])
        if profile=='dawn':
            previous=json.loads((folder.parent/'dual-tempo/flow-driver.json').read_bytes())
            assert files==previous['files']
    src=tmp/'src'
    shutil.copytree(old.parent/'src',src)
    metal(src)
    if profile in ('tempo','glide','dawn'):
        from pagani_tempo import metal as tempo_metal
        tempo_metal(src)
        if profile=='glide':
            from pagani_glide import metal as glide_metal
            glide_metal(src)
    def manifest(d):
        return {p.name:hashlib.sha256(p.read_bytes()).digest() for p in d.iterdir() if p.is_file()}
    assert manifest(src)==manifest(lib.parent/'src')
    def compute(d):
        return (d/'annibalemetal_pipecache.inc').read_text().split(' * Compute pipeline cache.')[1].split('/* The device is closing')[0]
    assert compute(src)==compute(old.parent/'src')
    host(src,tmp)
    caps=(src/'annibalemetal_device_caps.inc').read_text()
    assert caps.count('dispatch_async(pkx_pipeline_queue,')==caps.count('pkx_pipeline_finished();')==3
    assert 'newComputePipelineStateWithFunction:input options:options' in caps
    assert 'handler(state,reflection,error)' in caps
    def read(path):
        return subprocess.check_output(['/tmp/ios27-24B119/bin/apfs-tool','cat',folder/'root-phone.apfs',path])
    for name,digest in files.items():
        assert hashlib.sha256(read('/lib/'+name)).hexdigest()==digest
    poster=read('/lib/libpagani-poster.dylib')
    poster_abi(poster)
    home=read('/lib/libpagani-home.dylib')
    rules=read('/etc/inject.conf').splitlines()
    rule,=[s for s in rules if s.startswith(b'/hakios/lib/libpagani-poster.dylib ')]
    for name in (b'AegirPoster',b'WeatherPoster'):
        assert name in rule.split() and name in poster
    for binary in (poster,home):
        assert b'PKX-GAL site ' in binary and b'libxpc.dylib' in binary
    assert b'annibale.metal.cache.writer' in read('/lib/'+FILES[-1])
    kernel=(folder.parents[1]/f'driver-check/gx-adaptive-{profile}/xnu-pagani-a830.kernel').read_bytes()
    assert b'PKX-PERF pulse paced=' in kernel and b'GAL site ' in kernel
    if profile in ('tempo','glide','dawn'):
        for marker in (b'MTL span ',b'MTL work ',b'MTL pool ',b'MTL build '):
            assert marker in kernel
        plugin=read('/lib/'+FILES[-1])
        for marker in (b'pkxTakeUpload:',b'pkxReturnUploads:',b'PKX-MTL %s ',
                       b'pkxExplicitBindings',b'PKX110 stitched compute v1'):
            assert marker in plugin
        assert b'PosterBoardUIServices' in poster and b'PosterBoardUIServices' in home
        assert b'pkx-pulse-' not in home
        if profile in ('glide','dawn'):
            assert b'pkx-tempo' not in home
        if profile=='dawn':
            assert b'pkx-glide' not in home
            for suffix in ('-v1.csv','io-v1.bin','events-v1.bin','-motion-v1.bin'):
                assert ('pkx-dawn'+suffix).encode() in home
            for key in (b'pkx_stride_info',b'pkx_stride_events',b'pkx_frame_times'):
                assert key in kernel and b'kern.'+key in home
            assert b'PKX stop time=' in (folder/'loader.efi').read_bytes()
    from pagani_early import resources
    from pagani_prefetch import plan
    tree=Path('/tmp/ios27-24B119/pagani-full-i8ywg2g3/tree')
    rows=[(p,o,min(n,65536),k) for p,o,n,k in plan(tree) if k==1]
    rows.sort(key=lambda r:r[0].endswith('.png'))
    ranges=catalogs(tree,resources(tree,rows))
    assert len(ranges)==75 and len(set(ranges))==75
    assert all(p.encode() in home for p,_,_,_ in ranges)
    assert sum(p.endswith('.loctable') for p,_,_,_ in ranges)==21
    assert sum('/PreferenceBundles/' in p for p,_,_,_ in ranges)==21
    assert max(i for i,r in enumerate(ranges) if r[0].endswith(('.png','.loctable'))) < min(
        i for i,r in enumerate(ranges) if r[0].endswith('.car') and r[2]>131072)
    args=readback(profile)
    assert args==readback('signal')
    assert {'cpus=4','thermal=1','adreno8_inflight=2','loader_return_after=300'}<=set(args)
    check(profile)
    print('PASS driver source replay and packed files, 75 icon ranges, 4 CPUs, thermal control, 300 s return')

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        packed(Path(tmp))
