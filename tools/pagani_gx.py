"""PKX110 Adreno 830 trials after the initial HFI handshake."""
from pathlib import Path
import hashlib
import re
import shutil

from pagani_result import summary


HFI_LOG = "cc429f129bb3865c4d2b1c4048c83bb4635d2f139d9a1d9b15751e46e037615a"
ROUTE_LOG = "8f748533587c2c667bbc94e4416d0f375a0626a53d16241665b5fe8a6237c38c"
MAP_LOG = "ca2f78860056128a911e904246031cc32220e6f6776868d94af382f2aba66854"
POWER_LOG = "bff32f60abdc21bb8817ce2f76447e06ee3a30f859d8b9b3583675fd11297e6d"
CP_LOG = "b0f30c9f4f5c7fae42649285f0e0f3f82a0148eefae784a4245a1e842da390b0"
SUBMIT_LOG = "a38ae2b4fd76c6b798be961cfaf3903d05ef892d0553093857672c673b8813f1"
SERVICE_LOG = "a4b5c90dc07760caca355d98eadd2e682f77f5adab71a1bc8cd5e53c831703fe"
DRAW_LOG = "18d07a37a1a683c2245aa39b7eb7b3fd1e636f59c802d0a6211f1c037aea57c3"
GRAPHICS = {
    "draw": ("34ec2860a3ed9a3313690725747384b2b89f5751fce10c5a51bfe070ac8cd4e9",
             "6061fb1e3b729fa54613a19f08bc2c29b8bfc99d1d40840cd3ef3b04a629354f"),
    "metal": ("6970f6f9c06c987d7f01447d5199e3e0bef88883abcb4108ff4327d0ba222cca",
              "00418b4b4e69ccb32e41a45ee4a360b81398a07e6ff5f13d70fd526dcf23fb6c"),
    "mps": ("a964fb6c17d81665d56e6f98f80a115d292049c5638985b4c22e554f916df34b",
            "7afc2a15c49f16712f9160614854a3a4c4d9928103d4754b90f30b058d86d218"),
    "surface": ("6931ab4f1bb0bb6ce1cd416c1ef059ddee5c9e22cd2a1422f97ffab662bb9dbe",
                "8b5234e7665631c9a6fdba7c4b8fb1890e76ea0d994feb18478ebf05fadf1f05"),
    "render": ("40a7ecd54a29d323971b609bb17bce89d6d1a43163fc0a8f1fa3840c846ea6c2",
               "e243a8223fb0b5cc696fa256add4cbdd180d698f6a4db4818f5b04e69e46fec8"),
    "home": ("37e054e97b0a0131db4cb505d313b3a86dad5e53f08d4842d8787d5e900379d6",
             "9c756a47e9ae2cb249f239e49234d0ac1686b3cee84ca34064bd4f64dda17814"),
    "fresh": ("72ec2a873d7ee4351363c055ad54784a2db06c999bef7016aa1d17c863ea0ff5",
              "3868afcdf1a009cf5ef9c744787a1a43a5c7e702ac609da47fa16628a1908c1c"),
    "desktop": ("6c5b924807fbf329a18c18e3b81c6f1de5c29352e73b4b1ff7d69eb75b0ad610",
                "5cec5f35f8c1062e07c385ad54e8de30236b2015af7e05e9ade18c2acc265585"),
    "offline": ("38e0cfc5b1b86b598d301ac5d4fd96bd6fffea51b8f71e791427e73d429ca933",
                "70b150188ff3d41f17d09a4ddb12276f67279a4c03ffd30c3fdbde395ab89be8"),
    "pace": ("00de4a23e65f9d65310ba300bf762a329bd24dd71d8e4d4a9c92a22ffd4dcb5c",
             "beb678832efd65afddfee7a65ab8c1c9f6335a87baa65c876c319ffb6068bb91"),
}
GRAPHICS["trace"]=GRAPHICS["metal"]
GRAPHICS["journal"]=GRAPHICS["surface"]
GRAPHICS["native"]=GRAPHICS["render"]
# CPU count excludes the processor handling the read-only storage service.
# GPU indices refer exclusively to the matching PKX110 DT, speed bin 232.
PERF = {"pace":(2,1,1), "glide":(4,6,2), "async":(4,6,2), "blur":(4,6,2)}
GRAPHICS["glide"]=GRAPHICS["pace"]
GRAPHICS["async"]=GRAPHICS["glide"]
BLUR={"blur"}
GRAPHICS["blur"]=("041a3d14915c82b44e374acc15c37811ecd772be82ffe84cd119d4b40d6be816",
                  "a72957e1f3ef343e01ac2bc31123770569f75be10868a2394bf8d448851e2b99")


def compositor_args(name):
    # Restore the system default on Metal and change only this setting
    # between glide and async. Earlier software profiles still need it.
    if name=="async": return []
    return ["caenv=CA_DISABLE_ASYNCHRONOUS=1"]


OFFLINE = {"offline"} | set(PERF)
TEXTURE = {"desktop"} | OFFLINE
HOME = {"home","fresh"} | TEXTURE
NATIVE = {"native"} | HOME
RENDER = {"render"} | NATIVE
JOURNAL = {"journal"} | RENDER
SURFACE = {"surface"} | JOURNAL
SHADERS = {"mps"} | SURFACE
SYSTEM_METAL = {"metal","trace"} | SHADERS
PROFILES = {
    # name: (last step, secure memory mode, GMU clock source, duration)
    "route": (14, 1, 0, 30),
    "contextmap": (14, 3, 0, 30),
    "power": (16, 4, 0, 30),
    "cp": (17, 4, 0, 30),
    "submit": (22, 4, 0, 30),
    "submit32": (22, 4, 0, 30),
    "service": (23, 4, 0, 30),
    "draw": (23, 4, 0, 300),
    "metal": (23, 4, 0, 300),
    "trace": (23, 4, 0, 95),
    "mps": (23, 4, 0, 95),
    "surface": (23, 4, 0, 300),
    "journal": (23, 4, 0, 95),
    "render": (23, 4, 0, 300),
    "native": (23, 4, 0, 300),
    "home": (23, 4, 0, 300),
    "fresh": (23, 4, 0, 300),
    "desktop": (23, 4, 0, 300),
    "offline": (23, 4, 0, 300),
    **{profile:(23,4,0,300) for profile in PERF},
}


def validate_run(run, digest, required):
    evidence = summary(run)
    text = (run / "verified.txt").read_text(errors="replace")
    klog = text.split("== PAGANI XNU LOG ==", 1)[1].split("== END PAGANI XNU LOG ==", 1)[0]
    if (evidence["log_sha256"] != digest or not evidence["log_end_seen"] or
            "panic(cpu " in text or "panic:" in text or
            "OpenDuet: reset asked" not in text or evidence["omission_before_reset"] or
            evidence["dsu"]["errors"] or evidence["dsu"]["writes"] or
            not all("pagani: A830 " + s in klog for s in
                    ["CM3 stopped reset=0x1", "GMU translation off=1", *required])):
        raise ValueError("Incomplete GPU baseline " + str(run))


