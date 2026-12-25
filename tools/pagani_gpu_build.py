"""Build and link a separate development XNU. No boot image or device access."""
import json
import os
import shlex
import hashlib
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import sys
from concurrent.futures import ThreadPoolExecutor
import pagani_gx

root=Path(__file__).resolve().parents[1]
base=Path((root/"private/wsl-builddir.txt").read_text().strip())
obj=base/"xnu/BUILD/obj/DEVELOPMENT_ARM64_BCM2837"
source=root/"research/remote/dodge-kernel-6d82333/xnu/files"
report=root/"private/ios27-24B119/build/driver-check"
touch="--touch" in sys.argv
gauge="--gauge" in sys.argv
survey="--survey" in sys.argv
endurance="--endurance" in sys.argv
language="--language" in sys.argv
keys="--keys-cx" in sys.argv
gmu="--gmu" in sys.argv
hfi="--hfi" in sys.argv
gx=pagani_gx.profile_arg(sys.argv)
if gx=="prefetch":
    raise ValueError("prefetch uses the existing --gx=cadence kernel")
cold_start="--cold-start" in sys.argv
if cold_start and gx!="response":
    raise ValueError("--cold-start requires --gx=response")
if gx and not hfi: raise ValueError("GX requires --hfi")
if hfi and not gmu: raise ValueError("--hfi requires --gmu")
if gmu and not keys: raise ValueError("--gmu requires --keys-cx")
if keys and not language: raise ValueError("--keys-cx requires --language")
if language and not endurance: raise ValueError("--language requires --endurance")
if endurance and not survey: raise ValueError("--endurance requires --survey")
if survey and not gauge: raise ValueError("--survey requires --gauge")
if gauge and not touch: raise ValueError("--gauge requires --touch")
if touch: report=report/("power" if endurance else "survey" if survey else "gauge" if gauge else "touch")
if language: report=report.parent/"language"
if keys: report=report.parent/"keys-cx"
if gmu: report=report.parent/"gmu"
if hfi: report=report.parent/"hfi"
if gx: report=report.parent/("gx-"+gx+("-cold" if cold_start else ""))
dual128="--dual128" in sys.argv
if dual128:
    if gx!="adaptive": raise ValueError("dual128 requires --gx=adaptive")
    report=report.with_name("gx-adaptive-dual128")
    if os.getenv("PKX_STAGE") in ("latency","fair","account","queue","deadline","gallery","early","stride","handoff","relay","frames","flow","signal","pulse","tempo","glide","dawn"): report=report.with_name("gx-adaptive-"+os.environ["PKX_STAGE"])
report.mkdir(exist_ok=True,parents=True)
out=Path(tempfile.mkdtemp(prefix="sm8750-",dir="/tmp/ios27-24B119"))
tree=out/"files"
shutil.copytree(source,tree)
def replace_once(path,before,after):
    original=path.read_text()
    if original.count(before)!=1: raise ValueError(f"Source mismatch in {path}: {before}")
    path.write_text(original.replace(before,after))

# HakiOS 12377 uses the XNU-internal prototypes for kmem.
replace_once(tree/"bsd/dev/adreno8/adreno8_private.h","#include <vm/vm_kern.h>",
             "#include <vm/vm_kern.h>\n#include <vm/vm_kern_xnu.h>")
# The local MiniIOSurface owns one header page and then the pixel array.
# Imported client memory is rejected before this branch by the driver.
iosurface=(base/"xnu/iokit/Kernel/MiniIOSurface.h").read_text()
if not all(x in iosurface for x in ("one page of shared state, then the pixels","clientReadOnly","kpixels")):
    raise ValueError("Unverified surface layout")
mem=tree/"iokit/Kernel/AnnibaleGPUMemory.inc"
replace_once(mem,"s->backing != NULL ? s->backing : s->memory","s->memory")
replace_once(mem,"s->backing != NULL ? s->backingOffset : PAGE_SIZE","PAGE_SIZE")
replace_once(mem,"MiniIOSurfaceProbe(s, MINISURF_PROBE_IMPORT, 0);",
             "/* This MiniIOSurface has no import tracing callback. */")
# There is no cached CPU fence on this version. Synchronize every
# non-coherent completion instead of changing the shared object layout.
replace_once(tree/"iokit/Kernel/AnnibaleGPU.cpp",
             " && surface->cpuSyncedFence != fence) {\n\t\t\tsurface->cpuSyncedFence = fence;",") {")
board=base/"xnu/bsd/dev/board"
for name in ("drivers.c","thermal.c","board.c","board_table.h"):
    shutil.copy2(board/name,tree/name)
# Supply TSENS independently of EPSS. PKX110 uses four controllers, with
# 15, 7, 16 and 9 channels per the vendor DT. Never synthesize a CPU OPP.
soc=(root/"upstream/hakios-xnu-kernel/arch/arm64/boot/dts/pagani/soc.dtsi").read_text()
dt=(root/"private/pkx110.dts").read_text()
tsens=[0xc228000,0xc229000,0xc22a000,0xc22b000]
counts=[15,7,16,9]
assert [int(n,0) for n in re.search(r"tsens = <([^>]+)>",soc)[1].split()]==tsens
for n,addr in enumerate(tsens):
    node=dt.split(f"tsens{n}@{addr:x} {{",1)[1].split("};",1)[0]
    assert 'compatible = "qcom,tsens-v2"' in node and f"reg = <0x{addr:x} 0x1ff " in node
    assert int(re.search(r"#qcom,sensors = <(0x[0-9a-f]+)>",node)[1],0)==counts[n]
