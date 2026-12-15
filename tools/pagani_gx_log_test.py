"""Exercise the actual ARM loader filter on a host with an overfull kernel log."""
from pathlib import Path
import subprocess
import tempfile


root=Path(__file__).resolve().parents[1]
src=(root/"upstream/hakios-xnu-kernel/arch/arm64/boot/src/logstore.c").read_text()
code=src[src.index("static int\nline_has"):src.index("static void\nwrite_logs")]
code+=src[src.index("static void\nwrite_logs"):src.index("\n#else\n\tefi_block_io *bio = find_log_partition();")]
code+="\n#endif\n}\n"
header=r'''
#include <stdint.h>
#include <string.h>
#include <stdio.h>
#include <stdlib.h>
#define HAKIOS_PAGANI_ONLY
#define HAKIOS_PAGANI_DSU_TEST
#define HAKIOS_PAGANI_ENDURANCE
#define HAKIOS_PAGANI_AUDIO
#define HAKIOS_PAGANI_GX_CLIENTS
#define str_len strlen
#define compose_logs(a,b) ((void)0)
/* In this loader %d consumes a uint64_t. Host libc uses %lu for it. */
#define put_char putchar
struct sink { int output_string; } con={1};
struct table { struct sink *con_out; } st={&con}, *ST=&st;
'''
runner=r'''
int main(void) {
    static char log[2<<20];
    size_t n=fread(log,1,sizeof(log),stdin);
    if(!feof(stdin)) return 2;
    write_logs(log,n);
}
'''
raw=(root/"private/ios27-24B119/build/dsu-gx-draw/20261215-173644/verified.txt").read_bytes()
sample=raw.split(b"== PAGANI XNU LOG ==")[1].split(b"pagani: filtered log")[0].replace(b"\r",b"")
noisy=b"pagani: A830 present frame=828 layer=0 sid=62 fence=370 sample=477\n"*4000
noisy+=b"PAGANI-APP SpringBoard pid=32 main-queue 55\n"*400
noisy+=b"pagani: gauge pass=45 soc=92 mv=4402 ma=-418 temp_centi=3300\n"*200
fault=(b"hakios: crash SpringBoard[32] signal 6 pc 12 lr 13 sp 14 far 0 esr 0 slide 15\n"+
       b"".join(f"hakios:   frame {i}: 19009020{i:02x}\n".encode() for i in range(24))+
       b"hakios:   frame image 100001000 /hakios/lib/HakiosMetal.bundle/HakiosMetal\n")
noisy+=fault*52
tail=(b"pagani: A830 draw pid=179 pass=2 pixels=512 covered=152 wrong=0\n"
      b"pagani: A830 draw pid=179 exit=0\npagani: A830 final HFI interrupts=32\n"
      b"pagani: A830 GMU translation off=1\npagani: A830 reset retained=1 cb0=1 cb3=1 xfer=4 lost=0\n")