def validate_route(build):
    validate_run(build/"dsu-gx-route/20261215-164529", ROUTE_LOG, [
        "CB3 preflight passed", "SQE AQE prepared", "CB0 SID0+1 verified",
        "MEM_ALLOC kind 5 handle 0x5 flags 0x1007 size 0x138000 align 0\n",
        "kind5 preflight passed size=1277952 align=4096 no handover",
        "HWSCHED acknowledged=0 state=0 lost=0", "completed=13 requested=14 reset_only=1",
        "reset retained=1 cb0=1 cb3=0 xfer=0 lost=0"])


def validate_mapping(build):
    validate_run(build/"dsu-gx-contextmap/20261215-165504", MAP_LOG, [
        "translation walk verified 1277952 bytes (312 leaves) from IOVA 0xf0000000",
        "MP_ASSIGN batch 0 table returned 0, answer 0",
        "MP_ASSIGN batch 1 data returned 0, answer 0",
        "secure handover complete: 78 pages owned by CP_PIXEL",
        "14: secure translation 3a ready: context 3 enabled, stream 2 still faulted",
        "HWSCHED acknowledged=0 state=2 lost=0", "completed=13 requested=14 reset_only=1",
        "reset retained=1 cb0=1 cb3=1 xfer=2 lost=0"])


def validate_power(build):
    validate_run(build/"dsu-gx-power/20261215-165934", POWER_LOG, [
        "secure translation 3b ready: stream 2 match 2 context 3 route 0x303",
        "HWSCHED acknowledged=1 state=4 lost=0",
        "15: DCVS acknowledged speed=160MHz ddr=2",
        "status step=16 sid5_cb2=1 gfsr=0 fw=0x100",
        "completed=16 requested=16 reset_only=1",
        "reset retained=1 cb0=1 cb3=1 xfer=4 lost=0"])


def validate_cp(build, dt):
    validate_run(build/"dsu-gx-cp/20261215-170514", CP_LOG, [
        "OOB ack=1 GX status=0\n",
        "GPU RAW CP initialization: queue 10 PM4 dwords through HFI 131",
        "GPU CP initialization acknowledged and idle",
        "status step=17 sid5_cb2=1 gfsr=0 fw=0x100",
        "completed=17 requested=17 reset_only=1",
        "reset retained=1 cb0=1 cb3=1 xfer=4 lost=0"])
    region = dt.split("gpu_microcode_region@9b09a000 {",1)[1].split("};",1)[0]
    gpu = dt.split("qcom,kgsl-3d0@3d00000 {",1)[1].split("\n\t\t};",1)[0]
    zap = gpu.split("zap-shader {",1)[1].split("};",1)[0]
    if ("memory-region = <0x374>;" not in zap or "no-map;" not in region or
            "reg = <0x00 0x9b09a000 0x00 0x2000>;" not in region or "phandle = <0x374>;" not in region):
        raise ValueError("Unknown PKX110 GPU firmware reservation")
    fw = build/"driver-check/firmware/gen80000_zap.mbn"
    if hashlib.sha256(fw.read_bytes()).hexdigest() != "5dcb4ca294bf798a3625316d180ad54a09684fe6fbc2c64f0bd10e2a22950a71":
        raise ValueError("Unknown PKX110 GPU firmware")


def validate_hfi(build):
    run = build / "dsu-hfi/20261215-160004"
    evidence = summary(run)
    text = (run / "verified.txt").read_text(errors="replace")
    required = ["HFI version=0x20070001", "HFI acknowledged gpu=15 ddr=12",
                "CM3 stopped reset=0x1", "GMU translation off=1",
                "clock release ok=1 pending=0", "CX restored=0x222f801 expected=0x222f801"]
    if (evidence["log_sha256"] != HFI_LOG or not evidence["base_checks"] or
            not evidence["return_timer_seen"] or evidence["omission_before_reset"] or
            evidence["dsu"]["errors"] or evidence["dsu"]["writes"] or
            not all("pagani: A830 " + s in text for s in required) or
            re.findall(r"pagani: A830 step=(\d+) passed", text) != list(map(str, range(3, 14)))):
        raise ValueError("Incomplete PKX110 HFI baseline")


def validate_submit(build):
    run = build/"dsu-gx-submit32/20261215-171505"
    validate_run(run, SUBMIT_LOG, [
        "zap: PAS 13 authentication succeeded", "GPU CP wrote 0x600dc0de to scratch",
        "queue status ao=0 fence=0 power=0",
        "context 1 pass 1: SOP/EOP 1 result 0x22c00001",
        "context 1 pass 2: SOP/EOP 2 result 0x22c00002",
        "completed=22 requested=22 reset_only=1",
        "reset retained=1 cb0=1 cb3=1 xfer=4 lost=0"])
    info = summary(run)["gpu_evidence"]
    if not info["standard_submission"] or info["passed"] != list(range(3,23)):
        raise ValueError("Invalid PKX110 HWSCHED execution")


def validate_service(build):
    validate_run(build/"dsu-gx-service/20261215-172027", SERVICE_LOG, [
        "waits for the GPU sleep until the GMU's message interrupt 336",
        "AnnibaleGPU registered with A830 BOs and standard HWSCHED submission",
        "status step=23 sid5_cb2=1 gfsr=0 fw=0x100",
        "completed=23 requested=23 reset_only=1",
        "reset retained=1 cb0=1 cb3=1 xfer=4 lost=0"])


def validate_draw(build):
    validate_run(build/"dsu-gx-draw/20261215-174947", DRAW_LOG, [
        "draw pid=165 start path=plugin",
        "Metal pkx_draw client=1 backend=Adreno (TM) 830 ready=1",
        "draw pid=165 loaded clearVertex clearFragment20",
        "done client=pkx_draw pid=165 fence=4 irq=4",
        "draw pid=165 pass=1 pixels=512 covered=512 wrong=0 sample=0x928b847d edge=0x928b847d expected=0x928b847d",
        "done client=pkx_draw pid=165 fence=6 irq=6",
        "draw pid=165 pass=2 pixels=512 covered=152 wrong=0 sample=0xb1aaa39c edge=0 expected=0xb1aaa39c",
        "draw pid=165 exit=0", "final HFI interrupts=6",
        "reset retained=1 cb0=1 cb3=1 xfer=4 lost=0"])


