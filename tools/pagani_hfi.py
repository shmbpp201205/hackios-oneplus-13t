"""PKX110 native Adreno GMU and HFI test. Only use with the one-shot reset loader."""
from pathlib import Path
import hashlib
import re
import shutil


def board_check(dt, cx):
    gpu = dt.split('qcom,kgsl-3d0@3d00000 {')[1].split('\n\t\t};')[0]
    gmu = dt.split("qcom,gmu@3d37000 {")[1].split("};")[0]
    smmu = dt.split("kgsl-smmu@3da0000 {")[1].split("};")[0]
    for blob, fields in (
        (gpu, ('qcom,chipid = <0x44050001>', 'qcom,gpu-model = "Adreno830v2"',
               'qcom,adreno-gpu-gen8-0-1', 'qcom,ubwc-mode = <0x05>')),
        (smmu, ('phandle = <0x275>', 'reg = <0x3da0000 0x40000>',
                'qcom,use-3-lvl-tables;', 'dma-coherent;')),
        (gmu, ('iommus = <0x275 0x05 0x00>', 'qcom,gen8-gmu',
               'qcom,gmu-freq-table = <0x1dcd6500 0x40 0x26be3680 0x80>')),
    ):
        for field in fields:
            if field not in blob:
                raise ValueError("Unexpected PKX110 DT: " + field)
    ddr = [int(x, 0) for x in re.search(r'qcom,bus-table-ddr = <([^>]+)>;',gpu)[1].split()]
    ref = [int(x) for x in re.findall(r'\d+', cx.split('adreno8_bw_kb[BW_COUNT] = {')[1].split('};')[0])]
    bins = [s for s in re.split(r'qcom,gpu-pwrlevels-\d+ \{',gpu)[1:] if 'qcom,speed-bin = <0xe8>' in s]
    if len(bins) != 1 or len(ddr) != 12 or ddr != ref:
        raise ValueError("Unknown speed bin or DDR table")
    levels = [(int(h,0),int(l,0),int(b,0)) for b,l,h in re.findall(
        r'qcom,bus-freq = <(\w+)>;\s+qcom,level = <(\w+)>;\s+qcom,gpu-freq = <(\w+)>;',bins[0])][::-1]
    table = cx.split('adreno8_boot_speeds[] = {')[1].split('};')[0]
    expected = [tuple(int(v,0) for v in row) for row in re.findall(r'{ (\d+), (\w+), (\d+) }',table)]
    if levels != expected or len(levels) != 14 or levels[0] != (160000000, 50, 2):
        raise ValueError("Unexpected PKX110 GPU performance levels")
    return levels, ddr


