"""Exercise the actual loader's supervision condition with a simulated timer."""
from pathlib import Path
import tempfile
import subprocess

src = Path(__file__).resolve().parents[1]/"upstream/hakios-xnu-kernel/arch/arm64/boot/src"
other = (src/"othercore.c").read_text()
watch = (src/"watchdog.c").read_text()
start = (src/"othercore_start.c").read_text()
assert "seconds_since(started) >= 325" in start and "seconds_since(last_beat_at) >= 35" in start
assert "seconds_since(started) <= budget" in start and "budget != 300" in start
assert "if (live->heartbeat != last_beat)" in start and "pagani_last_progress=last_beat_at" in start
assert "budget != 30 || seconds_since(started) >= 55" in start
for duration in (30,95,300):
    assert (f"budget != {duration} || seconds_since(started) >= {duration+25} || !live || !wdt_armed ||\n"
            "\t\t    seconds_since(last_beat_at) >= 35 || block_shared.answer.failed || block_writes) {") in start
test = """
#include <stdint.h>
#include <assert.h>
#include <stdio.h>
#define HAKIOS_PAGANI_ENDURANCE
#define HAKIOS_PAGANI_ONLY
#define HAKIOS_PAGANI_DSU_TEST
#define HAKIOS_PAGANI_LIVE
#define CNTFRQ_EL0 19200000ull
#define CNTVCT_EL0 now_ticks
#define READ_SYSREG(r) (r)
#define smc_call(...) (++count)
static uint64_t now_ticks,count;
static int wdt_armed=1;
""" + other[other.index("#define HOST_SILENCE_SECONDS"):other.index("\n#endif",other.index("static int pagani_recent_progress"))+7] + \
"\n" + watch[watch.index("static void\nwdt_pet(void)"):watch.index("/* Change the time to the bite")] + """
int main(void) {
    host_last_cmd=0;
    for (unsigned i=5;i<=300;i+=5) {
        now_ticks=i*CNTFRQ_EL0;
        wdt_pet();
    }
    assert(count==35);
    count=0;
    for (unsigned i=5;i<=300;i+=5) {
        now_ticks=i*CNTFRQ_EL0;
        if (!(i%10)) pagani_last_progress=now_ticks;
        wdt_pet();
    }
    assert(count==60);
    assert(!pagani_recent_progress(now_ticks+25*CNTFRQ_EL0,CNTFRQ_EL0));
    assert(!pagani_recent_progress(now_ticks-1,CNTFRQ_EL0));
    assert(!pagani_recent_progress(now_ticks,0));
    wdt_armed=0;wdt_pet();assert(count==60);
    wdt_armed=1;pagani_last_progress=0;wdt_pet();assert(count==60);
    puts("PASS: original last service at 175s, active guest through 300s, stale progress cutoff at 25s, inactive after return");
}
"""
with tempfile.TemporaryDirectory() as d:
    program=Path(d)/"check"
    subprocess.run(["cc","-std=c11","-O2","-Werror","-Wall","-Wextra","-x","c","-","-o",program],
                   input=test,text=True,check=True)
    subprocess.run([program],check=True)
