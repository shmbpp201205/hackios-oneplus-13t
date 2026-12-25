"""Build the optional pageout change only in the disposable graphics kernel."""
import hashlib
import shutil
import subprocess


def configure(root,base,tree,out,edit,observe):
    test=out/"reclaim-test"
    subprocess.run(["cc","-std=c11","-Wall","-Wextra","-Werror","-O2",
                    root/"tools/pagani_reclaim_test.c","-o",test],check=True)
    subprocess.run([test],check=True)
    original=base/"xnu/osfmk/vm/vm_pageout.c"
    if hashlib.sha256(original.read_bytes()).hexdigest()!="564fe3557bd381ef98a9786c2aecbb3ba36535a5ea0073fb5f74e7452290d9a2":
        raise ValueError("Unreviewed pageout source")
    target=tree/"vm_pageout.c"
    shutil.copyfile(original,target)
    shutil.copyfile(root/"tools/pagani_reclaim.h",tree/"pagani_reclaim.h")
    a="void\nvm_page_free_reserve("
    edit(target,a,'#include "pagani_reclaim.h"\n\n'+a)
    a="\tvm_page_throttle_limit = vm_page_free_target - (vm_page_free_target / 2);"
    edit(target,a,a+'''
	/* Keep the stock throttle above. Only request the existing background
	 * scanner earlier to smooth bursts of transient GPU allocations. */
	struct pkx_watermarks wm=pkx_reclaim_targets(PAGE_SIZE,
	    vm_pageout_state.vm_page_free_count_init,vm_page_free_min,vm_page_free_target);
	vm_page_free_min=wm.low;
	vm_page_free_target=wm.goal;''')
    if not observe:
        return
    path=tree/"loader_return.c"
    a='    if (!__builtin_strncmp(line,"PKX-FX cc ",10) ||'
    edit(path,a,'''    if (!__builtin_strncmp(line,"PKX-FX warning ",15) ||
        !__builtin_strncmp(line,"PKX-FX source ",14) ||
        (!__builtin_strncmp(line,"PKX-FX work ",12) &&
         __builtin_strncmp(line,"PKX-FX work vm ",15))) return false;
'''+a)
    a="        unsigned avail=vm_page_free_count, wired=vm_page_wire_count;"
    edit(tree/"thermal.c",a,a+r'''
        extern unsigned int vm_page_free_min,vm_page_free_target;
        static unsigned pkx_low[3]={~0u,~0u,~0u};
        unsigned window=looks<100?0:looks<215?1:2;
        if (avail<pkx_low[window]) pkx_low[window]=avail;
        if (looks==275)
            say("PKX-FX work vm %u,%u,%u,%u,%u\n",vm_page_free_min,vm_page_free_target,
                pkx_low[0],pkx_low[1],pkx_low[2]);''')


