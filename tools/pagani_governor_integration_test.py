"""Replay the patched HFI governor with fake clocks, temperatures and ACKs.

The fixture is the pinned upstream governor, without platform headers. The
executable tests the resulting function, including its original vote path.
"""
from pathlib import Path
import subprocess
import tempfile

from pagani_governor import patch_hfi, patch_roles, patch_submit
from pagani_gx import battery_guard
from pagani_cadence import transition


STUB = r'''
#include <assert.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#define MIN(a,b) ((a)<(b)?(a):(b))
#define MAX(a,b) ((a)>(b)?(a):(b))
static uint64_t clock_now, touch_at;
static bool startup, focal, perfctl, sensor_ok, drain_ok, ack_ok;
static int32_t temperature;
static int battery;
static unsigned sensor_reads, drains, sends, events;
static uint32_t last_msg[3];
static uint32_t adreno8_speed_asked, adreno8_gx_count;
static bool adreno8_hfi_tables_sent;
static uint64_t adreno8_retired_total;
static const uint32_t adreno8_gx_hz[] = {
    0,160000000,222000000,342000000,389000000,443000000,525000000,
    607000000,660000000,734000000,832000000,900000000,967000000,1050000000,1100000000
};
static const struct { uint32_t bus; } speed_rows[] = {
    {2},{2},{3},{4},{4},{4},{6},{6},{8},{10},{10},{11},{11},{11}
};
static const __typeof__(*speed_rows) *adreno8_speeds = speed_rows;
static uint64_t mach_absolute_time(void) { return clock_now; }
static void absolutetime_to_nanoseconds(uint64_t time, uint64_t *ns) { *ns=time; }
static uint64_t annibale_cpufreq_touched(void) { return touch_at; }
bool annibale_perfctl_gpu_interactive_active(uint64_t now) { assert(now==clock_now);return perfctl; }
bool pagani_gpu_start_active(uint64_t now) { assert(now==clock_now);return startup; }
bool annibale_gpu_focal_active(uint64_t now) { assert(now==clock_now);return focal; }
static bool annibale_gpu_temperature(int32_t *out) { ++sensor_reads;*out=temperature;return sensor_ok; }
int annibale_battery_temperature(void) { return battery; }
static bool adreno8_context_drained(const char *reason, unsigned limit) {
    assert(!strcmp(reason,"GPU speed") && limit==20000);
    ++drains;events=events*10+1;return drain_ok;
}
static bool adreno8_hfi_send(unsigned id, const uint32_t *msg, unsigned size, const char *reason) {
    assert(id==30 && size==3 && !strcmp(reason,"GPU speed") && events%10==1);
    assert(msg[0]==1 && msg[1]>=1 && msg[1]<=14 && msg[2]==speed_rows[msg[1]-1].bus);
    ++sends;events=events*10+2;memcpy(last_msg,msg,sizeof(last_msg));return ack_ok;
}
'''


