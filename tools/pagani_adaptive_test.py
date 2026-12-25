"""Replay the new bin 232 policy through the existing HFI fixture."""
from pathlib import Path
import subprocess
import tempfile
from pagani_governor_integration_test import STUB, TEST, replace_once, battery_guard, patch_hfi, transition
from pagani_adaptive import patch
from pagani_gx import MANUAL, cmdline

CASES = r"""
static void fresh(unsigned step) {
    static uint64_t epoch=1000000000ULL;
    reset(step);
    epoch+=1000000000ULL;
    clock_now=epoch; touch_at=clock_now-1;
    adreno8_speed_ticked=clock_now-5000000;
    adreno8_speed_asked=adreno8_speed_limit=7;
}
int main(void) {
    fresh(2); adreno8_speed_tick();
    assert(adreno8_speed_now==7 && last_msg[2]==6 && sends==1);
    for (unsigned t=1;t<=800;t++) {
        clock_now+=1000000; touch_at=clock_now;
        adreno8_speed_tick();
        assert(adreno8_speed_now==((t<150 || t==800)?7:6));
    }
    assert(sends==3 && drains==3);
    fresh(3); touch_at=0; startup=true; adreno8_speed_tick();
    assert(adreno8_speed_now==6 && last_msg[2]==4);
    fresh(3); touch_at=0; focal=true; adreno8_speed_tick();
    assert(adreno8_speed_now==3);
    fresh(3); touch_at=clock_now-400000000; focal=true; adreno8_speed_tick();
    assert(adreno8_speed_now==6);
    fresh(2); temperature=535; adreno8_speed_tick();assert(adreno8_speed_now==6);
    temperature=460;clock_now+=5000000;adreno8_speed_tick();assert(adreno8_speed_now==6);
    fresh(6); temperature=565; adreno8_speed_ticked=0;adreno8_speed_tick();assert(adreno8_speed_now==5);
    fresh(6); temperature=610;adreno8_speed_tick();assert(adreno8_speed_now==1);
    fresh(2); sensor_ok=false;adreno8_speed_tick();assert(adreno8_speed_now==1);
    fresh(2); battery=40;adreno8_speed_tick();assert(adreno8_speed_now==6);
    fresh(2); battery=42;adreno8_speed_tick();assert(adreno8_speed_now==3);
    fresh(2); battery=45;adreno8_speed_tick();assert(adreno8_speed_now==1);
    fresh(2); drain_ok=false;adreno8_speed_tick();assert(!sends && adreno8_speed_now==2);
    fresh(2); ack_ok=false;adreno8_speed_tick();assert(adreno8_speed_asked==1 && adreno8_speed_now==2);
    puts("PASS adaptive window, DDR, thermal, battery, startup, drain and ACK");
}
"""
assert 'adaptive' in MANUAL
assert cmdline('adaptive')==[v.replace('adreno8_speed=6','adreno8_speed=7') for v in cmdline('demand')]
root=Path(__file__).resolve().parent
with tempfile.TemporaryDirectory() as folder:
    src=Path(folder)/'adaptive.c'
    src.write_text((root/'pagani_governor_fixture.inc').read_text())
    battery_guard(src,replace_once)
    patch_hfi(src,replace_once,startup=True)
    transition(src,replace_once)
    patch(src,replace_once)
    body=src.read_text()
    for k,a,b in [('HOT',700,565),('CUT',750,610),('COOL',600,515)]:
        body=body.replace(f'#define SPEED_{k}_TENTHS        {a}',f'#define SPEED_{k}_TENTHS        {b}')
    src.write_text(STUB+body+TEST.split('int main(void)')[0]+CASES)
    subprocess.run(['cc','-std=gnu11','-O2','-Wall','-Wextra','-Werror','-Wno-misleading-indentation',
                    '-fsanitize=undefined','-fno-sanitize-recover=all','-I'+str(root),src,'-o',src.with_suffix('')],check=True)
    subprocess.run([src.with_suffix('')],check=True)