def client_logging(tree,edit):
    kit=tree/"iokit/Kernel"
    edit(kit/"AnnibaleGPU.cpp", "bool annibale_platform_is_annibale(void);",
         "bool annibale_platform_is_annibale(void);\nint adreno8_say(const char *, ...);")
    edit(kit/"AnnibaleGPUSubmit.inc", "seg_sub = mach_absolute_time();", r'''seg_sub = mach_absolute_time();
    if (request->fence && (fSubmits<4 || !(fSubmits & 255))) {
        char who[32]={0};
        proc_selfname(who,sizeof(who));
        uint32_t surfaces=0;
        for (uint32_t i=0; i<request->nr_bos; ++i) {
            struct gpu_buffer *b=buffer(bos[i].handle);
            surfaces+=(b && b->surface);
        }
        adreno8_say("pagani: A830 submit client=%s pid=%d fence=%u seq=%u ib=%u surface=%u\n",
                    who,(int)fPid,request->fence,fSubmits+1,count,surfaces);
    }''')
    edit(kit/"AnnibaleGPUWait.inc", "if (!gGPUReported && annibale_gpu_ready() && annibale_gpu_done(fence)) {",
         r'''if (!gGPUReported && annibale_gpu_ready() && annibale_gpu_done(fence)) {
            static uint32_t logged;
            if (fence && logged!=fence && (fence<20 || !(fence&255))) {
                char who[32]={0};
                proc_selfname(who,sizeof(who));
                adreno8_say("pagani: A830 done client=%s pid=%d fence=%u irq=%u\n",
                            who,(int)proc_selfpid(),fence,annibale_gpu_irqs());
                logged=fence;
            }''')
    edit(kit/"AnnibaleGPUSubmit.inc", 'IOLog("AnnibaleGPU: %u submissions in %llu ms:',
         'adreno8_say("pagani: A830 %u submissions in %llu ms:')
    edit(kit/"AnnibaleGPUSubmit.inc", 'IOLog("AnnibaleGPU: %u waits of %llu us,',
         'adreno8_say("pagani: A830 %u waits of %llu us,')


def journal_logging(tree,edit):
    """Use XNU's existing 96 KiB kept-line buffer once, in chronological order."""
    src=tree/"loader_return.c"
    original=src.read_text()
    start=original.index("static bool\nloader_keep_wanted(")
    end=original.index("/* (under the log's lock)",start)
    edit(src,original[start:end],r'''static bool pkx_journal_full;
static bool
loader_keep_wanted(const char *line)
{
    static const char *const prefixes[]={
        "pagani: A830 ", "pagani: S3910 ", "pagani: gauge ", "pagani: TSENS ",
        "PAGANI-APP ", "PAGANI-UI ", "PAGANI-HID ", "PAGANI-MTL ", "stage0dsu:",
        "=== stage0dsu:", "=== 35 checks,", "hakios: caenv:", "hakios: crash ",
        "panic(cpu", "panic:", "SpringBoard: uncaught", "backboardd: uncaught",
        "exec: abort by SpringBoard[", "exec: abort by backboardd[",
        "exec: abort by pkx_draw[", "exec: pkx_draw[", "exec: SpringBoard[",
        "exec: backboardd[", "exec: Setup[", "--- loader_return_after expired"
    };
    static bool keep_trace;
    if (!__builtin_strncmp(line,"hakios: crash ",14)) {
        const char *app=line+14;
        keep_trace=!__builtin_strncmp(app,"SpringBoard[",12) ||
                   !__builtin_strncmp(app,"backboardd[",11) ||
                   !__builtin_strncmp(app,"Setup[",6) ||
                   !__builtin_strncmp(app,"pkx_draw[",9);
    }
    if (keep_trace && !__builtin_strncmp(line,"hakios:   frame ",16)) return true;
    for (unsigned i=0; i<sizeof(prefixes)/sizeof(prefixes[0]); ++i) {
        const char *p=prefixes[i], *l=line;
        while (*p && *l==*p) { p++; l++; }
        if (!*p) return true;
    }
    return false;
}

''')
    edit(src,"if (loader_keep_wanted(loader_keep_line) && loader_keep_len + loader_keep_line_len + 1 < LOADER_KEEP_SIZE) {",
         """if (loader_keep_wanted(loader_keep_line)) {
        if (loader_keep_len + loader_keep_line_len + 1 >= LOADER_KEEP_SIZE) {
            pkx_journal_full=true;
            loader_keep_line_len=0;
            return;
        }""")
    edit(src,r'loader_log_puts("\n--- kept lines (dtouch, hakios26, exec) ---\n");',
         r'loader_log_puts(pkx_journal_full ? "\nPKX JOURNAL FULL\n" : "\nPKX JOURNAL BEGIN\n");')
    edit(src,"loader_log_putc(loader_keep[i]);\n\t\t}",r'''loader_log_putc(loader_keep[i]);
        }
        loader_log_puts("\nPKX JOURNAL END\n");''')


def surface_logging(tree,edit):
    """Identify submitted write targets by SID as well as the device fence.

    MSM_SUBMIT_BO_WRITE is bit 1 in the matching Mesa drm-uapi/msm_drm.h.
    Freedreno sets read and write by default. A marked SID is only writable.
    Require independent pixel readback or an explicit Metal color attachment.
    """
    kit=tree/"iokit/Kernel"
    submit=kit/"AnnibaleGPUSubmit.inc"
    gpu=kit/"AnnibaleGPU.cpp"
    fb=kit/"MiniIOMobileFramebuffer.cpp"
    edit(submit,"if (request->fence && (fSubmits<4 || !(fSubmits & 255))) {",
         "if (request->fence && (fSubmits<12 || !(fSubmits & 255))) {")
    edit(submit,"        uint32_t surfaces=0;",r'''        if (fSubmits<4 || !(fSubmits & 255) || !strcmp(who,"pkx_draw")) {
        uint32_t surfaces=0, sid=0;''')
    edit(submit,"            surfaces+=(b && b->surface);",r'''            surfaces+=(b && b->surface);
            if (b && b->surface && (bos[i].flags & 2u)) sid=b->surface->sid;''')
    edit(submit,r'''        adreno8_say("pagani: A830 submit client=%s pid=%d fence=%u seq=%u ib=%u surface=%u\n",
                    who,(int)fPid,request->fence,fSubmits+1,count,surfaces);''',
         r'''        if (sid && !strcmp(who,"pkx_draw"))
            adreno8_say("pagani: A830 write client=pkx_draw pid=%d fence=%u sid=%u\n",
                        (int)fPid,request->fence,sid);
        adreno8_say("pagani: A830 submit client=%s pid=%d fence=%u seq=%u ib=%u surface=%u\n",
                    who,(int)fPid,request->fence,fSubmits+1,count,surfaces);
        }''')
    wait=kit/"AnnibaleGPUWait.inc"
    edit(wait,"if (fence && logged!=fence && (fence<20 || !(fence&255))) {",
         "if (fence && logged!=fence) {")
    edit(wait,'                adreno8_say("pagani: A830 done client=',
         '                if (fence<20 || !(fence&255) || !strcmp(who,"pkx_draw"))\n'
         '                    adreno8_say("pagani: A830 done client=')
    # Multiple IOSurfaces may occur in a submission. Never transfer the write
    # attribution of a sampled texture to a different layer of the same frame.
    for path in (gpu,fb):
        edit(path,"struct pkx_client { uint32_t fence; int pid; char who[24]; };",
             "struct pkx_client { uint32_t fence; int pid; char who[24]; uint32_t n, writes[12]; };")
    edit(submit,"                    proc_selfname(owner.who,sizeof(owner.who));\n                }",
         """                    proc_selfname(owner.who,sizeof(owner.who));
                    owner.n=0;
                }
                if ((bos[i].flags & 2u) && owner.n < 12) owner.writes[owner.n++]=b->surface->sid;""")
    edit(fb,"        if (pkx_presented<=12 || !(pkx_presented&127))",
         """        bool writable=false;
        for (unsigned j=0; j<client.n && j<12; ++j)
            writable |= client.writes[j]==surfaces[layer]->sid;
        if (pkx_presented<=5 || !(pkx_presented&511))""")
    edit(fb,r"sample=%u client=%s pid=%d\n",r"sample=%u client=%s pid=%d write=%u\n")
    edit(fb,"                   client.who,client.pid);","                   client.who,client.pid,(unsigned)writable);")