TEST = r'''
static void reset(uint32_t speed) {
    clock_now=1000000000;
    touch_at=clock_now-1000000;
    adreno8_speed_asked=6;adreno8_gx_count=15;adreno8_hfi_tables_sent=true;
    adreno8_speed_floor=1;adreno8_touch_ms=300;
    adreno8_speed_now=speed;adreno8_speed_changes=0;adreno8_speed_limit=6;
    adreno8_speed_cool_ticks=0;adreno8_speed_ticked=clock_now-5000000;
    adreno8_speed_busy_seen=120;adreno8_retired_total=120;
    adreno8_speed_light_since=0;pkx_battery_limit=0;
    startup=focal=perfctl=false;sensor_ok=drain_ok=ack_ok=true;
    temperature=400;battery=30;sensor_reads=drains=sends=events=0;
    memset(last_msg,0,sizeof(last_msg));
}
int main(void) {
    /* All inherited PKX110 points can wake on touch without the 100 ms delay.
     * The ordinary sampler's time and busy origin must not be consumed. */
    for (uint32_t asked=2;asked<=14;asked++)
    for (uint32_t current=1;current<asked;current++) {
        reset(current);adreno8_speed_asked=asked;adreno8_speed_limit=asked;
        adreno8_speed_tick();
        assert(adreno8_speed_now==asked && drains==1 && sends==1 && events==12);
        assert(last_msg[1]==asked && adreno8_speed_changes==1);
        assert(adreno8_speed_ticked==clock_now-5000000 && adreno8_speed_busy_seen==120);
        adreno8_speed_tick();
        assert(drains==1 && sends==1); /* No per-submit repeat vote. */
    }
    reset(2);touch_at=0;adreno8_speed_tick();
    assert(adreno8_speed_now==2 && !sensor_reads && !sends);
    reset(2);touch_at=clock_now+1;adreno8_speed_tick();
    assert(adreno8_speed_now==2 && !sends);
    reset(2);touch_at=clock_now-300000000;adreno8_speed_tick();
    assert(adreno8_speed_now==2 && !sends);
    /* Existing foreground/compositor and perfctl hints retain their floor;
     * they cannot create a permanent maximum-frequency request. */
    for (unsigned hint=0;hint<2;hint++) {
        reset(2);touch_at=0;focal=hint==0;perfctl=hint==1;
        adreno8_speed_tick();
        assert(adreno8_speed_now==3 && sends==1 && last_msg[2]==3);
        adreno8_speed_tick();assert(sends==1);
    }
    /* Same late submission with and without the startup policy. */
    for (int regular=0;regular<2;regular++) {
        reset(3);touch_at=clock_now-400000000;startup=focal=true;
        if (regular) adreno8_speed_ticked=clock_now-100000000;
        adreno8_speed_tick();
        if (!STARTUP_POLICY) {
            assert(adreno8_speed_now==3 && !sends);
            continue;
        }
        assert(adreno8_speed_now==6 && sends==1 && last_msg[2]==4);
        adreno8_speed_light_since=clock_now-600000000;
        adreno8_speed_tick();assert(!adreno8_speed_light_since && sends==1);
    }
#if STARTUP_POLICY
    reset(2);touch_at=0;startup=focal=true;battery=42;adreno8_speed_tick();
    assert(adreno8_speed_now==3);
    reset(3);touch_at=0;startup=focal=true;adreno8_speed_limit=4;adreno8_speed_tick();
    assert(adreno8_speed_now==4);
    reset(3);touch_at=0;startup=focal=true;sensor_ok=false;adreno8_speed_tick();
    assert(adreno8_speed_now==1);
    reset(3);touch_at=0;startup=focal=true;drain_ok=false;adreno8_speed_tick();
    assert(!sends && drains==1);drain_ok=true;ack_ok=false;adreno8_speed_tick();
    assert(sends==1 && adreno8_speed_asked==1 && adreno8_speed_now==3);
    reset(3);touch_at=0;startup=focal=true;adreno8_speed_asked=14;adreno8_speed_tick();
    assert(!sends);
#endif
    /* A delayed foreground frame, without a first-submit hint. */
    for (unsigned age=300;age<=600;age++) {
        reset(3);touch_at=clock_now-age*1000000ULL;focal=true;
        adreno8_speed_tick();
        assert(adreno8_speed_now==((CADENCE && age<600)?6u:3u));
        assert(adreno8_speed_ticked==clock_now-5000000);
    }
    reset(3);touch_at=clock_now-400000000;perfctl=true;adreno8_speed_tick();
    assert(!sends);
    reset(3);touch_at=clock_now-400000000;focal=true;adreno8_speed_limit=5;
    adreno8_speed_tick();assert(!sends);
    reset(3);touch_at=clock_now-400000000;focal=true;pkx_battery_limit=1;
    adreno8_speed_tick();assert(!sends);
    reset(6);adreno8_speed_light_since=clock_now-600000000;adreno8_speed_tick();
    assert(!sends && (!adreno8_speed_light_since)==CADENCE);
    /* Immediate touches cannot advance the 100 ms thermal staircase. */
    reset(3);temperature=SPEED_HOT_TENTHS+1;adreno8_speed_limit=5;
    adreno8_speed_cool_ticks=1;adreno8_speed_tick();
    assert(adreno8_speed_now==5 && adreno8_speed_limit==5);
    assert(adreno8_speed_cool_ticks==1 && sends==1);
    adreno8_speed_tick();assert(adreno8_speed_limit==5 && sends==1);
    clock_now+=100000000;adreno8_speed_tick();
    assert(adreno8_speed_now==4 && adreno8_speed_limit==4 && sends==2);
    assert(adreno8_speed_ticked==clock_now);
    reset(2);adreno8_speed_limit=4;adreno8_speed_cool_ticks=1;
    adreno8_speed_tick();
    assert(adreno8_speed_now==4 && adreno8_speed_limit==4 && adreno8_speed_cool_ticks==1);
    clock_now+=100000000;adreno8_speed_tick();
    assert(adreno8_speed_now==5 && adreno8_speed_limit==5 && !adreno8_speed_cool_ticks);
    /* Missing/hot sensor still performs the original emergency cut. */
    for (unsigned missing=0;missing<2;missing++) {
        reset(2);sensor_ok=!missing;temperature=missing?400:SPEED_CUT_TENTHS;
        adreno8_speed_tick();
        assert(adreno8_speed_now==1 && adreno8_speed_limit==1 && sends==1);
    }
    reset(2);battery=45;adreno8_speed_tick();
    assert(adreno8_speed_now==1 && pkx_battery_limit==2);
    reset(2);battery=42;adreno8_speed_tick();
    assert(adreno8_speed_now==3 && pkx_battery_limit==1);
    adreno8_speed_tick();assert(sends==1);
    reset(2);pkx_battery_limit=2;battery=44;adreno8_speed_tick();
    assert(!sends && adreno8_speed_now==2); /* Hot hysteresis waits for normal tick. */
    reset(2);drain_ok=false;adreno8_speed_tick();
    assert(drains==1 && !sends && adreno8_speed_now==2 && !adreno8_speed_changes);
    drain_ok=true;adreno8_speed_tick();
    assert(drains==2 && sends==1 && adreno8_speed_now==6);
    reset(2);ack_ok=false;adreno8_speed_tick();
    assert(sends==1 && adreno8_speed_now==2 && adreno8_speed_asked==1 && !adreno8_speed_changes);
    adreno8_speed_tick();assert(sends==1);
    /* No early path changes the idle/downshift hysteresis. */
    reset(6);touch_at=0;focal=true;
    adreno8_speed_light_since=clock_now-600000000;
    adreno8_speed_tick();assert(!sends && adreno8_speed_now==6);
    clock_now+=100000000;adreno8_speed_tick();
    assert(adreno8_speed_now==3 && sends==1);
    puts("PASS patched HFI touch/focal latency, thermal cadence, battery hysteresis, drain/ACK and idle replay");
    return 0;
}
'''


