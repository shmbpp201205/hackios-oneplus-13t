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
    subprocess.run(["cc","-O2","-DHAKIOS_PAGANI_HOME","-DHAKIOS_PAGANI_TEXTURE","-DHAKIOS_PAGANI_PACE",
                    "-DHAKIOS_PAGANI_BLUR","-DHAKIOS_PAGANI_WALL","-x","c","-","-o",binary],
                   input=(header+code+runner).encode(),check=True)
    panel=(b"PKX-PERF lines lo=24 hi=2704 reset=96\n"
           b"PKX-PERF scan us=801875 f=96 m=95 t=0 mode=18003a b=499/706 r=95 q=2 hz=120\n"
           b"PKX-PERF scan_end us=299986943 f=36124 m=36123 t=0 hz=120\n")
    wallpaper=b"PKX-WALL metal MercuryPosterExtension hw=1 pid=221\n"*17
    moving=b"PKX-WALL move i=1 n=320 ok=312 drop=0 soft=320,320,320 flat=0,0,0\n"*2
    logged=subprocess.run([binary],input=b"PKX JOURNAL BEGIN\n"+panel+actual+effects+cards+wallpaper+moving+noisy+
                          b"PKX JOURNAL END\n",check=True,capture_output=True).stdout
    for line in cards.splitlines()+panel.splitlines()+[b"35 checks, 0 failed",b"A830 reset retained=1",
                    b"backboardd pid=36 main-queue 270",b"SpringBoard pid=32 main-queue 270"]:
        assert line in logged,line
    assert logged.count(b"PKX-WALL move ")==2 and len(logged)+logged.count(b"\n")<13500
    print("PASS physical display, poster and motion log under pressure")
    # Exercise both per-category budgets with two sets of six gestures.
    # Test that the second window cannot displace the first or shutdown.
    timings=(b"PKX-WALL late sw=6 got=6 f=298 same=0 n=122 us=2134567 p95=41 max=67211 g=12345 m=342 v=298 t=630\n"
             b"PKX-WALL pages sw=6 got=6 f=302 same=0 lag=101533 n=6120 busy=0 cross=1 rise=1 race=0\n")
    bars=b"".join(f"PKX-FX {name} n=302 g=6 m=6 d=239 b=0 w=0 f=0 j=0 rep=0 lo=104 hi=104 dt=4 r=12 s=198\n".encode()
                  for name in ("dock","later"))
    bars+=b"PKX-FX start t=26144 up=81146 n=682 first=67464 last=95948 seen=fffffffffff2 good=fffffff80000 dark=ffff2\n"
    bars+=b"PKX-FX load n=163 lo=160 hi=443 avg=333 min=617 max=633\n"
    padding=b"PKX-WALL cost "+b"z"*95+b"\n"
    payload=(b"PKX JOURNAL BEGIN\n"+panel+actual+cards+padding*8+timings+
        (b"PKX-FX api "+b"y"*85+b"\n")*6+bars+noisy+b"PKX JOURNAL END\n")
    logged=subprocess.run([binary],input=payload,check=True,capture_output=True).stdout
    for line in timings.splitlines()+bars.splitlines()+[b"35 checks, 0 failed",b"A830 reset retained=1"]:
        assert line in logged,line
    print("PASS two complete Home gesture reports, temperature and pre-swipe wallpaper under pressure")
    # Reuse only the low-bandwidth counters from the previous driver,
    # not the mock session's stale UI or device-specific state.
    reference=root/"private/ios27-24B119/build/dsu-gx-unique/20261221-144139/verified.txt"
    if reference.is_file():
        records=[s for s in reference.read_bytes().splitlines() if s.startswith(b"PKX-") and
                 not s.startswith((b"PKX-FX t=",b"PKX-FX cc "))]
        nav=[f"PKX-FX back i={i} n=300 lost=0 bad=0 ok=300 flat=0 bg=240 disk=249 ink=24 lo=248 hi=251 at=102,496 sz=26,46".encode()
             for i in (1,2)]
        measured=b"\n".join(nav+records)+b"\n"
        payload=(b"PKX JOURNAL BEGIN\n"+measured+actual+noisy+b"PKX JOURNAL END\n")
        logged=subprocess.run([binary],input=payload,check=True,capture_output=True).stdout
        for line in nav+records+[b"35 checks, 0 failed",b"A830 reset retained=1"]:
            assert line in logged,line
        print("PASS paired UIKit bar samples and complete measured motion journal with UI and fault noise")
        ring=[f"PKX-FX ring {i},237,0,0,237,237,242,245,18,245,245,45,474,33,56 f5f5f5f5f5f5f5f5ffececf2f2f2f2f2".encode()
              for i in (1,2)]
        extra=[b"PKX-FX lift us=245678,101234,55123,63120,41000,32547,50121",
               b"PKX-WALL guard n=32 c=1950 a=28 t=1972"]
        measured=b"\n".join(ring+records+extra)+b"\n"
        payload=b"PKX JOURNAL BEGIN\n"+measured+actual+noisy+b"PKX JOURNAL END\n"
        logged=subprocess.run([binary],input=payload,check=True,capture_output=True).stdout
        for line in ring+records+extra+[b"35 checks, 0 failed",b"A830 reset retained=1"]:
            assert line in logged,line
        assert len(logged)+logged.count(b"\n")<13500
        print("PASS button profile, seven release intervals and copy maxima in a shared motion journal")
        rim=[line.replace(b"FX ring",b"FX rim")+b"ceffddfe" for line in ring]
        native=[line for line in records if not line.startswith((b"PKX-WALL asset ",
                                                                b"PKX-WALL metal MercuryPosterExtension "))]
        trial=rim+native+[extra[0],b"PKX-WALL lead n=64 c=1970 a=178 t=1972 p=64"]
        payload=b"PKX JOURNAL BEGIN\n"+b"\n".join(trial)+b"\n"+actual+noisy+b"PKX JOURNAL END\n"
        logged=subprocess.run([binary],input=payload,check=True,capture_output=True).stdout
        for line in trial+[b"35 checks, 0 failed",b"A830 reset retained=1"]:
            assert line in logged,line
        assert len(logged)+logged.count(b"\n")<13500
        print("PASS native wall, highlight, lift, phase, thermal and shutdown reports under pressure")
        cpu=[f"PKX-FX cpu i={i} s=35,605226,165213 p=120,150976,54342 f=400,4672248,168321".encode()
             for i in range(3)]
        cc=[line for line in reference.read_bytes().splitlines() if line.startswith(b"PKX-FX cc ")]
        assert len(cc)==1
        trace=cpu+cc+[s.replace(b"PKX-FX lift ",b"PKX-WALL lift ") for s in trial
                      if not s.startswith((b"PKX-FX rim ",b"PKX-FX held=",b"PKX-WALL cost "))]
        trace=[s for s in trace if not s.startswith(b"PKX-WALL wake ")]
        trace=[s.replace(b"PKX-FX cross ",b"PKX-CHART cross ") for s in trace]
        trace=[s.replace(b"PKX-FX load ",b"PKX-WALL load ") for s in trace]
        trace.append(b"PKX-WALL wake bad=0 again=2 out=0 max=12000 rr=5400 rv=5400")
        trace.append(b"PKX-FX const l=1000000 h=99001 c=1099001 b=780000000 f=0 n=18900000 s=18790000 v=7740000 p=7220000")
        payload=b"PKX JOURNAL BEGIN\n"+b"\n".join(trace)+b"\n"+actual+noisy+b"PKX JOURNAL END\n"
        logged=subprocess.run([binary],input=payload,check=True,capture_output=True).stdout
        for line in trace+[b"35 checks, 0 failed",b"A830 reset retained=1"]:
            assert line in logged,line
        assert len(logged)+logged.count(b"\n")<13500
        print("PASS Metal timing windows, copies, lift and original driver diagnostics under pressure")
        waits=b"PKX-PERF waits a=109,109,1830,11121,3200 b=128,128,567,4457,3105"
        split=[s for s in trace if not s.startswith(b"PKX-PERF coast ")]
        split.append(waits)
        payload=b"PKX JOURNAL BEGIN\n"+b"\n".join(split)+b"\n"+actual+noisy+b"PKX JOURNAL END\n"
        logged=subprocess.run([binary],input=payload,check=True,capture_output=True).stdout
        for line in split+[b"35 checks, 0 failed",b"A830 reset retained=1"]:
            assert line in logged,line
        assert len(logged)+logged.count(b"\n")<13500
        print("PASS display wait decomposition and direct binding counters under log pressure")
        packets=[s for s in split if not s.startswith(b"PKX-PERF peak ")]
        packets.append(b"PKX-PERF chip a=121,10499,42132,114 b=172,8021,34000,30")
        payload=b"PKX JOURNAL BEGIN\n"+b"\n".join(packets)+b"\n"+actual+noisy+b"PKX JOURNAL END\n"
        logged=subprocess.run([binary],input=payload,check=True,capture_output=True).stdout
        for line in packets+[b"35 checks, 0 failed",b"A830 reset retained=1"]:
            assert line in logged,line
        assert len(logged)+logged.count(b"\n")<13500
        print("PASS matched hardware execution counters and presenter wait records under pressure")
        windows=b"PKX-FX slices a=1044,10355,10176,1805,27009,51,0 b=1024,11998,13976,2152,28297,53,0"
        compact=[s for s in packets if not s.startswith((b"PKX-FX dock ",b"PKX-FX later "))]
        assert len(compact)==len(packets)-2
        for name in (b"dock",b"later"):
            compact.append(b"PKX-FX "+name+b" 699,6,6,523,1,1,0,0,0,123,127,8,119,132")
        payload=b"PKX JOURNAL BEGIN\n"+b"\n".join([windows]+compact)+b"\n"+actual+noisy+b"PKX JOURNAL END\n"
        logged=subprocess.run([binary],input=payload,check=True,capture_output=True).stdout
        for line in [windows]+compact+[b"35 checks, 0 failed",b"A830 reset retained=1"]:
            assert line in logged,line
        assert len(logged)+logged.count(b"\n")<13500
        print("PASS two split texture windows, exact hardware timing and return under log pressure")
        tx=b"PKX-FX tx 96,201,0 512,532010,1475,1700,12,0 512,488790,1300,1600,3,0 2,12232,12612511,1702,43,0"
        lab=[windows]+[s for s in compact if not s.startswith(b"PKX-FX cc ")]+[tx]
        payload=b"PKX JOURNAL BEGIN\n"+b"\n".join(lab)+b"\n"+actual+noisy+b"PKX JOURNAL END\n"
        logged=subprocess.run([binary],input=payload,check=True,capture_output=True).stdout
        for line in lab+[b"35 checks, 0 failed",b"A830 reset retained=1"]:
            assert line in logged,line
        assert len(logged)+logged.count(b"\n")<13500
        print("PASS adaptive transfer, motion, real GPU timings and two backdrop cards under pressure")
    live=root/"private/ios27-24B119/build/dsu-gx-morning/20261221-161333/verified.txt"
    if live.is_file():
        source=[s for s in live.read_bytes().splitlines() if s.startswith(b"PKX-")]
        source.extend([s for s in features.splitlines() if s.startswith(
            (b"PKX-PERF drag ",b"PKX-PERF release ",b"PKX-PERF presses="))])
        source.append(b"PKX-PERF touchwait n=1555 sync=1555 lock=3150 done=2451 cache=2200")
        source.append(b"PKX-PERF finger n=512 mean=20111 peak=174553 over=202")
        source.append(b"PKX-FX slices a=1044,10355,10176,1805,27009,51,0 b=1024,11998,13976,2152,28297,53,0")
        payload=b"PKX JOURNAL BEGIN\n"+b"\n".join(source)+b"\n"+actual+noisy+b"PKX JOURNAL END\n"
        logged=subprocess.run([binary],input=payload,check=True,capture_output=True).stdout
        for line in source+[b"35 checks, 0 failed",b"A830 reset retained=1"]:
            assert line in logged,line
        assert len(logged)+logged.count(b"\n")<13500
        print("PASS interactive Home retains native physical timing and both poster observations")
    # Include both actual interactive workloads. The offline replay uses
    # CRLF too, since the loader charges output budgets per retained byte.
    drift=root/"private/ios27-24B119/build/dsu-gx-glacier"
    for path in sorted(drift.glob("*/verified.txt")):
        tagged=[s for s in path.read_bytes().splitlines() if s.startswith(b"PKX-")]
        if not any(s.startswith(b"PKX-WALL pages ") for s in tagged): continue
        if path.parent.name=="20261221-194018":
            old=[s for s in tagged if s.startswith(b"PKX-FX ")]
            # Reconstruct the budget with a synthetic zero crossing.
            # Never write this string back to the real device trial.
            sentinel=b"PKX-FX cross a=0 b=0 w=0 d=0"
            old.append(sentinel)
            payload=b"PKX JOURNAL BEGIN\n"+b"\n".join(old)+b"\nPKX JOURNAL END\n"
            replay=subprocess.run([binary],input=payload,check=True,capture_output=True).stdout
            assert all(s in replay for s in old[:-1]) and sentinel not in replay
            assert sum(len(s)+3 for s in old)>980
            print("PASS reproduces FX pool exhaustion at the original byte cost")
        keep=[s.replace(b"PKX-PERF finger ",b"PKX-BAND finger ")
               .replace(b"PKX-FX cross ",b"PKX-BAND cross ") for s in tagged
               if not s.startswith((b"PKX-FX dock n=0 ",b"PKX-FX later n=0 ",b"PKX-FX load n=0 "))]
        if not any(s.startswith(b"PKX-BAND cross ") for s in keep):
            keep.append(b"PKX-BAND cross a=177117 b=281904 w=27 d=0")
        keep.extend([b"PKX-BAND test warm=96 skip=419 stop=0",
            b"PKX-BAND copy method=0 n=512 us=546240 upper=1325 peak=2099 slow=1 cross=0",
            b"PKX-BAND copy method=1 n=512 us=514089 upper=1200 peak=1600 slow=1 cross=0",
            b"PKX-BAND chosen how=2 n=10459 us=11123055 peak=2073 slow=23 stop=2",
            b"PKX-BAND touchpeak n=1300 worst=143195 q=12030 setup=119 wait=22123 window=5300 copy=1111"])
        for newline in (b"\n",b"\r\n"):
            payload=b"PKX JOURNAL BEGIN\n"+newline.join(keep)+newline+actual+noisy+b"PKX JOURNAL END\n"
            logged=subprocess.run([binary],input=payload,check=True,capture_output=True).stdout
            for line in keep+[b"35 checks, 0 failed",b"A830 reset retained=1"]:
                assert line in logged,line
            assert len(logged)+logged.count(b"\n")<13500
        print("PASS interactive transfer statistics with separate gesture and copy records",path.parent.name)
    subprocess.run(["cc","-O2","-DHAKIOS_PAGANI_HOME","-DHAKIOS_PAGANI_TEXTURE","-DHAKIOS_PAGANI_PACE",
                    "-DHAKIOS_PAGANI_BLUR","-DHAKIOS_PAGANI_WALL","-DHAKIOS_PAGANI_GRID","-x","c","-","-o",binary],
                   input=(header+code+runner).encode(),check=True)
    burst=(b"PKX-PERF rush 0 340,5798952,74923,21,4,0\n"
           b"PKX-PERF rush 1 287,4003910,50348,3,1,0\n"
           b"PKX-WALL turns 32,32,32,0,879373,879373,657133,20328907,17\n"
           b"PKX-WALL icon 1,2918,988,437,0,307997,0,1,1,1\n"
           b"PKX-FX grid 224995 14,12,0,1,1 LFECDGHMIAJKAB .............. .............. CCCCCCCCC.CC.C\n"
           b"PKX-FX tx 96,0,0 512,486553,1200,1492,0,0 512,465556,1150,1319,0,0 2,3462,3025261,1975,2,2\n"
           b"PKX-EXIT SpringBoard signal=9 ns=15 code=0x2\n")
    extra=(b"PKX-FX warning 1,1 "+b"w"*92+b"\n")*30
    for nl in (b"\n",b"\r\n"):
        payload=b"PKX JOURNAL BEGIN\n"+(extra+burst+actual+noisy).replace(b"\n",nl)+b"PKX JOURNAL END\n"
        checked=subprocess.run([binary],input=payload,check=True,capture_output=True).stdout
        assert all(line in checked for line in burst.splitlines())
        assert 1<=checked.count(b"PKX-FX warning ")<=4 and b"35 checks, 0 failed" in checked
        assert len(checked)+checked.count(b"\n")<13500
    print("PASS icon service log flood retains interruption, exit and display records")
    subprocess.run(["cc","-O2","-DHAKIOS_PAGANI_HOME","-DHAKIOS_PAGANI_TEXTURE","-DHAKIOS_PAGANI_PACE",
                    "-DHAKIOS_PAGANI_BLUR","-DHAKIOS_PAGANI_WALL","-DHAKIOS_PAGANI_GRID",
                    "-DHAKIOS_PAGANI_ART","-x","c","-","-o",binary],input=(header+code+runner).encode(),check=True)
    studio=(b"PKX-ART tiles 0 113222 "+b"d"*84+b"\n"
            b"PKX-ART warm 2950123,340501,1,26,1\n"
            b"PKX-ART load 489 225505\nPKX-ART active 489 1 226129\n"
            b"PKX-ART exit 1,65,-1,9,1,0x4\n"
            b"PKX-ART fault 65,11,123456789,987654321,abcd0000\n"
            b"PKX-ART stack 0"+b",123456789"*7+b"\n"
            b"PKX-ART stack 7"+b",987654321"*7+b"\n"
            b"PKX-ART image 1,111111111\nPKX-ART image 2,222222222\n")
    for nl in (b"\n",b"\r\n"):
        payload=b"PKX JOURNAL BEGIN\n"+(extra+burst+studio+actual+noisy).replace(b"\n",nl)+b"PKX JOURNAL END\n"
        checked=subprocess.run([binary],input=payload,check=True,capture_output=True).stdout
        assert all(line in checked for line in (burst+studio).splitlines())
        for required in (b"35 checks, 0 failed",b"A830 reset retained=1"):
            assert required in checked,required
        assert len(checked)+checked.count(b"\n")<13500
    print("PASS stock source, Settings activation and exit evidence survive log pressure")
    subprocess.run(["cc","-O2","-DHAKIOS_PAGANI_HOME","-DHAKIOS_PAGANI_TEXTURE","-DHAKIOS_PAGANI_PACE",
                    "-DHAKIOS_PAGANI_BLUR","-DHAKIOS_PAGANI_WALL","-DHAKIOS_PAGANI_GRID",
                    "-DHAKIOS_PAGANI_ART","-DHAKIOS_PAGANI_BACKING","-x","c","-","-o",binary],
                   input=(header+code+runner).encode(),check=True)
    perf=(b"PKX-ART cuts "+b"Aq"*26+b"\n"
          b"PKX-ART frames 0 25,160,3222222,31000,50001,8,1\n"
          b"PKX-ART frames 1 25,893,15555777,34000,92001,95,4\n"
          b"PKX-ART final 267833 "+b"Q"*30+b"\n"
          b"PKX-FX work vm 4096,5120,4100,4300,4233\n")
    memory=b"PKX-FX work bo 36,1024,949,114\n"
    for nl in (b"\n",b"\r\n"):
        payload=b"PKX JOURNAL BEGIN\n"+(memory*99+burst+perf+studio+actual+noisy).replace(b"\n",nl)+b"PKX JOURNAL END\n"
        checked=subprocess.run([binary],input=payload,check=True,capture_output=True).stdout
        assert 5<=checked.count(b"PKX-FX work bo ")<=9
        for line in (burst+perf+studio).splitlines()+[b"35 checks, 0 failed",b"A830 reset retained=1"]:
            assert line in checked,line
        assert len(checked)+checked.count(b"\n")<13500
    print("PASS BO milestones preserve animation, UI exit, grid and reset records")