def display_logging(tree,edit):
    fb=tree/"iokit/Kernel/MiniIOMobileFramebuffer.cpp"
    # The loader's PKX110 framebuffer never flips. Only accept layer 0 from
    # the ordinary BGRA path after drawLayer, copyBackBuffer and record().
    edit(fb,"        const pkx_client &client=pkx_waited[layer];",
         """        if (layer!=0 || !recorded || recorded!=surfaces[layer] || scanned!=nullptr ||
            recorded->sid!=swapWord(swap,SWAP_SURFACE(layer))) continue;
        const pkx_client &client=pkx_waited[layer];""")
    edit(fb,r"pid=%d write=%u\n",r"pid=%d write=%u size=%ux%u us=%llu\n")
    edit(fb,"client.who,client.pid,(unsigned)writable);",
         """client.who,client.pid,(unsigned)writable,
                   (unsigned)recorded->info.width,(unsigned)recorded->info.height,
                   (unsigned long long)micros(drawn));""")


def native_output(root,tree,edit):
    fb=tree/"iokit/Kernel/MiniIOMobileFramebuffer.cpp"
    shutil.copyfile(root/"tools/pagani_native.h",fb.parent/"pagani_native.h")
    edit(fb,'#include "MiniIOSurface.h"','#include "MiniIOSurface.h"\n#include "pagani_native.h"')
    edit(fb,'\tfOver = false;\n\t/* flipping: the frame',r'''	bool pkx_native=false;
	fOver = false;
	/* flipping: the frame''')
    edit(fb,'\t\t\tdrawLayer(s, src, dst);',r'''            bool native=layer==0 && !fOver && fBackBuffer && fThreads==1 &&
                !fScanTarget && !fDiff && !fFlipCount && !hakios_backlight_soft() &&
                pkx_waited[layer].fence && pkx_waited[layer].fence==s->drawn &&
                pkx_native_layout(fWidth,fHeight,fPanelWidth,fPanelHeight,fRowBytes,
                    s->info.width,s->info.height,s->info.bytesPerRow,s->info.bytesPerElement,
                    s->info.planeCount,s->info.pixelFormat,s->info.offset,s->info.allocSize,src,dst);
            for (unsigned j=1;native && j<SWAP_LAYERS;++j)
                if (surfaces[j] || swapWord(swap,SWAP_SURFACE(j))) native=false;
            if (native && s->kpixels && s->holds(0,(uint64_t)fRowBytes*fPanelHeight) &&
                !((uintptr_t)s->pixels()&63u) && hakios_backlight_dim()>=256) {
                /* Matched BGRA geometry. CPU transfers already rendered pixels
                 * once. No per-pixel work, resampling, panel remap or page flip. */
                toPanel(fBase,s->pixels(),(size_t)fRowBytes*fPanelHeight);
                pkx_native=true;
            } else {
                drawLayer(s,src,dst);
            }''')
    edit(fb,"\tif (scanned == NULL) {\n\t\tcopyBackBuffer();",
         "\tif (scanned == NULL && !pkx_native) {\n\t\tcopyBackBuffer();")
    edit(fb,r"size=%ux%u us=%llu\n",r"size=%ux%u us=%llu native=%u\n")
    edit(fb,"(unsigned long long)micros(drawn));","(unsigned long long)micros(drawn),(unsigned)pkx_native);")
    # Keep only diagnostic samples that match a retained Metal target. This
    # hint never influences display, memory mapping, power or synchronization.
    edit(tree/"loader_return.c","static bool pkx_journal_full;",r'''static bool pkx_journal_full;
static uint32_t pkx_sampled_fence[32];
bool pkx_trace_present(uint32_t fence);
bool
pkx_trace_present(uint32_t fence)
{
    return fence && __atomic_load_n(&pkx_sampled_fence[fence&31],__ATOMIC_RELAXED)==fence;
}
static void
pkx_trace_request(const char *line)
{
    const char *prefix="pagani: A830 render client=backboardd ";
    while (*prefix) if (*line++!=*prefix++) return;
    while (*line) {
        if (!__builtin_strncmp(line," fence=",7)) {
            line+=7;
            uint32_t n=0, digits=0;
            while (*line>='0' && *line<='9' && digits<9) {
                n=n*10+(unsigned)(*line++-'0');
                digits++;
            }
            if (!*line && n) __atomic_store_n(&pkx_sampled_fence[n&31],n,__ATOMIC_RELAXED);
            return;
        }
        ++line;
    }
}''')
    edit(tree/"loader_return.c","    static bool keep_trace;",
         "    static bool keep_trace;\n    pkx_trace_request(line);")
    edit(fb,'extern "C" int adreno8_say(const char *, ...);',
         'extern "C" int adreno8_say(const char *, ...);\nextern "C" bool pkx_trace_present(uint32_t);')
    edit(fb,"        if (pkx_presented<=5 || !(pkx_presented&511))",
         "        if (pkx_presented<=2 || pkx_trace_present(pkx_last_fence))")