replace_once(tree/"board_table.h",'.name = "pagani",',
             '.name = "pagani",\n\t\t.thermal = { .tsens = { '+", ".join(map(hex,tsens))+' } },')
replace_once(tree/"thermal.c","unsigned n = 0;\n\n\t*silent = 0;",
             "static const unsigned channels[TH_CONTROLLERS] = { 15,7,16,9 };\n"
             "\tunsigned n = 0, responding = 0;\n\n\t*silent = 0;")
replace_once(tree/"thermal.c","tsens[c] != 0 && again < 4",
             "tsens[c] != 0 && s < channels[c] && again < 4")
replace_once(tree/"thermal.c","answered[n] = true;",
             "answered[n] = true;\n\t\t\t\tresponding |= (1u << c);")
replace_once(tree/"thermal.c","hot = th_hottest(readings, n);",
             "hot = th_hottest(readings, n);\n\tif (responding != 15u) (*silent)++;")
replace_once(tree/"thermal.c","tell_look(t, which);", """tell_look(t, which);
        if (looks == 0 || looks % 20 == 0 || silent || t >= 650 || t == TH_NONE)
            printf("pagani: TSENS sample %u hottest=%d sensor=%u missing=%u\\n",looks,t,which,silent);
        if (t == TH_NONE || t >= 650 || silent) {
            printf("pagani: TSENS early return\\n");
            loader_return();
        }""")
replace_once(tree/"thermal.c","if (mode == 0) {",
             'if (mode != 1 || !hakios_board() || strcmp(hakios_board()->name,"pagani")) {')
shutil.copy2(root/"tools/pagani_gpu_port.c",tree/"pagani_gpu_port.c")
gcc=(root/"research/OnePlusOSS/gcc-sun.c").read_text()
for off in re.findall(r"BRANCH\((0x[0-9a-f]+)\)",(tree/"pagani_gpu_port.c").read_text()):
    assert (f".halt_reg = {off}," in gcc or f".enable_reg = {off}," in gcc or
            off=="0x71004" and "regmap_update_bits(regmap, 0x71004, BIT(0), BIT(0))" in gcc)
for res in ("ldof3","ldof2","ldob8","smpd4","smpf5","smpg3","smpi7"):
    assert f'qcom,resource-name = "{res}";' in dt
for prefix in ("qcom,vccq-parent", "vdd-wlan-rfa2", "qcom,bt-vdd-rfa1p25"):
    assert f'{prefix}-supply = <0x41d>;' in dt
assert 'reg = <0x3d90000 0x9800>' in dt and 'qcom,tcs-distance = <0x2a0>' in dt
assert '[GPUCC_GPU_CC_CX_BCR] = { 0x907c }' in (root/"research/OnePlusOSS/gpucc-sun.c").read_text()
cx=tree/"bsd/dev/adreno8/adreno8_cx.c"
if keys:
    ref=root/"research/remote/iola1999-hakios-xnu-kernel-k90-port/xnu/files/bsd/dev/adreno8"
    for p in ref.iterdir():
        if p.is_file():
            assert p.read_bytes().replace(b"\r\n",b"\n")==(
                source/"bsd/dev/adreno8"/p.name).read_bytes().replace(b"\r\n",b"\n"),p
    gpucc=(root/"research/OnePlusOSS/gpucc-sun.c").read_text()
    assert ".gdscr = 0x9080," in gpucc and ".gds_hw_ctrl = 0x9094," in gpucc
    sample=(report.parents[1]/"dsu-test/20261215-112208/verified.txt").read_text(errors="replace")
    assert "gpucc cx gdscr (0x3d99080) = 0x222f801" in sample
    assert "gpucc cx hw control (0x3d99094) = 0x2a00010a" in sample
    replace_once(cx,"if ((gdscr | hw) & GDSC_POWER_ON) {",r'''printf("pagani: A830 CX before=%#x hw=%#x\n",gdscr,hw);
    if (gdscr != 0x0222f801u || hw != 0x2a00010au) {
        printf("pagani: A830 CX inherited state changed, no request\n");
        return false;
    }
    if ((gdscr | hw) & GDSC_POWER_ON) {''')
    replace_once(cx,"return (adreno8_rd(adreno8_gpucc.base + GPUCC_CX_GDSCR) | adreno8_rd(adreno8_gpucc.base + GPUCC_CX_HW_CTRL)) & GDSC_POWER_ON;",
                 """uint32_t g=adreno8_rd(adreno8_gpucc.base + GPUCC_CX_GDSCR);
    uint32_t h=adreno8_rd(adreno8_gpucc.base + GPUCC_CX_HW_CTRL);
    return g!=0xffffffff && h!=0xffffffff && ((g|h)&GDSC_POWER_ON);""")
    replace_once(cx,'printf("adreno8: %u: THE CX HALF IS UP: %llu us after the write\\n", adreno8_step, waited / 1000);',
        r'''printf("pagani: A830 CX on=%#x hw=%#x us=%llu\n",
            adreno8_rd(adreno8_gpucc.base+GPUCC_CX_GDSCR),
            adreno8_rd(adreno8_gpucc.base+GPUCC_CX_HW_CTRL),waited/1000);''')
    replace_once(cx.parent/"adreno8.c","\t\tadreno8_cx_changed = false;",
        r'''        adreno8_sleep_us(100);
        uint32_t got=adreno8_rd(adreno8_gpucc.base+GPUCC_CX_GDSCR);
        printf("pagani: A830 CX restored=%#x expected=%#x\n",got,adreno8_cx_saved_gdscr);
        if ((got&0x7fffffffu)!=adreno8_cx_saved_gdscr) {
            printf("pagani: A830 CX restore mismatch\n");
            loader_return();
        }
        adreno8_cx_changed = false;''')
    replace_once(cx.parent/"adreno8.c",'printf("adreno8: %u: completed\\n", number);',
        'printf("adreno8: %u: completed\\n", number);\n'
        '        if (number>=3) printf("pagani: A830 step=%u passed\\n",number);')
    if gmu:
        from pagani_gmu_probe import configure
        configure(root,tree,out,dt,gcc,gpucc,replace_once)
        if hfi:
            from pagani_hfi import configure as configure_hfi
            configure_hfi(root,base,tree,dt,replace_once)
            if gx:
                pagani_gx.configure(root,tree,dt,replace_once,gx)
                if gx in pagani_gx.SYSTEM_METAL:
                    pagani_gx.framebuffer(base,tree,replace_once)
                    if gx in pagani_gx.SURFACE:
                        pagani_gx.surface_logging(tree,replace_once)
                        if gx in pagani_gx.RENDER:
                            pagani_gx.display_logging(tree,replace_once)
                        if gx in pagani_gx.NATIVE:
                            subprocess.run(["g++","-O2","-Wall","-Wextra","-Werror","-std=c++17",
                                            root/"tools/pagani_native_test.cpp","-o",out/"native-test"],check=True)
                            subprocess.run([out/"native-test"],check=True)
                            pagani_gx.native_output(root,tree,replace_once)
                            if gx in pagani_gx.HOME:
                                pagani_gx.home_diagnostics(base,tree,replace_once)
