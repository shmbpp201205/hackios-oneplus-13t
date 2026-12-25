"""Run the real presentation wait loop with replayed AA594 line and busy reads."""
from pathlib import Path
import subprocess
import tempfile
import os

here=Path(__file__).resolve().parent
code=(here/"pagani_scan.inc").read_text()
start=code.index("static void pkx_quiet_start()")
loop=code[start:code.index("\n}",start)+2]
# The host uses a virtual monotonic clock. The only instruction replaced is
# the architecture-specific pause in the bounded precision wait.
assert loop.count('__asm__ volatile("yield");')==1
loop=loop.replace('__asm__ volatile("yield");',"(void)0;")
header=r'''
#include <cassert>
#include <cstdio>
#include "pagani_gap.h"
#define PKX_LINE_RESAMPLE 1
#define PKX_FIRST_WINDOW 1
#define PKX_NARROW 1
#define PKX_EARLY_WINDOW 1
#define PKX_WAKE_LEAD 1
#define PKX_RETRY_WINDOW 1
static uint64_t t,pkx_admission_us,pkx_sync_us;
static unsigned pkx_hz=120,pkx_recheck,pkx_bad_line,pkx_timed_out,pkx_max_sync;
static unsigned pkx_in_gap,pkx_no_gap,pkx_valid_reread,pkx_reread,pkx_latest_entry;
static pkx_gap pkx_window;
enum Scenario {NORMAL, GLITCH, REPEATED, LATE, CHANGED, BUSY, BUSY_THEN_BAD};
static Scenario scenario;
static unsigned n,reads,phase;
static uint64_t mach_absolute_time() { return t++; }
static uint64_t micros(uint64_t x) { return x; }
static void IOSleep(unsigned ms) { t+=ms*1000; }
enum {NSEC_PER_USEC=1000};
static void delay_for_interval(unsigned us,unsigned unit) { assert(unit==1000); t+=us; }
static unsigned pos() {
    return (phase+unsigned(((t-1)*PKX_CYCLE+4153)/8307))%PKX_CYCLE;
}
struct Interface {
    unsigned operator[](unsigned i) const {
        if(i==0x2b4/4) return 0x80000001u;
        if(i==0x288/4) return scenario==CHANGED && n ? 0u : 1u<<20;
        assert(i==0x298/4);
        ++n;
        if((n==1 && scenario!=NORMAL) || scenario==REPEATED ||
                (n>2 && scenario==BUSY_THEN_BAD)) return n==1 ? 65535u : 0u;
        if(scenario==LATE) t+=16800;
        return PKX_FIRST+(pos()+pkx_window.start)%PKX_CYCLE;
    }
} pkx_intf;
struct DSI {
    explicit operator bool() const { return true; }
    unsigned operator[](unsigned i) const {
        assert(i==2);
        ++reads;
        return (scenario==BUSY || scenario==BUSY_THEN_BAD || pos()>=pkx_window.span) ? 4u : 0u;
    }
} pkx_dsi;
'''
main=r'''
static void run(Scenario s,unsigned p) {
    scenario=s;
    phase=p;
    t=1; n=reads=0;
    pkx_in_gap=pkx_no_gap=pkx_valid_reread=pkx_reread=pkx_latest_entry=0;
    pkx_sync_us=pkx_timed_out=pkx_max_sync=pkx_recheck=pkx_bad_line=0;
    pkx_window.start=2037;
    pkx_window.span=680;
    pkx_quiet_start();
    assert(n==reads && n<=11);
    assert(pkx_reread==(s!=NORMAL && s!=CHANGED));
    assert(pkx_valid_reread==(s==GLITCH || s==BUSY || s==BUSY_THEN_BAD));
    if(s==NORMAL || s==GLITCH) {
        assert(pkx_in_gap==1 && !pkx_no_gap && !pkx_timed_out && !pkx_bad_line);
        assert(pkx_admission_us && pkx_latest_entry<=64 && t<=16804);
    } else {
        assert(!pkx_in_gap && pkx_no_gap==1 && pkx_timed_out==1 && !pkx_admission_us);
        if(s==CHANGED) assert(n==1);
        if(s==REPEATED || s==LATE) assert(n==2);
    }
}
int main() {
    for(unsigned i=0;i<PKX_CYCLE;i++) {
        run(NORMAL,i);
        run(GLITCH,i);
        run(REPEATED,i);
        run(LATE,i);
        run(CHANGED,i);
        run(BUSY,i);
        run(BUSY_THEN_BAD,i);
    }
    pkx_hz=60; n=reads=0;
    pkx_quiet_start();
    assert(n==0 && reads==0 && !pkx_admission_us);
    puts("PASS 19250 full presenter replays, single retry, fresh DSI pair, deadline and mode checks");
}
'''
with tempfile.TemporaryDirectory() as work:
    binary=Path(work)/"scan"
    subprocess.run([os.getenv("CXX","c++"),"-std=c++17","-Wall","-Wextra","-Werror","-O2",
                    "-I",str(here),"-x","c++","-","-o",str(binary)],
                   input=(header+loop+main).encode(),check=True)
    subprocess.run([binary],check=True)