def home_diagnostics(base,tree,edit):
    """Bounded display and process telemetry for the disposable Home screen."""
    src=tree/"loader_return.c"
    edit(src,'"PAGANI-APP ", "PAGANI-UI ",','"PAGANI-APP ", "PAGANI-UI ", "PAGANI-HOME ", "PKX-EXIT ",')
    exitc=tree/"kern_exit.c"
    shutil.copyfile(base/"xnu/bsd/kern/kern_exit.c",exitc)
    anchor="\t/* hakios: an exit by a signal with a reason (a guard exception, code signing...) says which */"
    edit(exitc,anchor,r'''    {
        const char *app=proc_best_name(p);
        if (app && (!strcmp(app,"SpringBoard") || !strcmp(app,"backboardd") || !strcmp(app,"Setup"))) {
            extern void loader_log_line(const char *);
            char line[144];
            snprintf(line,sizeof(line),"PKX-EXIT %s pid=%d status=%d signal=%d ns=%u code=%#llx\n",
                app,proc_getpid(p),WIFEXITED(rv) ? WEXITSTATUS(rv) : -1,
                WIFSIGNALED(rv) ? WTERMSIG(rv) : 0,
                exit_reason ? exit_reason->osr_namespace : 0,exit_reason ? exit_reason->osr_code : 0ull);
            loader_log_line(line);
        }
    }
''' + anchor)
    fb=tree/"iokit/Kernel/MiniIOMobileFramebuffer.cpp"
    edit(fb,'extern "C" bool pkx_trace_present(uint32_t);',r'''extern "C" bool pkx_trace_present(uint32_t);
static uint32_t pkx_shown_count,pkx_native_count,pkx_restore_count;
static uint64_t pkx_lost_count,pkx_first_us,pkx_last_us,pkx_transfer_us,pkx_max_us;
extern "C" void pkx_screen_report(void);
extern "C" void
pkx_screen_report(void)
{
    adreno8_say("pagani: A830 display shown=%u native=%u lost=%llu restore=%u first=%llu last=%llu sum=%llu max=%llu\n",
        pkx_shown_count,pkx_native_count,(unsigned long long)pkx_lost_count,pkx_restore_count,
        (unsigned long long)pkx_first_us,(unsigned long long)pkx_last_us,
        (unsigned long long)pkx_transfer_us,(unsigned long long)pkx_max_us);
}''')
    edit(fb,"\tuint32_t        fSwapsShown;","\tuint32_t        fSwapsShown;\n\tbool            fPKXDirect;")
    # A direct frame leaves fBackBuffer out of date. Restore it once when
    # changing paths, before any video, partial layers or removal are applied.
    text=fb.read_text()
    a=text.index("            bool native=layer==0 && !fOver && fBackBuffer")
    b=text.index("                /* Matched BGRA geometry.",a)
    test=text[a:b].replace("bool native=layer==0 && !fOver &&","bool native=")
    test=test.replace("pkx_waited[layer]","pkx_waited[0]")
    test=test.replace("if (native && s->kpixels","pkx_direct=native && s->kpixels").replace(">=256) {",">=256;")
    edit(fb,text[a:b],"            if (!layer && pkx_direct && !fOver) {\n")
    anchor="\t/* fb_yuv: the video layers first, under the rest (see gYUV) */"
    edit(fb,anchor,r'''    bool pkx_direct=false;
    if (surfaces[0] && swapWord(swap,SWAP_SURFACE(0))==surfaces[0]->sid) {
        MiniIOSurface *s=surfaces[0];
        int32_t src[4],dst[4];
        memcpy(src,swap+SWAP_SOURCE(0),sizeof(src));
        memcpy(dst,swap+SWAP_DEST(0),sizeof(dst));
''' +test+ r'''    }
    if (fPKXDirect && !pkx_direct && fBase && fBackBuffer && fRowBytes==4864 &&
        fPanelHeight==2640 && fPanelWidth==1216 && fBase!=fBackBuffer) {
        const volatile uint32_t *from=(const volatile uint32_t *)fBase;
        uint32_t *to=(uint32_t *)fBackBuffer;
        for (unsigned i=0;i<1216u*2640u;++i) to[i]=from[i];
        ++pkx_restore_count;
    }
''' +anchor)
    edit(fb,"\tfSwapsShown++;",r'''    fPKXDirect=pkx_native;
    fSwapsShown++;
    pkx_shown_count=fSwapsShown;
    pkx_lost_count=fReportLost;
    pkx_last_us=micros(drawn);
    if (!pkx_first_us) pkx_first_us=pkx_last_us;
    if (pkx_native) {
        ++pkx_native_count;
        uint64_t elapsed=micros(drawn-shown);
        pkx_transfer_us+=elapsed;
        if (elapsed>pkx_max_us) pkx_max_us=elapsed;
    }''')
    hfi=tree/"bsd/dev/adreno8/adreno8_hfi.c"
    anchor=r'    printf("pagani: A830 final HFI interrupts=%u\n",__atomic_load_n(&hfi_irqs,__ATOMIC_RELAXED));'
    edit(hfi,anchor,anchor+'\n    extern void pkx_screen_report(void);\n    pkx_screen_report();')


def framebuffer(base,tree,edit):
    """Publish the A830 Metal plug-in and correlate presented surfaces with fences."""
    fb=tree/"iokit/Kernel/MiniIOMobileFramebuffer.cpp"
    shutil.copy2(base/"xnu/iokit/Kernel"/fb.name,fb)
    edit(fb,'#define kAcceleratorPluginClassName    "ArcturusDevice"',
         '#define kAcceleratorPluginClassName    "AnnibaleMetalDevice"')
    edit(fb,'accelerator->setProperty("ArcturusEngineVersion", "2.0-arcturus");\n'
         '\t\taccelerator->setProperty("ArcturusRenderer", "Adreno 642L Tile-First");',
         'accelerator->setProperty("model", "Adreno (TM) 830");')
    edit(fb,'IOLog("ArcturusEngine: %s=%u: bound ArcturusDevice via ArcturusEngine.bundle (SM7325 Adreno 642L); "',
         'printf("pagani: A830 accelerator %s=%u HakiosMetal AnnibaleMetalDevice "')
    edit(fb, '"user space may remove or restore " kAcceleratorPluginNameKey " and " kAcceleratorPluginClassNameKey "\\n",',
         '"bound\\n",')
    edit(fb,'printf("MiniIOMobileFramebuffer: swap %u: the GPU is not done with surface %u after %u ms; dropped, the "',
         'printf("pagani: A830 frame dropped swap=%u surface=%u wait_ms=%u, the "')
    gpu=tree/"iokit/Kernel/AnnibaleGPU.cpp"
    edit(gpu,'#include "AnnibaleGPUWait.inc"',r'''/* Written and read only with gGPULock held.
 * An overwritten sample yields no attribution. Never label a reused slot. */
struct pkx_client { uint32_t fence; int pid; char who[24]; };
static pkx_client pkx_owners[256];
#include "AnnibaleGPUWait.inc"''')
    edit(tree/"iokit/Kernel/AnnibaleGPUSubmit.inc",
         "b->surface->drawn = request->fence;", r'''b->surface->drawn = request->fence;
                pkx_client &owner=pkx_owners[request->fence & 255];
                if (owner.fence!=request->fence || owner.pid!=(int)fPid) {
                    owner.fence=request->fence;
                    owner.pid=(int)fPid;
                    proc_selfname(owner.who,sizeof(owner.who));
                }''')
    edit(gpu, "MiniIOSurfaceDrawn(MiniIOSurface * surface, uint64_t milliseconds)\n{",
         "pkx_wait_surface(MiniIOSurface * surface, uint64_t milliseconds, pkx_client *client)\n{")
    edit(gpu, "if (done && fence != 0) {",r'''if (done && fence != 0) {
            pkx_client &owner=pkx_owners[fence & 255];
            if (client && owner.fence==fence && surface->drawn==fence)
                *client=owner;''')
    edit(gpu, "/* The processor governor's tick",r'''bool
MiniIOSurfaceDrawn(MiniIOSurface *surface, uint64_t milliseconds)
{
    return pkx_wait_surface(surface,milliseconds,nullptr);
}

/* The processor governor's tick''')
    edit(fb,'#include "MiniIOSurface.h"',r'''#include "MiniIOSurface.h"
struct pkx_client { uint32_t fence; int pid; char who[24]; };
extern bool pkx_wait_surface(MiniIOSurface *, uint64_t, pkx_client *);''')
    wait='\tfor (unsigned layer = 0; layer < SWAP_LAYERS; layer++) {\n\t\tif (surfaces[layer] != NULL && !MiniIOSurfaceDrawn(surfaces[layer], SWAP_GPU_MS)) {'
    edit(fb,wait,r'''    pkx_client pkx_waited[SWAP_LAYERS]={};
    for (unsigned layer = 0; layer < SWAP_LAYERS; layer++) {
        if (surfaces[layer] != NULL && !pkx_wait_surface(surfaces[layer], SWAP_GPU_MS, &pkx_waited[layer])) {''')
    edit(fb,'\tfSwapsShown++;',r'''	fSwapsShown++;
    static uint32_t pkx_presented, pkx_last_fence;
    for (unsigned layer=0; layer<SWAP_LAYERS; ++layer) {
        const pkx_client &client=pkx_waited[layer];
        if (!client.fence || client.fence==pkx_last_fence || !surfaces[layer] ||
            surfaces[layer]->drawn!=client.fence || !(layers & (1u << layer))) continue;
        pkx_last_fence=client.fence;
        ++pkx_presented;
        if (pkx_presented<=12 || !(pkx_presented&127))
            printf("pagani: A830 present frame=%u layer=%u sid=%u fence=%u sample=%u client=%s pid=%d\n",
                   fSwapsShown,layer,(unsigned)surfaces[layer]->sid,pkx_last_fence,pkx_presented,
                   client.who,client.pid);
        break;
    }''')
    # The XNU console does not retain ordinary framebuffer printf calls on all
    # profiles. Use the same bounded return log as GPU submit/completion.
    edit(fb,'extern bool pkx_wait_surface(MiniIOSurface *, uint64_t, pkx_client *);',
         'extern bool pkx_wait_surface(MiniIOSurface *, uint64_t, pkx_client *);\n'
         'extern "C" int adreno8_say(const char *, ...);')
    for event in ("accelerator ", "frame dropped ", "present "):
        edit(fb,'printf("pagani: A830 '+event,'adreno8_say("pagani: A830 '+event)