replace_once(cx,'adreno8_get(&adreno8_gpucc, "gpu_cc_gmu bcr", GPUCC_GMU_BCR);\n\tadreno8_get(&adreno8_gpucc, "gmu_clk_src command",',
             'adreno8_get(&adreno8_gpucc, "gpu_cc_cx bcr", 0x907c);\n\t'
             'adreno8_get(&adreno8_gpucc, "gpu_cc_gmu bcr", GPUCC_GMU_BCR);\n\tadreno8_get(&adreno8_gpucc, "gmu_clk_src command",')
replace_once(cx,'if (db->magic[0] != 0xdb', 'if (db == NULL) return 0;\n\tif (db->magic[0] != 0xdb')
replace_once(cx,'strlcpy(id, name, sizeof(id));',
             'size_t id_len = strnlen(name, sizeof(id) + 1);\n'
             '\tif (id_len > sizeof(id)) return 0;\n\tmemcpy(id, name, id_len);')
replace_once(cx, 'slave->id == 0 || slave->count > 512',
             'slave->id == 0 || slave->count > 512 || (slave->header_offset & 3u) || '
             'slave->header_offset + slave->count * sizeof(*entry) > CMD_DB_SIZE - sizeof(*db)')
replace_once(cx, 'count = 0;\n\t\t\t}\n\t\t\tfor (unsigned l', 'return 0;\n\t\t\t}\n\t\t\tfor (unsigned l')
assert 'reg = <0x100000 0x1f4200>' in dt and 'reg = <0x898000 0x4000>' in dt
assert 'compatible = "qcom,cnss-peach"' in dt and 'supported-ids = <0x110e>' in dt
assert 'compatible = "qcom,peach-bt"' in dt and 'qcom,wlan-rc-num = <0x00>' in dt
replace_once(tree/"drivers.c", "if (CONFIG_ADRENO_A6XX) {",
             "extern void pagani_adreno_init(void);\n"
             "\tpagani_adreno_init();\n\tif (CONFIG_ADRENO_A6XX) {")
if touch:
    package=root/"research/remote/UniXNU-OnePlus13T-8c182958"
    touchsrc=package/"UniXNU-Pagani-Drivers/drivers/PaganiInput"
    kit=package/"UniXNU-sm8750-common/kits/Sm8750Platform"
    node=dt.split("synaptics_tcm_hbp@0 {",1)[1].split("};",1)[0]
    for item in ('chip-name = "S3910"', 'status = "okay"', 'vdd-supply = <0x400>',
                 'vcc-supply = <0x408>', 'irq-gpio = <0x26 0xa2', 'reset-gpio = <0x26 0xa1'):
        assert item in node, item
    for n,ph,uv in [(4,0x400,1800000),(16,0x408,3100000)]:
        rail=dt.split(f"regulator-pm-humu-l{n} {{",1)[1].split("};",1)[0]
        assert f"phandle = <{ph:#x}>" in rail
        for limit in ("min","max"):
            assert f"regulator-{limit}-microvolt = <{uv:#x}>" in rail
    for p in [touchsrc/"S3910.h",touchsrc/"S3910.c",kit/"PeripheralIO.h",kit/"Rpmh.h",
              package/"UniXNU-Pagani_SM8750/package/PaganiPeripherals.h",root/"tools/pagani_touch.c"]:
        shutil.copy2(p,tree/p.name)
    replace_once(tree/"S3910.c","#include <string.h>","#include <libkern/libkern.h>")
    # Never send TouchComm configuration to an unknown controller.
    replace_once(tree/"S3910.c","if (s->length<24) return -71;",
                 'if (s->length<24 || memcmp(s->payload+2,"S3910",5)) return -71;')
    replace_once(tree/"drivers.c","\tpagani_adreno_init();",
                 "\tpagani_adreno_init();\n\textern void pagani_touch_init(void);\n\tpagani_touch_init();")
