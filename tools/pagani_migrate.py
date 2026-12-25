"""One PKX110 only. Never install the migration payload to a boot partition."""
from pagani_select_install import *
from pagani_select_test import verify
import sys
folder=LAB.with_name('dual-migrate'); combo=LAB.with_name('dual-direct')/'select-v4.img'; offline=folder/'dual-lab-300s.img'
new='ad91668116d654687db47e29cb355cf130e32fe3651ce632e5eeb1d550bf50c8'
one='54d63c870966188113baad45f83591a7c15b025e8ed1f05e6a0928a38d7b3b64'
def check():
    loader()
    require(re.search('partition-size:userdata:\\s+0x729950f000',output(F+['getvar','partition-size:userdata']),re.I),'original partition size')
    require(digest(combo)==new and digest(offline)==one,'image changed')

def run():
    require(__debug__ and sys.argv[1:]==['--rebuild-device-128'],'explicit opt in')
    require(devices('adb')==[SERIAL] and not devices('fastboot'),'identity')
    require('pkx.selector=99ea739c3169' in shell('cat /proc/cmdline').split(),'temporary combined boot')
    require(int(shell('cat /sys/class/power_supply/battery/capacity'))>=70 and not shell('ls -A /metadata/ota/snapshots'),'power or OTA')
    require(any(b'PKX128 MATCHED BOTH OLD GPT COPIES' in p.read_bytes() for p in LAB.with_name('dual-probe').glob('*/verified.txt')),'probe')
    verify(combo.parent);audit(COMBINED)
    subprocess.run([sys.executable,'-B','tools/pagani_dual_plan.py',SERIAL],check=True)
    subprocess.run([sys.executable,'-B','tools/pagani_volumes_test.py'],check=True)
    output(A+['reboot','bootloader']);t=time.monotonic()
    while SERIAL not in devices('fastboot'):
        require(time.monotonic()-t<100,'loader timeout');time.sleep(1)
    check()
    log(output(F+['flash','boot_a',str(combo)],timeout=100))
    check()
    log(output(F+['erase','userdata'],timeout=600))
    check()
    with (folder/'flash.log').open('wb') as f:
        subprocess.run(F+['-S','512M','flash','userdata',str(folder/'volumes.sparse')],stdout=f,stderr=subprocess.STDOUT,check=True,timeout=3000)
    log('Sparse transport completed');check()
    log(output(F+['boot',str(offline)],timeout=100))
if __name__=='__main__':run()