def replace_once(path, before, after):
    text = path.read_text()
    if text.count(before) != 1:
        raise ValueError("Unexpected test fixture: " + before)
    path.write_text(text.replace(before, after))


def test_roles(root, directory):
    submit = Path(directory) / "submit.inc"
    submit.write_text("uint64_t seg_room, seg_val, seg_flush;\nseg_flush = mach_absolute_time();\n"
                      "request->fence = annibale_gpu_submit_slot(slot, addresses, words, count);\n"
                      "\t\tgpuNoteSubmit(fPid);\n\t\t\t\tgpuNoteSubmit(fPid);\n")
    patch_submit(submit, replace_once)
    dispatch = submit.read_text()
    assert dispatch.index("gpuRoleGet(fPid, true)") < dispatch.index("annibale_gpu_submit_slot")
    assert dispatch.count("gpuNoteSubmit(pkx_role);") == 2
    path = Path(directory) / "roles.cpp"
    path.write_text((root / "tools/pagani_roles_fixture.inc").read_text())
    patch_roles(path, replace_once)
    path.write_text(r'''
#include <cassert>
#include <cstdint>
#include <cstddef>
using pid_t = int;
using IOSimpleLock = int;
static void IOSimpleLockLock(int *lock) { assert(!*lock); *lock=1; }
static void IOSimpleLockUnlock(int *lock) { assert(*lock); *lock=0; }
static uint64_t now=100;
static uint64_t mach_absolute_time() { return now; }
static void nanoseconds_to_absolutetime(uint64_t ns,uint64_t *ticks) { *ticks=ns/10; }
#define NSEC_PER_MSEC 1000000ULL
''' + path.read_text() + r'''
int main() {
    int lock=0;
    gGPURoleLock=&lock;
    assert(gpuRoleGet(7,true)==2);
    gpuRoleSet(7,2);
    gpuNoteSubmit(gpuRoleGet(7,true));
    gpuRoleSet(7,1);
    assert(gpuRoleGet(7)==1 && !pagani_gpu_start_active(now));
    auto role=gpuRoleGet(7,true);
    assert(pagani_gpu_start_active(now) && !annibale_gpu_focal_active(now));
    gpuNoteSubmit(role);
    now+=4999999;
    gpuRoleSet(7,0);
    gpuNoteSubmit(gpuRoleGet(7,true));
    assert(pagani_gpu_start_active(now));
    ++now;
    assert(!pagani_gpu_start_active(now) && annibale_gpu_focal_active(now));
    gpuRoleSet(7,2);gpuRoleSet(7,1);gpuRoleGet(7,true);
    assert(!pagani_gpu_start_active(now));
    for (int i=8;i<=71;++i) gpuRoleSet(i,0);
    assert(gpuRoleGet(7,true)==2 && !pagani_gpu_start_active(now));
    assert(gpuRoleGet(71,true)==0 && pagani_gpu_start_active(now) && !lock);
}
''')
    binary = path.with_suffix("")
    subprocess.run(["g++", "-std=c++17", "-Wall", "-Wextra", "-Werror",
                    "-fsanitize=undefined", "-fno-sanitize-recover=all",
                    path, "-o", binary], check=True)
    subprocess.run([binary], check=True)
    print("PASS foreground first submit, role queries, expiry and slot reuse")