if gauge:
    bat=touchsrc.parent/"PaganiBattery"
    for name in ["BatteryGauge.h","BatteryGauge.c","BatteryI2c.h","BatteryI2c.c","BatteryText.h"]:
        shutil.copy2(bat/name,tree/name)
    shutil.copy2(root/"tools/pagani_gauge.c",tree/"pagani_gauge.c")
    # Leave any inherited, busy I2C engine alone. Never cancel another master's command.
    replace_once(tree/"BatteryI2c.c","        /* a command left running (a boot loader's transfer cut short) */\n"
                 "        stop_command(io);\n        if (rd(io, PbiWinSe, PBI_GENI_STATUS) & 1u) return -16;",
                 "        return -16;")
    replace_once(tree/"drivers.c","\tpagani_touch_init();",
                 "\tpagani_touch_init();\n\textern void pagani_gauge_init(void);\n\tpagani_gauge_init();")
    for setting in ("reg = <0x984000 0x4000>", "pinctrl-0 = <0x6cc 0x6cd>", "oplus,batt_nfg8011b;",
                    "bq27541-battery@55", "reg = <0x55>", "qcom,clk-freq-out = <0x186a0>"):
        assert setting in dt.split("i2c@984000 {",1)[1].split("};",1)[0]
    for off in ("0x23004","0x23000","0x17020","0x17024"):
        assert f" = {off}," in gcc
if survey:
    wifi=touchsrc.parent/"PaganiWifi"
    if endurance:
        shutil.copy2(root/"tools/pagani_power.h",tree/"pagani_power.h")
        for off in (0x39018,0x39090,0x3908c,0x3902c,0x39028):
            assert f".halt_reg = {off:#x}," in gcc
        assert "[GCC_USB30_PRIM_BCR] = { 0x39000 }" in gcc
        for off in (0x2910,0x2906,0x2908,0x2b06,0x2b0b,0x2606,0x2952,0x2706,0x2709):
            assert hex(off) in (bat/"BatterySpmi.h").read_text()
    for p in [wifi/"WifiPmic.h",touchsrc.parent/"PaganiBt/BtGeni.h",root/"tools/pagani_survey.c"]:
        shutil.copy2(p,tree/p.name)
    if keys:
        for name,items in {
            "pwrkey":("interrupts = <0x00 0x13 0x07 0x03>", "linux,code = <0x74>"),
            "resin":("interrupts = <0x00 0x13 0x06 0x03>", "linux,code = <0x73>"),
            "vol_down":("gpios = <0x67b 0x06 0x01>", "linux,code = <0x72>"),
            "oplus-magic-buttom":("gpios = <0x26 0x61 0x01>", "linux,code = <0x2df>"),
        }.items():
            block=re.search(r'(?m)^\s*'+name+r' \{([^}]+)\}',dt)[1]
            assert all(i in block for i in items),name
        assert 'phandle = <0x67b>;' in dt.split('qcom,pm8550@1 {',1)[1].split('pinctrl@8800 {',1)[1].split('};',1)[0]
        for p in (touchsrc/"Buttons.h",root/"tools/pagani_buttons.h"):
            shutil.copy2(p,tree/p.name)
        subprocess.run(["cc","-Wall","-Werror","-Wextra","-O1","-fsanitize=address,undefined",
            "-fno-sanitize-recover=all","-std=c11","-I"+str(base/"xnu/bsd/sys/board"),"-I"+str(tree),
            root/"tools/pagani_buttons_test.c","-o",out/"buttons-test"],check=True)
        subprocess.run([out/"buttons-test"],check=True)
    pmic=(wifi/"WifiPmic.c").read_text().split("static void read_pin(")[0]
    assert "chan_write(" not in pmic and "int pw_pmic_rail(" in pmic
    (tree/"WifiPmic.c").write_text(pmic)
    assert 'reg = <0xc42d000 0x4000 0xc400000 0x3000 0xc500000 0x400000 0xc440000 0x80000' in dt
    for off,bit in [(0x232a0,0),(0x2329c,1),(0x23298,2),(0x232b4,3),(0x1e76c,10)]:
        block=gcc.split(f".halt_reg = {off:#x},",1)[1].split(".hw.init",1)[0]
        assert ".enable_reg = 0x52010," in block and f".enable_mask = BIT({bit})," in block
    replace_once(tree/"drivers.c","\tpagani_touch_init();",
                 "\textern void pagani_survey_init(void);\n\tpagani_survey_init();\n\tpagani_touch_init();")
replace_once(tree/"thermal.c","hottest = t;", "hottest = t;\n\t\tpagani_sample_ok = (silent == 0 && t != TH_NONE);")
replace_once(tree/"thermal.c","static volatile int32_t hottest = TH_NONE;",
    """static volatile int32_t hottest = TH_NONE;
static volatile bool pagani_sample_ok;
bool pagani_thermal_limit(int32_t *t) {
    int32_t sample = hottest;
    if (!pagani_sample_ok || sample == TH_NONE) return false;
    *t = sample;
    return true;
}""")
if endurance:
    for msg in ("sample", "early return"):
        replace_once(tree/"thermal.c",f'printf("pagani: TSENS {msg}',f'say("pagani: TSENS {msg}')