def configure(root, base, tree, dt, edit):
    from pagani_result import summary
    baseline = root/"private/ios27-24B119/build/dsu-gmu/20261215-153236"
    result = summary(baseline)
    if result["log_sha256"] != "955d40458f4fff13b1a435f2db8c03a7f069ffd65fea6629b9b7f19aa63e023f" or \
        not result["return_timer_seen"] or result["dsu"]["writes"] or result["dsu"]["errors"]:
        raise ValueError("Invalid GMU baseline")
    dev = tree/"bsd/dev/adreno8"
    drv = dev/"adreno8.c"
    gmu = dev/"adreno8_gmu.c"
    smmu = dev/"adreno8_smmu.c"
    hfi = dev/"adreno8_hfi.c"
    levels, ddr = board_check(dt,(dev/"adreno8_cx.c").read_text())
    print(f"PKX110 bin 232: {len(levels)} GPU levels and {len(ddr)} DDR levels match")
    # This build takes ownership of GMU firmware pages only and never hands them
    # to another kernel. OpenDuet finishes the trial with a board reset.
    src = root/"upstream/hakios-xnu-kernel"
    core = (src/"arch/arm64/boot/loader.c").read_text()
    reset = (src/"arch/arm64/boot/src/return.c").read_text()
    if "run_kernel(0, 0);\n\t}\n\treboot();" not in core or \
       "reset_system(0 /* EfiResetCold */" not in reset:
        raise ValueError("The loader must reset after the guest returns")
    loader = tree/"loader_return.c"
    shutil.copyfile(base/"xnu/osfmk/arm64/loader_return.c",loader)
    edit(loader,"extern void hakios_adreno_quiesce(void);",
         "extern void hakios_adreno_quiesce(void);\nextern void pkx_stop_gmu(void);")
    edit(loader,"\thakios_adreno_quiesce();","\tpkx_stop_gmu();\n\thakios_adreno_quiesce();")
    edit(tree/"pagani_gpu_port.c","limit=8;","limit=13;")
    edit(drv,"if (asked>8 || only", "if (asked!=13 || raw_nop || empty_powerup || adreno8_gpu8_return || only")
    edit(drv, "if (asked > count) {", "adreno8_watch_seconds = 0;\n\tif (asked > count) {")
    # Do not free the pages of either DMA or I/O aliases in this one-shot profile.
    # First stop the GMU and withdraw the translation, then wait for cold reset.
    edit(drv,'#include "adreno8_zap_private.h"',r'''#include "adreno8_zap_private.h"
#include "adreno8_smmu_private.h"
void pkx_stop_gmu(void);
static bool pkx_started, pkx_stopping;
static bool pkx_stop_ok;''')
    edit(drv, "static void\nadreno8_gpu8_block_stop(void)",r'''void
pkx_stop_gmu(void)
{
    if (!pkx_started || pkx_stopping) return;
    pkx_stopping = true;
    if (adreno8_gmu_runs) {
        adreno8_wr(adreno8_gmu.base + GMU_GMU2HOST_MASK, ~0u);
        adreno8_wr(adreno8_gmu.base + GMU_AO_INTERRUPT_MASK, ~0u);
        adreno8_wr(adreno8_gmu.base + GMU_AHB_FENCE_CLR, ~0u);
        adreno8_wr(adreno8_gmu.base + GMU_CM3_SYSRESET, 1u);
        adreno8_settle();
        uint32_t r=adreno8_rd(adreno8_gmu.base+GMU_CM3_SYSRESET);
        printf("pagani: A830 CM3 stopped reset=%#x\n",r);
        if (r!=1) return;
        adreno8_gmu_runs=adreno8_gmu_talks=false;
    }
    if (adreno8_rsc_woken_by_us) {
        uint32_t r=adreno8_rd(adreno8_gmu.base+GMU_RSCC_CONTROL_REQ);
        if (r==UINT32_MAX) return;
        adreno8_wr(adreno8_gmu.base+GMU_RSCC_CONTROL_REQ,r&~2u);
        adreno8_settle();
        adreno8_rsc_woken_by_us=false;
    }
    if (adreno8_gmu_space.is_on) {
        adreno8_quiet=true;
        adreno8_space_off(&adreno8_gmu_space,GMU_MATCH);
        adreno8_quiet=false;
        printf("pagani: A830 GMU translation off=%u\n",!adreno8_gmu_space.is_on);
        if (adreno8_gmu_space.is_on) return;
    }
    pkx_stop_ok=true;
    /* Allocations remain wired until the board resets, even on failure. */
}

static void
adreno8_gpu8_block_stop(void)''')
    edit(drv,'''if (adreno8_reset_required || adreno8_memory_retained()) {
		printf("adreno8: stop: GPU shutdown requires host cold reset; retaining memory and mappings\\n");
		return;
	}''',r'''if (pkx_started) {
        pkx_stop_gmu();
        if (!pkx_stop_ok || adreno8_reset_required) {
            printf("pagani: A830 stop incomplete, retaining mappings until reset\n");
            loader_return();
            return;
        }
        goto restore_cx;
    }''')
    edit(drv,"    if (!pkx_restore_clocks())", "restore_cx:\n    if (!pkx_restore_clocks())")
    edit(drv,"for (unsigned i = 0; i < adreno8_gmu_demand_count; i++) {",
         'if (pkx_started) { printf("pagani: A830 GMU buffers retained for reset\\n"); return; }\n\t'
         'for (unsigned i = 0; i < adreno8_gmu_demand_count; i++) {')
    edit(drv,'adreno8_step = number;\n\t\tif (!each[i]()) {',r'''adreno8_step = number;
        if (number >= 9) {
            if (adreno8_speed_bin!=232 || adreno8_gx_count!=15 ||
                adreno8_gx_hz[1]!=160000000u || adreno8_gx_level[1]!=50) {
                printf("pagani: A830 power table mismatch\n");
                break;
            }
            pkx_started=true;
            printf("pagani: A830 starting step=%u\n",number);
        }
        if (!each[i]()) {''')
    edit(drv,'completed = number;',r'''if (number >= 9) {
            bool ok=adreno8_gmu_space.is_on && adreno8_space_route_check(
                &adreno8_gmu_space,GMU_STREAM,GMU_MATCH) &&
                !adreno8_space_faulted(&adreno8_gmu_space);
            uint32_t gf=adreno8_rd(adreno8_smmu.base+SMMU_SGFSR);
            uint32_t fw=adreno8_rd(adreno8_gmu.base+GMU_FW_INIT_RESULT);
            printf("pagani: A830 status step=%u sid5_cb2=%u gfsr=%#x fw=%#x\n",number,ok,gf,fw);
            if (!ok || gf || (number>=11 && (fw&GMU_FW_STARTED_MASK)!=GMU_FW_STARTED)) break;
        }
        completed = number;''')
    # Only use the controller's own DT-assigned SID. No takeover of a live bank.
    edit(smmu,"return !adreno8_direct_ring || adreno8_smmu_early_ns_tlb();",r'''if (adreno8_smmu_page!=4096 || adreno8_smmu_pages!=32 ||
        adreno8_smmu_contexts!=21 || adreno8_smmu_matches!=24 ||
        adreno8_rd(adreno8_smmu.base+SMMU_SGFSR)) return false;
    uint32_t cb2=(adreno8_smmu_pages+GMU_CONTEXT)*adreno8_smmu_page;
    uint32_t ctl=adreno8_rd(adreno8_smmu.base+cb2+SMMU_CB_SCTLR);
    uint32_t fs=adreno8_rd(adreno8_smmu.base+cb2+SMMU_CB_FSR);
    printf("pagani: A830 cb2 ctl=%#x fs=%#x\n",ctl,fs);
    return !(ctl&SCTLR_M) && !(fs&FSR_ALL) && GMU_CONTEXT==2 && GMU_STREAM==5;''')
    edit(gmu, 'printf("adreno8: %u: GMU firmware loaded: %#x bytes verified\\n", adreno8_step, written);',
         'printf("pagani: A830 firmware verified bytes=%u\\n",written);')
    edit(gmu, 'if (!adreno8_scm_gpu_init()) {',r'''if (!adreno8_scm_gpu_init()) {
        printf("pagani: A830 GPU init call failed\n");''')
    edit(hfi,'/* Gen8 switched the performance table to message 15 in HFI 2.6.1. */',
         'printf("pagani: A830 HFI version=%#x\\n",version);')
    edit(hfi,'adreno8_hfi_tables_sent = true;',r'''printf("pagani: A830 HFI acknowledged gpu=%u ddr=%u\n",adreno8_gx_count,BW_COUNT);
    adreno8_hfi_tables_sent = true;''')