def profile_arg(argv):
    options = [s for s in argv if s.startswith("--gx")]
    if not options:
        return None
    if len(options) != 1 or options[0] not in {"--gx=" + k for k in PROFILES}:
        raise ValueError("Select one named --gx= profile")
    return options[0][5:]


def battery_guard(hfi, edit):
    """Add the K90 battery caps and retain PKX110's lower silicon limits."""
    edit(hfi, "#define SPEED_CUT_TENTHS        750", """#define SPEED_CUT_TENTHS        750
extern int annibale_battery_temperature(void);
static uint8_t pkx_battery_limit;""")
    edit(hfi, "step_floor = MIN(MAX(floor, 3u), adreno8_speed_asked);", """step_floor = MIN(MAX(floor, 3u), adreno8_speed_asked);
    int celsius = annibale_battery_temperature();
    if (celsius < 5 || celsius >= 45 || (pkx_battery_limit == 2 && celsius >= 43))
        pkx_battery_limit = 2;
    else if (celsius >= 42 || (pkx_battery_limit && celsius >= 40))
        pkx_battery_limit = 1;
    else
        pkx_battery_limit = 0;""")
    edit(hfi, "want = MIN(MAX(want, floor), adreno8_speed_limit);", """uint32_t cap = pkx_battery_limit == 2 ? 1u :
        pkx_battery_limit == 1 ? step_floor : adreno8_speed_asked;
    want = MIN(MAX(want, floor), MIN(adreno8_speed_limit, cap));""")


def zap_io(zap, edit):
    """Write device mappings with naturally aligned accesses and no overrun."""
    edit(zap, "static vm_offset_t zap_metadata;", r'''/* Device mappings cannot take XNU memmove's unaligned final STP.
 * Read the file as bytes, use aligned volatile words, and handle exact tails. */
static void
pkx_zap_store(vm_offset_t where, const uint8_t *src, uint32_t length)
{
    while (length && (where & 3)) {
        *(volatile uint8_t *)where = src ? *src++ : 0;
        where++;
        length--;
    }
    while (length >= 4) {
        *(volatile uint32_t *)where = src ? zap_u32(src) : 0;
        if (src) src += 4;
        where += 4;
        length -= 4;
    }
    while (length) {
        *(volatile uint8_t *)where = src ? *src++ : 0;
        where++;
        length--;
    }
}

static vm_offset_t zap_metadata;''')
    edit(zap, "memcpy((void *)metadata_view, data, image.header_size);",
         "pkx_zap_store(metadata_view, data, image.header_size);")
    edit(zap, "memcpy((void *)(metadata_view + image.header_size), data + image.hash_offset, image.hash_size);",
         "pkx_zap_store(metadata_view + image.header_size, data + image.hash_offset, image.hash_size);")
    edit(zap, "memcpy((void *)at, data + segment->file_offset, segment->file_size);",
         "pkx_zap_store(at, data + segment->file_offset, segment->file_size);")
    edit(zap, "memset((void *)(at + segment->file_size), 0, segment->memory_size - segment->file_size);",
         "pkx_zap_store(at + segment->file_size, NULL, segment->memory_size - segment->file_size);")


def cmdline(name):
    step, secure, clock, _ = PROFILES[name]
    _,speed,depth=PERF.get(name,(2,1,1))
    return [f"adreno8={step}", "adreno8_pause=0", "adreno8_keep=1", "adreno8_return=0",
            f"adreno8_secure_preflight={secure}", f"adreno8_gmuclk={clock}",
            f"adreno8_speed={speed}", f"adreno8_inflight={depth}", "wfi=0", "wfe_mode=0"] + (
            ["gpu_irq=1"] if step>=23 else []) + (["fbwidth=1216","fbheight=2640"] if name in NATIVE else []) + (
            ["pkx_guest=1"] if name in OFFLINE else [])


def board_check(dt):
    iommu = dt.split("qcom,kgsl-iommu@3da0000 {", 1)[1].split("\n\t\t};", 1)[0]
    if 'compatible = "qcom,kgsl-smmu-v2";' not in iommu or "reg = <0x3da0000 0x40000>;" not in iommu:
        raise ValueError("Unknown PKX110 SMMU")
    for sid, name in enumerate(("gfx3d_user", "gfx3d_lpac", "gfx3d_secure")):
        node = iommu.split(name + " {", 1)[1].split("};", 1)[0]
        if (f"iommus = <0x275 0x{sid:02x} 0x00>;" not in node or "dma-coherent;" in node or
                'compatible = "qcom,smmu-kgsl-cb";' not in node):
            raise ValueError("Unexpected stream " + name)
    gmu = dt.split("qcom,gmu@3d37000 {", 1)[1].split("};", 1)[0]
    if "interrupts = <0x00 0x130 0x04 0x00 0x131 0x04>;" not in gmu:
        raise ValueError("Unexpected HFI interrupt layout")