if gx in pagani_gx.PERF:
    import pagani_pace
    pagani_pace.configure(root,tree,out,replace_once,pagani_gx.PERF[gx])
    if gx in pagani_gx.BLUR:
        pagani_pace.chart(root,tree,out,replace_once)
    if gx=="fast" or gx in pagani_gx.SCAN:
        replace_once(tree/"pagani_touch.c","uint64_t due=began+94000000;","uint64_t due=began+55000000;")
    if gx in pagani_gx.SCAN:
        pagani_pace.panel(root,tree,out,replace_once)
    if gx in pagani_gx.WALL:
        pagani_pace.wallpaper(root,tree,out,replace_once)
    if gx in pagani_gx.MOTION:
        import pagani_motion
        pagani_motion.configure(root,tree,out,replace_once)
        if gx in pagani_gx.QUIET:
            pagani_motion.quiet(root,tree,out,replace_once)
        if gx in pagani_gx.DOCK:
            pagani_motion.dock(root,tree,out,replace_once)
        if gx in pagani_gx.TRACK:
            pagani_motion.follow(root,tree,out,replace_once)
        if gx in pagani_gx.DAWN:
            pagani_motion.dawn(root,tree,out,replace_once)
        if gx in pagani_gx.LOAD:
            pagani_motion.load(tree,replace_once)
        if gx in pagani_gx.RECOVER:
            pagani_motion.recover(tree,replace_once)
        if gx in pagani_gx.TEMPERATURES:
            pagani_motion.temperatures(tree,replace_once)
        if gx in pagani_gx.REPEAT:
            pagani_motion.repeat(root,tree,out,replace_once)
        if gx in pagani_gx.PULSE:
            pagani_motion.pulse(root,tree,out,replace_once)
        if gx in pagani_gx.HANDS_ON:
            pagani_motion.interactive(tree,replace_once,gx in pagani_gx.MANUAL)
        if gx in pagani_gx.FIRST_WINDOW:
            pagani_motion.first_window(tree,replace_once)
        if gx in pagani_gx.EARLY_WINDOW:
            replace_once(tree/"iokit/Kernel/MiniIOMobileFramebuffer.cpp",
                         '#define PKX_FIRST_WINDOW 1',
                         '#define PKX_FIRST_WINDOW 1\n#define PKX_EARLY_WINDOW 1')
        if gx in pagani_gx.PANEL_CLOCK:
            pagani_motion.panel_clock(root,tree,out,replace_once)
        if gx in pagani_gx.RESERVE_RESULTS:
            pagani_motion.limit_poster_notes(tree,replace_once)
        if gx in pagani_gx.CONTROL_TEST:
            import pagani_controls
            pagani_controls.configure(root,tree,out,replace_once)
            if gx in pagani_gx.PULL_TIMING:
                pagani_controls.timing(tree,replace_once)
        if gx in pagani_gx.LIVE:
            pagani_motion.live(tree,replace_once)
        if gx in pagani_gx.LONG_SAMPLES:
            pagani_motion.sample_home(tree,replace_once)
        if gx in pagani_gx.NAV_PROBE:
            pagani_motion.navbar(root,tree,out,replace_once)
        if gx in pagani_gx.NARROW:
            pagani_motion.narrow(tree,replace_once,gx in pagani_gx.NAV_PROBE,
                                 gx in pagani_gx.WAKE_LEAD,gx in pagani_gx.CPU_TIMING,
                                 gx in pagani_gx.LINE_RESAMPLE,gx in pagani_gx.STAGE_COUNT)
        if gx in pagani_gx.WAIT_SAMPLE | pagani_gx.LIVE_WAIT:
            import pagani_wait
            pagani_wait.configure(root,tree,out,replace_once,gx in pagani_gx.LIVE_WAIT)
        if gx in pagani_gx.RETIRE_SAMPLE | pagani_gx.LIVE_CHIP:
            import pagani_retire
            pagani_retire.configure(root,tree,out,replace_once,gx in pagani_gx.LIVE_CHIP)
        if gx in pagani_gx.SLICE_SAMPLE:
            import pagani_slices
            pagani_slices.dock_log(tree,replace_once)
        if gx in pagani_gx.LIVE_LOG:
            import pagani_transfer
            pagani_transfer.reserve(tree,replace_once)
        if gx in pagani_gx.COPY_PROBE:
            import pagani_transfer
            pagani_transfer.configure(root,tree,out,replace_once,gx in pagani_gx.COPY_ADAPTIVE,
                                      gx in pagani_gx.COPY_LAB)
        if gx in pagani_gx.FLICK:
            import pagani_flick
            pagani_flick.configure(root,tree,out,replace_once)
            if gx in pagani_gx.TURN:
                pagani_flick.turn(root,tree,out,replace_once,stress=gx in pagani_gx.GRID)
            if gx in pagani_gx.STUDIO:
                pagani_flick.studio(root,tree,out,replace_once)
            if gx in pagani_gx.WITNESS:
                pagani_flick.witness(tree,replace_once)
            if gx in pagani_gx.LAUNCH_ONLY:
                pagani_flick.launch_only(tree,replace_once)
            if gx in pagani_gx.FIRST_PAGE:
                pagani_flick.first_page(root,tree,out,replace_once)
            if gx in pagani_gx.NEAR_TILE:
                pagani_flick.near_tile(root,tree,out,replace_once)
            if gx in pagani_gx.LAUNCH_SAMPLE | pagani_gx.FIRST_PAGE_DIAG:
                pagani_flick.measure_launch(root,tree,out,replace_once)
            if gx in pagani_gx.FIRST_PAGE_DIAG:
                pagani_flick.cut_early(root,tree,out,replace_once,gx in pagani_gx.FIXED_CUT,
                                       gx in pagani_gx.CHAIN)
    if gx in pagani_gx.RESPONSIVE:
        import pagani_governor
        pagani_governor.configure(root,tree,out,replace_once,startup=cold_start or gx in ("cadence","demand","adaptive"))
        if gx in ("cadence","demand","adaptive"):
            import pagani_cadence
            pagani_cadence.configure(tree,replace_once)
    if gx in ("demand","adaptive"):
        import pagani_demand
        pagani_demand.configure(root,board,tree,replace_once)
    if gx=="adaptive":
        import pagani_adaptive
        pagani_adaptive.verify_board(root,tree,dt)
        pagani_adaptive.patch(tree/"bsd/dev/adreno8/adreno8_hfi.c",replace_once)
        replace_once(tree/"bsd/dev/adreno8/adreno8_hfi.c", "if (idle >= SPEED_DOWN_NS && touch_age >= (uint64_t)adreno8_touch_ms * 1000000) {",
                     "if (adreno8_speed_now==7 || (idle >= SPEED_DOWN_NS && touch_age >= (uint64_t)adreno8_touch_ms * 1000000)) {")
    if dual128:
        import pagani_dual_ufs
        pagani_dual_ufs.configure(tree/'ufs.c',replace_once)
        if os.getenv('PKX_STAGE') in ('latency','fair','account','queue','deadline','gallery','early','stride','handoff','relay','frames','flow','signal','pulse','tempo','glide','dawn'):
            import pagani_latency
            pagani_latency.configure(tree,replace_once)
            if os.getenv("PKX_STAGE")=="fair":
                import pagani_fair
                pagani_fair.configure(base,tree,replace_once)
            elif os.getenv("PKX_STAGE") in ("account","queue","deadline","gallery","early","stride","handoff","relay","frames","flow","signal","pulse","tempo","glide","dawn"):
                import pagani_account
                pagani_account.configure(base,tree,replace_once)
                if os.getenv("PKX_STAGE") in ("queue","deadline","gallery","early","stride","handoff","relay","frames","flow","signal","pulse","tempo","glide","dawn"):
                    import pagani_queue
                    pagani_queue.configure(base,tree,replace_once)
                    if os.getenv("PKX_STAGE") in ("deadline","gallery","early","stride","handoff","relay","frames","flow","signal","pulse","tempo","glide","dawn"):
                        import pagani_deadline
                        pagani_deadline.configure(tree,replace_once)
                        if os.getenv("PKX_STAGE") in ("gallery","early","stride","handoff","relay","frames","flow","signal","pulse","tempo","glide","dawn"):
                            import pagani_gallery
                            pagani_gallery.kernel(tree,replace_once)
                            if os.getenv("PKX_STAGE") in ("early","stride","handoff","relay","frames","flow","signal","pulse","tempo","glide","dawn"):
                                import pagani_early
                                pagani_early.configure(tree,replace_once)
                                if os.getenv("PKX_STAGE") in ("stride","handoff","relay","frames","flow","signal","pulse","tempo","glide","dawn"):
                                    import pagani_stride
                                    pagani_stride.configure(tree,replace_once)
                                    if os.getenv("PKX_STAGE") in ("handoff","relay","frames","flow","signal","pulse","tempo","glide","dawn"):
                                        import pagani_handoff
                                        pagani_handoff.configure(tree,replace_once,relay=os.getenv("PKX_STAGE") in ("relay","frames","flow","signal","pulse","tempo","glide","dawn"))
                                        if os.getenv("PKX_STAGE") in ("frames","flow","signal","pulse","tempo","glide","dawn"):
                                            import pagani_frames
                                            pagani_frames.configure(tree,replace_once)
                                            if os.getenv("PKX_STAGE") in ("signal","pulse","tempo","glide","dawn"):
                                                import pagani_signal
                                                pagani_signal.configure(tree,replace_once)
                                                if os.getenv("PKX_STAGE") in ("pulse","tempo","glide","dawn"):
                                                    import pagani_pulse
                                                    pagani_pulse.configure(tree,replace_once)
                                                    if os.getenv("PKX_STAGE") in ("tempo","glide","dawn"):
                                                        import pagani_tempo
                                                        pagani_tempo.configure(tree,replace_once)
                                                        if os.getenv("PKX_STAGE") in ("glide","dawn"):
                                                            replace_once(tree/'pagani_stride_events.h','#define PKX_TEMPO 1',
                                                                         '#define PKX_GLIDE 1\n#define PKX_TEMPO 1')
        if os.getenv("PKX_STAGE")=="dawn":
            include='#include "pagani_stride_events.h"'
            for unit in ('loader_return.c','apfs_rw.c'):
                replace_once(tree/unit,include,'#define PKX_DAWN 1\n'+include)
    if gx=="responsepages":
        import pagani_unlock
        pagani_unlock.configure(root,tree,out,replace_once)
    if gx in pagani_gx.RECLAIM:
        import pagani_reclaim
        pagani_reclaim.configure(root,base,tree,out,replace_once,gx in pagani_gx.WITNESS)
        if gx in pagani_gx.MEMORY_LIVE:
            pagani_reclaim.measure(tree,replace_once,gx in pagani_gx.LARGE_RAM)
        if gx in pagani_gx.FIRST_PAGE_DIAG:
            pagani_reclaim.measure(tree,replace_once,True,True)
        if gx in pagani_gx.ALLOCATION_LAB:
            a='         __builtin_strncmp(line,"PKX-FX work vm ",15))) return false;'
            # The reclaim and GPU peak filters both see the same input.
            path=tree/"loader_return.c"
            s=path.read_text()
            if s.count(a)!=2: raise ValueError("Unknown memory journal filters")
            path.write_text(s.replace(a,'         __builtin_strncmp(line,"PKX-FX work bo ",15) &&\n'+a))
    if gx in pagani_gx.LARGE_RAM:
        import pagani_dram
        pagani_dram.configure(base,tree,replace_once)
    if gx in pagani_gx.RANGE_FIX:
        import pagani_health
        pagani_health.configure(root,tree,replace_once)
    if gx in pagani_gx.WINDOW_RETRY:
        replace_once(tree/"iokit/Kernel/MiniIOMobileFramebuffer.cpp",
                     "#define PKX_LINE_PROBE 1","#define PKX_LINE_PROBE 1\n#define PKX_WINDOW_RETRY 1")
        # The new stage added one more banner to the fixed reboot journal.
        # Suppress only redundant success banners, retaining every failure,
        # the hardware proof and the actual system check result.
        replace_once(tree/"loader_return.c","    static bool keep_trace;",r'''    static bool keep_trace;
    static const char *const duplicate_success[]={
        "stage0dsu: 24B119 PingFangUI 61473880 and 3 localized frameworks mounted ro",
        "stage0dsu: PKX110 4 stock Adreno firmware files verified by size",
        "stage0dsu: PKX110 24B119 initial RAM install",
        "stage0dsu: PKX110 Metal bundle, AIR and draw test present",
        "stage0dsu: 24B119 MPSCore MPSImage MPSFunctions RenderBox 5 shader files mounted ro"
    };
    for (unsigned i=0;i<sizeof(duplicate_success)/sizeof(duplicate_success[0]);i++) {
        const char *p=duplicate_success[i], *l=line;
        while (*p && *p==*l) { ++p; ++l; }
        if (!*p && (!*l || *l=='\n' || *l=='\r')) return false;
    }''')
