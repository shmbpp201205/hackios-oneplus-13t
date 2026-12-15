"""Bounded stages 4..8 from the K90 driver. No GMU startup or GPU DMA."""
import hashlib
import re
import shutil
import subprocess

def configure(root,tree,out,dt,gcc,gpucc,edit):
    prior=root/"private/ios27-24B119/build/dsu-keys-cx/20261215-150809/verified.txt"
    assert hashlib.sha256(prior.read_bytes()).hexdigest()=="f3687c22f621d422ea4b88bc60155545bb89103b245df5fb4eeb074295a1b728"
    assert "CX restored=0x222f801 expected=0x222f801" in prior.read_text(errors="replace")
    dev=tree/"bsd/dev/adreno8"
    cx=dev/"adreno8_cx.c"
    driver=dev/"adreno8.c"
    gmu=dev/"adreno8_gmu.c"
    for prop in ("reg = <0x3da0000 0x40000>","reg = <0x3d37000 0x68000 0x3d40000 0x10000>",
                 "0x3d50000 0x10000 0x3d61000 0x3000 0x3d9e000 0x2000","Adreno830v2"):
        assert prop in dt,prop
    path=root/"tools/pagani_gpu_clocks.h"
    branches=re.findall("0x[a-f0-9]+",path.read_text().split("pkx_branches[]={")[1].split("};")[0])
    assert len(set(branches))==len(branches)==12
    for off in branches+["0x71010","0x71150"]:
        block=(gpucc if off in branches else gcc).split(".enable_reg = "+off+",")[1].split(".hw.init")[0]
        assert ".enable_mask = BIT(0)," in block,off
    subprocess.run(["cc","-Wall","-Werror","-Wextra","-O1","-fsanitize=address,undefined",
        "-fno-sanitize-recover=all","-std=c11",root/"tools/pagani_gpu_clocks_test.c",
        "-o",out/"test-clocks"],check=True)
    subprocess.run([out/"test-clocks"],check=True)
    shutil.copy2(path,dev/path.name)
    edit(cx,"bool\nadreno8_step_clocks(void)",r'''static uint32_t pkx_cc_read(uint32_t off)
{
    return adreno8_rd(adreno8_gpucc.base+off);
}
static void pkx_cc_write(uint32_t off,uint32_t value)
{
    adreno8_wr(adreno8_gpucc.base+off,value);
    adreno8_settle();
}
#include "pagani_gpu_clocks.h"
static struct pkx_votes votes;
bool pkx_restore_clocks(void);
bool pkx_restore_clocks(void)
{
    bool ok=pkx_clock_restore(&votes);
    printf("pagani: A830 clock release ok=%u pending=%u\n",ok,votes.count);
    return ok;
}
static bool pkx_k90_clocks(void);
bool adreno8_step_clocks(void)
{
    adreno8_need(&adreno8_gcc);
    if (!adreno8_gcc.base || !adreno8_gpucc.base || adreno8_gmu_from_pll) return false;
    uint32_t src=pkx_cc_read(GPUCC_GMU_RCGR+4);
    uint32_t axi=adreno8_rd(adreno8_gcc.base+GCC_DDRSS_GPU_AXI);
    uint32_t noc=adreno8_rd(adreno8_gcc.base+GCC_GPU_GEMNOC_GFX);
    printf("pagani: A830 inherited clk src=%#x ddr=%#x noc=%#x\n",src,axi,noc);
    if (axi==UINT32_MAX || noc==UINT32_MAX || !(axi&1) || !(noc&1) ||
        (src&RCG_SOURCE_MASK) || (pkx_cc_read(GPUCC_GMU_RCGR)&1u) ||
        (pkx_cc_read(GPUCC_GMU_BCR)&1u) || !pkx_clock_before(&votes)) return false;
    if (!pkx_k90_clocks()) return false;
    uint32_t smmu=pkx_cc_read(GPUCC_SMMU_VOTE_CBCR);
    printf("pagani: A830 clk x=%#x gmu=%#x smmu=%#x\n",pkx_cc_read(GPUCC_CX_CBCR),
           pkx_cc_read(GPUCC_CX_GMU_CBCR),smmu);
    return (smmu&(CBCR_OFF|1u))==1u;
}
static bool
pkx_k90_clocks(void)''')
    # Prevent the optional reparenting and shared GCC writes altogether.
    edit(cx,'if (!adreno8_clock_on(&adreno8_gcc, "ddrss_gpu_axi", GCC_DDRSS_GPU_AXI, false)) {',
         'if (!(adreno8_rd(adreno8_gcc.base+GCC_DDRSS_GPU_AXI)&CBCR_ENABLE)) {')
    edit(cx,'uint32_t value = adreno8_set(&adreno8_gcc, "gpu_gemnoc_gfx", GCC_GPU_GEMNOC_GFX, CBCR_ENABLE);',
         'uint32_t value=adreno8_rd(adreno8_gcc.base+GCC_GPU_GEMNOC_GFX);')
    edit(cx,'if (!adreno8_clock_source("gmu_clk_src", GPUCC_GMU_RCGR, 0)) return false;',
         'if (pkx_cc_read(GPUCC_GMU_RCGR+4)&RCG_SOURCE_MASK) return false;')
    edit(cx,'if (!adreno8_cx_ready()) {',r'''if (!adreno8_cx_ready()) {
        printf("pagani: A830 CX clocks not running x=%#x gmu=%#x\n",
           adreno8_rd(adreno8_gpucc.base+GPUCC_CX_CBCR),adreno8_rd(adreno8_gpucc.base+GPUCC_CX_GMU_CBCR));''')
    edit(driver,'if (adreno8_cx_changed) {',r'''extern bool pkx_restore_clocks(void);
    if (!pkx_restore_clocks()) { loader_return(); return; }
    if (adreno8_cx_changed) {''')
    edit(driver,'printf("adreno8: %u: FAILED; the steps after it are not attempted\\n", number);',
         'printf("pagani: A830 failed step=%u\\n",number);')
    edit(driver,'if (asked > count) {',r'''if (asked>8 || only || adreno8_skip_steps || adreno8_gpu8_keep ||
        adreno8_gmu_from_pll || adreno8_direct_ring || direct_ring || secure_mode_arg) return;
    if (asked > count) {''')
    edit(gmu,'if (power == 0xffffffff) {',r'''uint32_t reset=adreno8_rd(adreno8_gmu.base+GMU_CM3_SYSRESET);
    uint32_t fw=adreno8_rd(adreno8_gmu.base+GMU_FW_INIT_RESULT);
    printf("pagani: A830 GMU reset=%#x fw=%#x gx=%#x\n",reset,fw,power);
    if (reset==UINT32_MAX || !(reset&1) || fw==UINT32_MAX || fw==GMU_FW_ALREADY ||
        (power&3)!=3) return false;
    if (power == 0xffffffff) {''')
    edit(gmu,'if (readback[0] != first || readback[1] != second) {',r'''adreno8_settle();
    if (save[0]!=adreno8_rd(adreno8_gmu.base+GMU_DTCM) ||
        save[1]!=adreno8_rd(adreno8_gmu.base+GMU_DTCM+4)) {
        printf("pagani: A830 DTCM restore failed\n");
        loader_return();
        return false;
    }
    if (readback[0] != first || readback[1] != second) {''')
    edit(gmu,'printf("adreno8: %u: DTCM write/read passed; original words restored\\n", adreno8_step);',
         r'''printf("pagani: A830 DTCM readback and restore passed\n");''')
    edit(gmu,"static bool adreno8_image_asked_quietly;", "static bool adreno8_image_asked_quietly;")
    edit(dev/"adreno8_smmu.c","return !adreno8_direct_ring || adreno8_smmu_early_ns_tlb();",
        r'''printf("pagani: A830 SMMU page=%u pages=%u contexts=%u matches=%u fsr=%#x\n",
        adreno8_smmu_page,adreno8_smmu_pages,adreno8_smmu_contexts,adreno8_smmu_matches,
        adreno8_rd(adreno8_smmu.base+SMMU_SGFSR));
    return !adreno8_direct_ring || adreno8_smmu_early_ns_tlb();''')
    edit(tree/"pagani_gpu_port.c","limit=3;","limit=8;")
    edit(tree/"pagani_gpu_port.c",'adreno8_say("pagani: A830 stage limit=',r'''if (stage>3) {
        extern bool pkx_fw_probe(void);
        if (!pkx_fw_probe()) { adreno8_say("pagani: A830 firmware check failed\n"); return; }
    }
    adreno8_say("pagani: A830 stage limit=''')
    with gmu.open("a") as f:
        f.write(r'''
bool pkx_fw_probe(void);
bool pkx_fw_probe(void)
{
    if (!adreno8_read_firmware() || adreno8_gmu_firmware_size!=88896) return false;
    const char *files[]={"gen80000_sqe.fw","gen80000_aqe.fw","gen80000_zap.mbn"};
    const unsigned size[]={111476,25044,12088};
    for (unsigned i=0;i<3;i++) {
        uint64_t n=0;
        if (!adreno8_image_file("fw",files[i],&n) || n!=size[i]) return false;
    }
    printf("pagani: A830 4 firmware files present, GMU records validated\n");
    return true;
}
''')