def configure(root, tree, dt, edit, name):
    validate_hfi(root / "private/ios27-24B119/build")
    board_check(dt)
    step, secure, clock, seconds = PROFILES[name]
    _,speed,depth=PERF.get(name,(2,1,1))
    dev = tree / "bsd/dev/adreno8"
    driver = dev / "adreno8.c"
    port = tree / "pagani_gpu_port.c"
    mem = dev / "adreno8_memory.c"
    smmu = dev / "adreno8_smmu.c"
    loader = (root / "upstream/hakios-xnu-kernel/arch/arm64/boot/src/run.c").read_text()
    if not loader.rstrip().endswith("write_logs(klog, klog_len);\n\treturn 1;\n}"):
        raise ValueError("Only the cold-reset loader may host retained GPU memory")
    edit(port, "limit=13;", f"limit={step};")
    edit(port, '''PE_parse_boot_argn("adreno8_keep",&override,sizeof(override)) ||
        PE_parse_boot_argn("adreno8_return",&override,sizeof(override)) ||
        PE_parse_boot_argn("adreno8_gmuclk",&override,sizeof(override)) ||''',
         f'''stage != limit ||
        !PE_parse_boot_argn("adreno8_keep",&override,sizeof(override)) || override!=1 ||
        !PE_parse_boot_argn("adreno8_return",&override,sizeof(override)) || override!=0 ||
        !PE_parse_boot_argn("adreno8_gmuclk",&override,sizeof(override)) || override!={clock} ||
        !PE_parse_boot_argn("adreno8_secure_preflight",&override,sizeof(override)) || override!={secure} ||
        !PE_parse_boot_argn("loader_return_after",&override,sizeof(override)) || override!={seconds} ||''')
    edit(driver, '''if (asked!=13 || raw_nop || empty_powerup || adreno8_gpu8_return || only || adreno8_skip_steps || adreno8_gpu8_keep ||
        adreno8_gmu_from_pll || adreno8_direct_ring || direct_ring || secure_mode_arg) return;''',
         f'''if (asked!={step} || raw_nop || empty_powerup || adreno8_gpu8_return || only ||
        adreno8_skip_steps || !adreno8_gpu8_keep || adreno8_gmu_from_pll!={clock} ||
        adreno8_direct_ring || direct_ring || secure_mode_arg!={secure} ||
        adreno8_gpu8_secure_mode!={secure} || adreno8_gpu8_ifpc || adreno8_gpu8_preempt ||
        adreno8_gpu_stall || adreno8_gpu_coherent || adreno8_gpu_recover_enabled ||
        adreno8_speed_asked!={speed} || adreno8_inflight!={depth} || adreno8_pause_ms || adreno8_fine) return;''')
    edit(driver, '#include "adreno8_smmu_private.h"',
         '#include "adreno8_smmu_private.h"\n#include "adreno8_secure_private.h"')
    # No CPU access to assigned pages during shutdown. The loader only reads
    # the kernel log and the separate display reservation before cold reset.
    edit(driver, "    pkx_stop_ok=true;", r'''    pkx_stop_ok=true;
    printf("pagani: A830 reset retained=%u cb0=%u cb3=%u xfer=%u lost=%u\n",
        adreno8_memory_retained(),adreno8_gpu_space.is_on,adreno8_secure_space.is_on,
        adreno8_secure_xfer_state(),adreno8_secure_lost());''')
    edit(driver, '''return adreno8_gpu_prepare() && adreno8_gpu_memory_enable() &&
	    (adreno8_direct_ring ? adreno8_ordinary_start() : adreno8_hwsched_start());''',
         r'''if (!adreno8_secure_preflight()) {
        printf("pagani: A830 CB3 preflight rejected\n");
        return false;
    }
    printf("pagani: A830 CB3 preflight passed\n");
    if (!adreno8_gpu_prepare()) return false;
    printf("pagani: A830 SQE AQE prepared\n");
    if (!adreno8_gpu_memory_enable()) return false;
    printf("pagani: A830 CB0 SID0+1 verified\n");
    bool ok=adreno8_hwsched_start();
    printf("pagani: A830 HWSCHED acknowledged=%u state=%u lost=%u\n",
        ok,adreno8_secure_xfer_state(),adreno8_secure_lost());
    return ok;''')
    edit(smmu, "return !(ctl&SCTLR_M) && !(fs&FSR_ALL) && GMU_CONTEXT==2 && GMU_STREAM==5;",
         r'''for (unsigned i=0; i<=3; i+=3) {
        uint32_t cb=(adreno8_smmu_pages+i)*adreno8_smmu_page;
        uint32_t cfg=adreno8_rd(adreno8_smmu.base+cb+SMMU_CB_SCTLR);
        uint32_t fault=adreno8_rd(adreno8_smmu.base+cb+SMMU_CB_FSR);
        printf("pagani: A830 cb%u ctl=%#x fs=%#x\n",i,cfg,fault);
        if ((cfg&SCTLR_M) || (fault&FSR_ALL)) return false;
    }
    return !(ctl&SCTLR_M) && !(fs&FSR_ALL) && GMU_CONTEXT==2 && GMU_STREAM==5;''')
    edit(mem, 'printf("adreno8: secure preflight-only mode: START stops here without MP_ASSIGN or MEM_ALLOC reply\\n");',
         r'''printf("pagani: A830 kind5 preflight passed size=%u align=%u no handover\n",size,alignment);''')
    edit(dev / "adreno8_hwsched.c", 'printf("adreno8: MEM_ALLOC kind ', 'printf("pagani: A830 MEM_ALLOC kind ')
    edit(dev / "adreno8_gpu.c", 'printf("adreno8: GPU %s failed;', 'printf("pagani: A830 GPU %s failed;')
    edit(dev / "adreno8_hfi.c", 'printf("adreno8: %u: HFI %u (%s) sequence %u timed out',
         'printf("pagani: A830 %u: HFI %u (%s) sequence %u timed out')
    if secure >= 3:
        validate_route(root / "private/ios27-24B119/build")
        edit(dev/"adreno8_hwsched.c", "secure = request.kind == 5 && request.flags == 0x1007;",
             r'''secure = request.kind == 5 && request.flags == 0x1007;
    if (secure && (request.handle!=5 || request.size!=0x138000 || request.align!=0)) {
        printf("pagani: A830 unknown kind5 layout, stopping\n");
        return false;
    }''')
        for unit, keys in {
            "secure": ["secure handover attempted", "secure handover complete",
                       "secure handover input rejected", "MP_ASSIGN batch %u %s returned"],
            "translation": ["translation walk verified", "%u: secure translation 3a ready",
                            "%u: secure translation 3a stopped at %s", "secure translation 3b ready",
                            "secure translation 3b failed"],
            "memory": ["secure allocation experiment ends here", "secure allocation ready for MEM_ALLOC"],
            "hwsched": ["HWSCHED START acknowledged", "unsupported MEM_ALLOC kind"],
            "hfi": ["%u: DCVS acknowledged"],
            "gpu": ["GPU OOB acknowledged", "GPU CP wrote"],
        }.items():
            for key in keys:
                edit(dev/f"adreno8_{unit}.c", 'printf("adreno8: '+key, 'printf("pagani: A830 '+key)
    if secure == 4:
        validate_mapping(root / "private/ios27-24B119/build")
        edit(driver, "    bool ok=adreno8_hwsched_start();", r'''    bool ok=adreno8_hwsched_start();
    ok=ok && adreno8_secure_xfer_state()==SECURE_XFER_READY && !adreno8_secure_lost();''')
        edit(driver, "uint32_t gf=adreno8_rd(adreno8_smmu.base+SMMU_SGFSR);", r'''if (number>=14) {
                uint32_t f0=adreno8_rd(adreno8_smmu.base+
                    adreno8_smmu_pages*adreno8_smmu_page+SMMU_CB_FSR);
                uint32_t f3=adreno8_rd(adreno8_smmu.base+
                    (adreno8_smmu_pages+3)*adreno8_smmu_page+SMMU_CB_FSR);
                ok=ok && !((f0|f3)&FSR_ALL) && !adreno8_secure_lost() &&
                    adreno8_secure_xfer_state()==SECURE_XFER_READY;
                printf("pagani: A830 step=%u cb0_fault=%#x cb3_fault=%#x ready=%u\n",number,f0,f3,ok);
            }
            uint32_t gf=adreno8_rd(adreno8_smmu.base+SMMU_SGFSR);''')
        edit(dev/"adreno8_hfi.c", 'printf("pagani: A830 %u: DCVS acknowledged; GX status %#x (%s); GPU execution remains pending\\n",',
             'printf("pagani: A830 %u: DCVS acknowledged speed=160MHz ddr=2 GX status %#x (%s)\\n",')
    if step >= 17:
        validate_power(root / "private/ios27-24B119/build")
        battery_guard(dev/"adreno8_hfi.c", edit)
        gpu=dev/"adreno8_gpu.c"
        for key in ("GPU fault: RBBM_INT=", "GPU RAW %s: check power",
                    "GPU RAW %s: queue", "GPU RAW %s: HFI ACK received",
                    "GPU powerup list IOVA=", "GPU CP initialization acknowledged",
                    "GPU scratch actual="):
            edit(gpu, 'printf("adreno8: '+key, 'printf("pagani: A830 '+key)
        edit(gpu, 'if (!oob_acked || !gpu_accessible()) {', r'''printf("pagani: A830 OOB ack=%u GX status=%#x\n", oob_acked, gpu_gmu_read(GMU_PWR_CLK_STATUS));
    if (!oob_acked || !gpu_accessible()) {''')
        edit(gpu, 'if (adreno8_direct_ring &&\n\t    (!adreno8_translation_walk(&adreno8_gpu_space, sqe->gpu_address,',
             'if (gpu_state == GPU_PREPARED &&\n\t    (!adreno8_translation_walk(&adreno8_gpu_space, sqe->gpu_address,')
    if step >= 18:
        validate_cp(root / "private/ios27-24B119/build", dt)
        if name != "submit":
            zap_io(dev/"adreno8_zap.c", edit)
        hdr=(dev/"adreno8_zap_private.h").read_text()
        if ("#define ADRENO8_ZAP_BASE 0x9b09a000ULL" not in hdr or
                "#define ADRENO8_ZAP_SIZE 0x2000u" not in hdr):
            raise ValueError("Unexpected ZAP placement")
        for unit,keys in {
            "zap": ["zap: PAS %#llx failed", "zap: invalid or missing", "zap: metadata",
                    "zap: PAS 13 authentication succeeded"],
            "context": ["context %s failed", "ctx %u (slot %u)", "context %u pages ready",
                        "ctx %u EOP timeout", "ctx %u fault record", "context %u pass %u",
                        "standard context reused"],
        }.items():
            for key in keys:
                edit(dev/f"adreno8_{unit}.c", 'printf("adreno8: '+key, 'printf("pagani: A830 '+key)
        edit(dev/"adreno8_hfi.c", 'adreno8_hfi_dump_queues(prefix);',
             r'''adreno8_hfi_dump_queues(prefix);
    printf("pagani: A830 queue status ao=%#x fence=%#x power=%#x\n",ao,fence,power);
    if (ao || fence || !GMU_PWR_GX_UP(power) || adreno8_space_faulted(&adreno8_gmu_space))
        return false;''')
    if step >= 23:
        validate_submit(root / "private/ios27-24B119/build")
        dispatch = tree/"bsd/dev/annibale/annibale_gpu_dispatch.c"
        for key in ("AnnibaleGPU requires", "AnnibaleGPU external BO", "AnnibaleGPU service registration",
                    "AnnibaleGPU registered"):
            edit(dispatch,'adreno8_say("adreno8: '+key,'adreno8_say("pagani: A830 '+key)
        hfi=dev/"adreno8_hfi.c"
        for key in ("waits for the GPU sleep", "the GMU's interrupt", "waits for the GPU look"):
            edit(hfi, 'printf("adreno8: '+key, 'printf("pagani: A830 '+key)
        edit(hfi, "void\nadreno8_hfi_irq_attach(void)", r'''void pkx_stop_hfi_irq(void);
void pkx_stop_hfi_irq(void)
{
    if (hfi_irq_on) {
        gic_v3_spi_mask(ADRENO8_HFI_INTID);
        hfi_irq_on=false;
    }
    printf("pagani: A830 final HFI interrupts=%u\n",__atomic_load_n(&hfi_irqs,__ATOMIC_RELAXED));
}

void
adreno8_hfi_irq_attach(void)''')
        edit(driver,"    pkx_stopping = true;","    pkx_stopping = true;\n    extern void pkx_stop_hfi_irq(void);\n    pkx_stop_hfi_irq();")
    edit(driver, 'printf("adreno8: keeping everything up (adreno8_keep): the GMU\'s firmware goes on running and answering\\n");',
         r'''printf("pagani: A830 completed=%u requested=%u reset_only=1\n",completed,asked);
        adreno8_init_done=true;
        loader_return();
        return;''')
    if name in GRAPHICS:
        validate_service(root/"private/ios27-24B119/build")
        if name in JOURNAL: journal_logging(tree,edit)
        client_logging(tree,edit)
        edit(driver,"        adreno8_init_done=true;\n        loader_return();\n        return;",
             r'''        if (completed!=23 || asked!=23 || adreno8_secure_lost()) {
            adreno8_init_done=true;
            loader_return();
            return;
        }
        printf("pagani: A830 ready for iOS clients\n");''')
    print(f"PKX110 {name}: stages 1..{step}, secure={secure}, clock={clock}, cold reset, {seconds}s limit")