def compile_one(src):
    cxx=src.suffix==".cpp"
    path=obj/("iokit/DEVELOPMENT/MiniIOMobileFramebuffer.cpo.json" if cxx else "bsd/DEVELOPMENT/adreno.o.json")
    if src.name=="loader_return.c": path=obj/"osfmk/DEVELOPMENT/loader_return.o.json"
    if src.name=="apfs_rw.c": path=obj/"bsd/DEVELOPMENT/apfs_rw.o.json"
    if src.name in ("apfs_w.c","apfs_vnops.c"): path=obj/("bsd/DEVELOPMENT/"+src.stem+".o.json")
    if src.name=="ufs.c": path=obj/"bsd/DEVELOPMENT/ufs.o.json"
    if src.name=="kern_exit.c": path=obj/"bsd/DEVELOPMENT/kern_exit.o.json"
    if src.name=="vm_pageout.c": path=obj/"osfmk/DEVELOPMENT/vm_pageout.o.json"
    if src.name=="arm_vm_init.c": path=obj/"osfmk/DEVELOPMENT/arm_vm_init.o.json"
    if src.name=="zalloc.c": path=obj/"osfmk/DEVELOPMENT/zalloc.o.json"
    entry=json.loads(path.read_text().strip().rstrip(","))
    a=entry["arguments"]
    a[a.index(entry["file"])]=str(src)
    dest=out/(src.stem+".o")
    a[a.index("-o")+1]=str(dest)
    for flag in ("-MF","-MJ","-MT","-MQ","-dependency-file","-serialize-diagnostics"):
        while flag in a:
            n=a.index(flag)
            del a[n:n+2]
    a=[v for v in a if v not in ("-MD","-MMD","-MP")]
    a+=["-I"+str(tree/"bsd"),"-I"+str(base/"xnu/iokit/Kernel"),"-I"+str(board),"-ferror-limit=8"]
    if src.name in ("apfs_w.c","apfs_vnops.c"): a+=["-I"+str(base/"xnu/bsd/miscfs/apfs")]
    if src.name=="vm_pageout.c": a+=["-I"+str(base/"xnu/osfmk/vm")]
    if src.name=="arm_vm_init.c": a+=["-I"+str(base/"xnu/osfmk/arm64")]
    if src.name=="zalloc.c": a+=["-I"+str(base/"xnu/osfmk/kern")]
    if endurance: a+=["-DPAGANI_ENDURANCE=1"]
    if gx and pagani_gx.PROFILES[gx][0]>=17: a+=["-DPAGANI_GX_BATTERY=1"]
    if language and src.name=="pagani_touch.c": a+=["-DPAGANI_LANGUAGE=1"]
    if keys: a+=["-DPAGANI_KEYS=1","-I"+str(tree)]
    if src.parent != tree:
        a+=["-Dannibale_image_file=hakios_image_file","-Dannibale_tl=hakios_tl",
            "-Dgpu_log=pagani_gpu_log","-Dgpu_va=pagani_gpu_va"]
    if src.name == "BoardGPU.cpp":
        a+=["-DMiniIOSurfaceDrawn=LegacyMiniIOSurfaceDrawn"]
    r=subprocess.run(a,cwd=entry["directory"],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
    return src.name,r.returncode,r.stdout

files=sorted(tree.rglob("*.c"))+sorted(tree.rglob("*.cpp"))+[base/"xnu/iokit/Kernel/BoardGPU.cpp"]
with ThreadPoolExecutor(max_workers=4) as pool:
    results=list(pool.map(compile_one,files))
print("Objects",out)
log="\n".join(f"{name} {'failed' if code else 'compiled'}\n{text}" for name,code,text in results)
(report/"integrated.log").write_text(log)
print(f"{sum(not code for _,code,_ in results)}/{len(results)} translation units compiled")
print("\n".join(sorted(set(re.findall(r"error: (.+)",log))))[:1300])

def symbols(paths):
    data=subprocess.check_output(["llvm-nm","-g",*map(str,paths)],text=True)
    defined=set()
    refs=set()
    for line in data.splitlines():
        fields=line.split()
        if len(fields)<2: continue
        if fields[-2]=="U": refs.add(fields[-1])
        else: defined.add(fields[-1])
    return defined,refs

if not all(code==0 for _,code,_ in results):
    raise SystemExit(1)
if any(out.glob("*.o")):
    exported,imports=symbols(sorted(out.glob("*.o")))
    provided,_=symbols([obj/"mach.development.bcm2837.unstripped"])
    provided.update(line.split()[-1] for line in subprocess.check_output(
        ["llvm-nm",obj/"mach.development.bcm2837.unstripped"],text=True).splitlines() if len(line.split())==3)
    missing=sorted(imports-exported-provided)
    (report/"integrated-unresolved.txt").write_text("".join(name+"\n" for name in missing))
    print("External symbol candidates requiring a link check",len(missing))
    print(" ".join(name for name in missing if "annibale" in name or "adreno8" in name)[:500])
entries=(obj/"link.filelist").read_text().splitlines()
if (tree/"apfs_rw.c").exists(): entries.remove(str(obj/"bsd/DEVELOPMENT/apfs_rw.o"))
for unit in ("apfs_w","apfs_vnops"):
    if (tree/(unit+".c")).exists(): entries.remove(str(obj/("bsd/DEVELOPMENT/"+unit+".o")))
if gx in ("demand","adaptive"): entries.remove(str(obj/"bsd/DEVELOPMENT/ufs.o"))
if hfi: entries.remove(str(obj/"osfmk/DEVELOPMENT/loader_return.o"))
if gx in pagani_gx.HOME: entries.remove(str(obj/"bsd/DEVELOPMENT/kern_exit.o"))
if gx in pagani_gx.RECLAIM: entries.remove(str(obj/"osfmk/DEVELOPMENT/vm_pageout.o"))
if gx in pagani_gx.LARGE_RAM: entries.remove(str(obj/"osfmk/DEVELOPMENT/arm_vm_init.o"))
if gx in pagani_gx.LARGE_RAM: entries.remove(str(obj/"osfmk/DEVELOPMENT/zalloc.o"))
if gx in pagani_gx.SYSTEM_METAL:
    entries.remove(str(obj/"iokit/DEVELOPMENT/MiniIOMobileFramebuffer.cpo"))
for old in ("bsd/DEVELOPMENT/drivers.o","bsd/DEVELOPMENT/board.o","bsd/DEVELOPMENT/thermal.o","iokit/DEVELOPMENT/BoardGPU.cpo"):
    entries.remove(str(obj/old))
entries += [str(p) for p in sorted(out.glob("*.o"))]
listing=out/"integrated.filelist"
listing.write_text("\n".join(entries)+"\n")
cmd=shlex.split((obj/".LDFLAGS").read_text().rstrip("\0\n"))
assert cmd[0]=="xnu-clang++" and cmd[-1]=="-lcc_kext"
cmd[0]=str(base/"deps/host/bin/xnu-clang++")
target=out/"xnu-pagani-a830.unstripped"
cmd=cmd[:-1]+["-filelist",str(listing),"lastkerneldataconst.o","lastkernelconstructor.o",
              "nonlto.o","version.o","-o",str(target),cmd[-1]]
cmd+=shlex.split((obj/"mach.development.bcm2837.link/mach.development.bcm2837.linkarchives").read_text())
r=subprocess.run(cmd,cwd=obj,env=dict(os.environ,XNU_CLANG_DIR="/usr/lib/llvm-21/bin"),
                 stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
(report/"integrated-link.log").write_text(r.stdout)
print(r.stdout[-1500:])
r.check_returncode()
names=subprocess.check_output(["llvm-nm","-j",target],text=True).splitlines()
for sym in ("_pagani_adreno_init","_adreno8_init","_AnnibaleGPUStart","__Z18MiniIOSurfaceDrawnP13MiniIOSurfacey"):
    assert names.count(sym)==1,sym
if touch:
    for sym in ("_pagani_touch_init","_hakios_touch_post","_s3910_start","_s3910_poll"):
        assert names.count(sym)==1,sym
if gauge:
    for sym in ("_pagani_gauge_init","_hakios_battery_report","_pagani_gauge_read"):
        assert names.count(sym)==1,sym
shutil.copy2(target,report/target.name)
def strip(src, dest):
    subprocess.run([base/"deps/host/bin/strip","-S","-o",dest,src],check=True)
strip(obj/"mach.development.bcm2837.unstripped",out/"control")
assert (out/"control").read_bytes()==(obj/"mach.development.bcm2837").read_bytes()
kernel=report/"xnu-pagani-a830.kernel"
strip(target,kernel)
assert not subprocess.check_output(["llvm-nm","-u",kernel],text=True).strip()
summary=dict(file=target.name,sha256=hashlib.sha256(target.read_bytes()).hexdigest(),
             bytes=target.stat().st_size,translation_units=len(results),gpu_power_up=False,
             kernel_sha256=hashlib.sha256(kernel.read_bytes()).hexdigest())
if keys: summary.update(keys=True,cx_probe=True,max_stage=3)
if gmu: summary.update(gmu_probe=True,max_stage=8)
if hfi:
    if names.count("_pkx_stop_gmu")!=1 or names.count("_loader_return")!=1:
        raise RuntimeError("Expected one GMU reset hook and one loader return path")
    summary.update(hfi_probe=True,max_stage=13)
if gx:
    summary.update(gx_profile=gx,max_stage=pagani_gx.PROFILES[gx][0],
                   gpu_power_up=pagani_gx.PROFILES[gx][0]>=15,requires_cold_reset=True)
(report/"integrated.json").write_text(json.dumps(summary,indent=2)+"\n")
print(summary)