def test(startup, cadence=False):
    root = Path(__file__).resolve().parents[1]
    fixture = root / "tools/pagani_governor_fixture.inc"
    with tempfile.TemporaryDirectory() as directory:
        if startup:
            test_roles(root, directory)
        path = Path(directory) / "hfi.c"
        path.write_text(fixture.read_text())
        battery_guard(path, replace_once)
        guarded = path.read_text()
        patch_hfi(path, replace_once, startup=startup)
        if cadence:
            transition(path, replace_once)
        patched = path.read_text()
        # The source contract must fail closed on reapplication or changed ACK.
        for modified in (patched, guarded.replace("adreno8_hfi_send(30,", "adreno8_hfi_send(31,")):
            path.write_text(modified)
            try:
                patch_hfi(path, replace_once, startup=startup)
            except ValueError:
                pass
            else:
                raise AssertionError("Changed or already patched HFI source accepted")
        binary = path.with_suffix("")
        for hot, cool, cut in ((700, 600, 750), (565, 515, 610)):
            source = patched
            for key, original, value in (("HOT", 700, hot), ("COOL", 600, cool), ("CUT", 750, cut)):
                source = source.replace(f"#define SPEED_{key}_TENTHS        {original}",
                                        f"#define SPEED_{key}_TENTHS        {value}")
            path.write_text(STUB + source + TEST)
            # The existing battery_guard mixes tab and space indentation. Keep
            # its text intact while exercising the generated control flow.
            subprocess.run(["cc", "-O2", "-std=gnu11", "-Wall", "-Wextra", "-Werror",
                            "-Wno-misleading-indentation", f"-DSTARTUP_POLICY={int(startup)}",
                            f"-DCADENCE={int(cadence)}",
                            "-fsanitize=undefined", "-fno-sanitize-recover=all",
                            "-I" + str(root / "tools"), str(path), "-o", str(binary)], check=True)
            subprocess.run([str(binary)], check=True)


if __name__ == "__main__":
    test(False)
    test(True)
    test(True, cadence=True)