def measure(tree,edit,detail=False,lab=False):
    """Measure graphics memory at wire peaks. Never count imported surfaces twice."""
    gpu=tree/"iokit/Kernel/AnnibaleGPU.cpp"
    mem=gpu.with_name("AnnibaleGPUMemory.inc")
    a="\tuint64_t                fBufferBytes;"
    edit(gpu,a,a+"\n\tuint64_t                fPKXImported;")
    a="\t\tb->surface = s;"
    edit(mem,a,a+"\n\t\tfPKXImported += b->size;")
    a="\tb->surface = NULL;\n\tb->pooled = false;\n\t__atomic_store_n(&b->memory, NULL, __ATOMIC_RELEASE);"
    edit(mem,a,"\tif (b->surface != NULL) fPKXImported -= b->size;\n"+a)
    a="\tuint64_t                fPKXImported;"
    edit(gpu,a,a+r'''
public:
    static bool pkxUsage(unsigned *p);
private:''')
    a='#include "AnnibaleGPUMemory.inc"'
    edit(gpu,a,a+r'''
// Non-surface handles can alias one another. These are mapped bytes,
// not a claim that every page they refer to is physically distinct.
bool AnnibaleGPUUserClient::pkxUsage(unsigned *p)
{
    if (!gGPULock || !IOLockTryLock(gGPULock)) return false;
    uint64_t mapped=0,kept=0,left=0,largest=0;
    unsigned n=0;
    for (unsigned i=0;i<GPU_CLIENTS;i++) {
        const AnnibaleGPUUserClient *c=gGPUClients[i];
        if (!c) continue;
        ++n;
        const uint64_t bytes=c->fBufferBytes>=c->fPKXImported ?
            c->fBufferBytes-c->fPKXImported : 0;
        mapped+=bytes;
        if (bytes>largest) largest=bytes;
        kept+=c->fKeptBytes;
        for (unsigned j=0;j<c->fLeftCount;j++)
            if (!c->fLeft[j].surface) left+=c->fLeft[j].size;
    }
    IOLockUnlock(gGPULock);
    p[0]=n; p[1]=mapped>>20; p[2]=kept>>20; p[3]=left>>20; p[4]=largest>>20;
    return true;
}
extern "C" bool pkxGPUUsage(unsigned *p) { return AnnibaleGPUUserClient::pkxUsage(p); }
''')
    a='    pkx_trace_request(line);'
    edit(tree/"loader_return.c",a,'''    if (!__builtin_strncmp(line,"PKX-FX warning ",15) ||
        !__builtin_strncmp(line,"PKX-FX source ",14) ||
        (!__builtin_strncmp(line,"PKX-FX work ",12) &&
         __builtin_strncmp(line,"PKX-FX work ram ",16))) return false;
'''+a)
    a="        unsigned avail=vm_page_free_count, wired=vm_page_wire_count;"
    edit(tree/"thermal.c",a,a+r'''
        extern bool pkxGPUUsage(unsigned *);
        extern void MiniIOSurfaceUsage(uint32_t *,uint64_t *);
        extern unsigned int vm_page_inactive_count,vm_page_speculative_count;
        static unsigned peak,at,freeAt,paging,count,surface,usage[5];
        if (wired>peak && pkxGPUUsage(usage)) {
            uint64_t bytes=0;
            MiniIOSurfaceUsage(&count,&bytes);
            surface=bytes>>20;
            peak=wired; at=looks; freeAt=avail;
            paging=vm_page_active_count+vm_page_inactive_count+vm_page_speculative_count;
        }
        if (looks==90 || looks==120 || looks==150 || looks==180 || looks==225 || looks==275) {
            if (peak) say("PKX-FX work ram %u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u\n",
                at,freeAt>>6,peak>>6,paging>>6,count,surface,usage[0],usage[1],usage[2],usage[3],usage[4]);
            peak=0;
        }''')
    if detail:
        edit(gpu,"unsigned n=0;\n    for (unsigned i=0;i<GPU_CLIENTS;i++) {",
             "unsigned n=0,pid=0,buffers=0;\n    for (unsigned i=0;i<GPU_CLIENTS;i++) {")
        edit(gpu,"if (bytes>largest) largest=bytes;",
             "if (bytes>largest) { largest=bytes; pid=c->fPid; buffers=c->fBufferCount; }")
        edit(gpu,"p[4]=largest>>20;","p[4]=largest>>20; p[5]=pid; p[6]=buffers;")
        thermal=tree/"thermal.c"
        edit(thermal,"count,surface,usage[5];","count,surface,usage[7];")
        edit(thermal,"looks==90 || looks==120 || looks==150 || looks==180 || looks==225 || looks==275",
             "looks==75 || looks==115 || looks==160 || looks==215 || looks==270")
        edit(thermal,'ram %u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u\\n',
             'ram %u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u\\n')
        edit(thermal,"usage[2],usage[3],usage[4]);","usage[2],usage[3],usage[4],usage[5],usage[6]);")
    if lab:
        # The lab uses group 24 for VM watermarks. Fit the four peak records
        # into the bounded artwork group without suppressing exit messages.
        edit(tree/"loader_return.c",'__builtin_strncmp(line,"PKX-FX work ram ",16))) return false;',
             '__builtin_strncmp(line,"PKX-FX work vm ",15))) return false;')
        edit(thermal,"looks==75 || looks==115 || looks==160 || looks==215 || looks==270",
             "looks==85 || looks==170 || looks==216 || looks==275")
        edit(thermal,'''if (peak) say("PKX-FX work ram %u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u,%u\\n",
                at,freeAt>>6,peak>>6,paging>>6,count,surface,usage[0],usage[1],usage[2],usage[3],usage[4],usage[5],usage[6]);''',
             '''if (peak) say("PKX-ART ram %u,%u,%u,%u,%u,%u,%u,%u\\n",
                at,freeAt>>6,peak>>6,surface,usage[1],usage[4],usage[5],usage[6]);
            (void)paging;''')