with tempfile.TemporaryDirectory() as tmp:
    binary=Path(tmp)/"test"
    code=code.replace("print(", "printf(").replace("%d","%lu")
    subprocess.run(["cc","-O2","-x","c","-","-o",binary],input=(header+code+runner).encode(),check=True)
    out=subprocess.run([binary],input=sample+noisy+tail,check=True,capture_output=True).stdout
    result=out.partition(b"== PAGANI XNU LOG ==\n")[2].partition(b"pagani: filtered log")[0]
    size=len(result)+result.count(b"\n")
    assert 0<size<13500 and tail in result and result.count(b"present frame=")<60
    assert result.count(b"hakios:   frame 23:")==1
    assert result.count(b"frame image 100001000")==1
    assert b"UI crashes SpringBoard=52 backboardd=0 Setup=0" in result
    for marker in [b"35 checks, 0 failed", b"stage0dsu: PKX110 24B119 overlay",
                   b"step=23 passed", b"AnnibaleGPU registered", b"device class=AnnibaleMetalDevice",
                   b"Metal pkx_draw client=1 backend=Adreno (TM) 830 ready=1"]:
        assert marker in result,marker
    merged=b"pagani: A830 draw pid=179 exit=0\n"
    replay=merged+noisy+b"\nPKX JOURNAL BEGIN\n"+tail+fault+b"PKX JOURNAL END\n"+merged
    kept=subprocess.run([binary],input=replay,check=True,capture_output=True).stdout
    assert b"GPU journal complete bytes=" in kept and kept.count(merged)==1
    assert b"UI crashes SpringBoard=1 backboardd=0 Setup=0" in kept and tail in kept
    assert kept.count(b"hakios:   frame 23:")==1
    for data in (replay.replace(b"PKX JOURNAL BEGIN",b"PKX JOURNAL FULL"),
                 replay.replace(b"PKX JOURNAL END",b"x"),
                 replay+b"PKX JOURNAL BEGIN\n"):
        assert b"GPU journal incomplete" in subprocess.run([binary],input=data,check=True,capture_output=True).stdout
    assert b"panic marker count=1" in subprocess.run([binary],input=b"panic(cpu 2 caller\n"+replay,
                                                        check=True,capture_output=True).stdout
    print("Replayed first draw trial plus 4600 records and 52 crashes, kept",size,"bytes including trace, readback and shutdown")
    subprocess.run(["cc","-O2","-DHAKIOS_PAGANI_HOME","-x","c","-","-o",binary],
                   input=(header+code+runner).encode(),check=True)
    sample=(root/"private/ios27-24B119/build/dsu-gx-native/20261215-191214/verified.txt").read_bytes()
    sample=sample.split(b"== PAGANI XNU LOG ==")[1].split(b"pagani: UI crashes")[0].replace(b"\r",b"")
    extra=(b"stage0dsu: HakiOS SETUP=0 disposable RAM seed present\n"
           b"PKX-EXIT backboardd pid=36 status=-1 signal=9 ns=20 code=0x1\n"
           b"PAGANI-HOME pid=298 t=180000 w=6 root=3 icons=16 dock=2 in=4 cover=0 glass=1 fx=2 limit=0\n"
           b"PAGANI-HID keys polls=30094 valid=1e armed=1e held=0 edges=0 errors=0\n"
           b"pagani: A830 display shown=2981 native=2799 lost=0 restore=4 first=31122444 last=271000000 sum=18991992 max=71103\n")
    payload=b"PKX JOURNAL BEGIN\n"+sample+noisy+extra+b"PKX JOURNAL END\n"
    logged=subprocess.run([binary],input=payload,check=True,capture_output=True).stdout
    for line in extra.splitlines()+[b"A830 step=23 passed",b"35 checks, 0 failed",b"A830 reset retained=1",
                                    b"UI total sb=2 bb=2 exits=1",b"A830 draw pid=180 exit=0",b"A830 ready for iOS"]:
        assert line in logged,line
    assert len(logged)+logged.count(b"\n")<13500
    print("PASS Home log includes restart, exit status, Home views, buttons and display totals")
    subprocess.run(["cc","-O2","-DHAKIOS_PAGANI_HOME","-DHAKIOS_PAGANI_TEXTURE","-x","c","-","-o",binary],
                   input=(header+code+runner).encode(),check=True)
    sample=(root/"private/ios27-24B119/build/dsu-gx-fresh/20261215-195353/verified.txt").read_bytes()
    sample=sample.split(b"== PAGANI XNU LOG ==")[1].split(b"pagani: UI crashes")[0].replace(b"\r",b"")
    tex=(b"pagani: A830 draw pid=162 texture commit sid=26\n"
         b"pagani: A830 write client=pkx_draw pid=162 fence=16 sid=26\n"
         b"pagani: A830 submit client=pkx_draw pid=162 fence=16 seq=7 ib=2 surface=1\n"
         b"pagani: A830 done client=pkx_draw pid=162 fence=16 irq=16\n"
         b"pagani: A830 draw pid=162 texture sid=26 pixels=2048 mixed=644 wrong=0 max=0 hash=0x8ad4af04\n")
    after=b"pagani: A830 draw pid=162 exit=0\n"
    sample=sample.replace(after,tex+after)
    modes=(b"PAGANI-UI mode try=0 class=1 args=3 types=BQ ready=1\n"
           b"PAGANI-UI request pid=32 flow=1 selected=0\n"
           b"PAGANI-UI request pid=32 flow=2 selected=2\n")
    payload=b"PKX JOURNAL BEGIN\n"+modes+sample+noisy+b"PKX JOURNAL END\n"
    logged=subprocess.run([binary],input=payload,check=True,capture_output=True).stdout
    for line in modes.splitlines()+tex.splitlines()+[after,b"step=23 passed",b"35 checks, 0 failed",
                b"A830 reset retained=1",b"A830 ready for iOS",b"UI total sb=1 bb=1 exits=0",
                b"backboardd pid=36 main-queue 270",b"SpringBoard pid=32 main-queue 270",
                b"pagani: A830 display shown=920",b"A830 final HFI interrupts=4184"]:
        assert line in logged,line
    assert logged.count(b"PAGANI-HOME ")==7
    assert len(logged)+logged.count(b"\n")<13500
    print("PASS texture journal retains all draws, UI mode requests, Home samples and exit")
    subprocess.run(["cc","-O2","-DHAKIOS_PAGANI_HOME","-DHAKIOS_PAGANI_TEXTURE","-DHAKIOS_PAGANI_PACE",
                    "-x","c","-","-o",binary],input=(header+code+runner).encode(),check=True)
    sample=(root/"private/ios27-24B119/build/dsu-gx-desktop/20261215-201412/verified.txt").read_bytes()
    sample=sample.split(b"== PAGANI XNU LOG ==")[1].split(b"pagani: UI crashes")[0].replace(b"\r",b"")
    import re
    end,=re.findall(rb"pagani: A830 draw pid=\d+ exit=0\n",sample)
    color=(b"pagani: A830 draw pid=162 color commit sid=26\n"
           b"pagani: A830 write client=pkx_draw pid=162 fence=3478 sid=26\n"
           b"pagani: A830 submit client=pkx_draw pid=162 fence=3478 seq=8 ib=3 surface=1\n"
           b"pagani: A830 done client=pkx_draw pid=162 fence=3478 irq=3604\n"
           b"pagani: A830 draw pid=162 color sid=26 pixels=2048 wrong=0 max=1 dark=50 light=236 over=205,248\n")
    features=(b"stage0dsu: PKX110 frame timing and color probes\n"
              b"stage0dsu: PKX110 offline UI test 24B119\n"
              b"PAGANI-UI PKX110 ram guest=1 check=0\n"
              b"PKX-PERF sec=100 min_free=20000 at=80 max_wire=194422 active=251345 tsens=518\n"
              b"PKX-PERF sec=275 min_free=20000 at=80 max_wire=194422 active=251345 tsens=518\n"
              b"PKX-PERF mhz=160 peak=525 changes=85 touch=43 limit=13 drain=3 errors=0\n"
              b"PKX-PERF presses=101 moving=98 first_sum=3100000 first_max=231124\n"
              b"PKX-PERF drag n=1555 us=27021789 p50=17 p95=28 max=156895 l25=215 l50=11 q=789 w=113 g=8123 c=856\n"
              b"PKX-PERF release n=1887 us=37012897 p50=18 p95=34 max=83125 l25=314 l50=23 q=32 w=11 g=7241 c=858\n"
              b"pagani: USB report pass=0 cable=0 status=2 ma=-470\n"
              b"pagani: USB report pass=1 cable=1 status=2 ma=-475\n"
              b"PAGANI-HID button n=1 id=2 down=1 accepted=1\n"
              b"PAGANI-HID button n=2 id=2 down=0 accepted=1\n")
    payload=b"PKX JOURNAL BEGIN\n"+sample.replace(end,color+end)+features+noisy+b"PKX JOURNAL END\n"
    logged=subprocess.run([binary],input=payload,check=True,capture_output=True).stdout
    for line in features.splitlines()+color.splitlines()+[end,b"35 checks, 0 failed",b"A830 ready for iOS",
            b"A830 reset retained=1",b"backboardd pid=36 main-queue 270",b"SpringBoard pid=32 main-queue 270"]:
        assert line in logged,line
    assert len(logged)+logged.count(b"\n")<13500
    print("PASS timing, color, power and physical keys against a replay with journal noise")
    subprocess.run(["cc","-O2","-DHAKIOS_PAGANI_HOME","-DHAKIOS_PAGANI_TEXTURE","-DHAKIOS_PAGANI_PACE",
                    "-DHAKIOS_PAGANI_BLUR","-x","c","-","-o",binary],input=(header+code+runner).encode(),check=True)
    actual=(root/"private/ios27-24B119/build/dsu-gx-glide/20261215-212240/verified.txt").read_bytes()
    actual=actual.split(b"== PAGANI XNU LOG ==")[1].split(b"pagani: UI total")[0].replace(b"\r",b"")
    cards=b"".join(f"PKX-CHART id={i} ms=100009 sw=405 sh=880 glass=1 reduce=0 contrast=0\n"
        f"PKX-CARD i={i} t=100000001 f=1650 seen=168 n=162 move=158 us=3610577 p=19,38 l=21,2 g=10123 q=17\n".encode()+
        b"".join(f"PKX-BAND i={i} r={j} s=255 a=230 b=255 w=126 m=241 x=0\n".encode() for j in range(4))
        for i in [1,2])
    effects=b"PKX-FX k=1 glass_background_sdf_minimal_lpf m=7f t=1216x2640/80/4 o=1216x2640/80/0\n"*6
    effects+=b"PKX-FX t=291 n=1235 d=240003 e=3642 f=238 l=132 p=9280,2190,240,275,380,215,180\n"*6
    logged=subprocess.run([binary],input=b"PKX JOURNAL BEGIN\n"+actual+effects+cards+noisy+
                          b"PKX JOURNAL END\n",check=True,capture_output=True).stdout
    assert logged.count(b"PKX-FX ")==12 and logged.count(b"PKX-BAND ")==8
    for line in cards.splitlines()+[b"PKX-PERF drag",b"PKX-PERF release",b"35 checks, 0 failed",
            b"draw pid=190 exit=0",b"A830 reset retained=1",b"backboardd pid=36 main-queue 270",
            b"SpringBoard pid=32 main-queue 270"]:
        assert line in logged,line
    assert logged.count(b"PAGANI-HOME ")==7 and len(logged)+logged.count(b"\n")<13500
    print("PASS two complete blur charts, timing, 12 diagnostics and all UI heartbeats under log pressure")
