from pagani_select_install import *
from pagani_trial import recover_console
import sys
mode=sys.argv[1]; assert mode in ('probe','direct')
folder=LAB.with_name('dual-'+mode); stem='select-v4' if mode=='direct' else 'dual-lab-300s'
img=folder/(stem+'.img');meta=json.loads((folder/('lab.json' if mode=='probe' else stem+'.json')).read_bytes())
assert digest(img)==meta['sha256']==sys.argv[2] and devices('adb')==[SERIAL]
assert shell('getprop ro.product.model')=='PKX110' and shell('getprop ro.boot.slot_suffix')=='_a' and not shell('ls -A /metadata/ota/snapshots')
old=shell('cat /proc/sys/kernel/random/boot_id');output(A+['reboot','bootloader']);start=time.monotonic()
while SERIAL not in devices('fastboot'):
    assert time.monotonic()-start<90; time.sleep(1)
loader()
for n in ('max-download-size','partition-size:userdata'):print(output(F+['getvar',n]),flush=True)
print(output(F+['boot',str(img)],timeout=100),flush=True)
seen=False
while time.monotonic()-start<220:
    time.sleep(2)
    if SERIAL not in devices('adb'):continue
    if not seen:
        seen=True
        for area in ('pmsg','console'):
            blob=subprocess.run(A+['exec-out','cat','/sys/fs/pstore/'+area+'-ramoops-0'],timeout=10,capture_output=True).stdout
            if len(blob)<73728:continue
            target=folder/(area+str(int(time.time())));target.mkdir();print(target,recover_console(blob,target),flush=True)
    if output(A+['shell','getprop','sys.boot_completed'])=='1':break
else:raise RuntimeError('Android timeout')
assert old!=shell('cat /proc/sys/kernel/random/boot_id') and shell('getprop ro.boot.slot_suffix')=='_a'
if mode=='direct':assert meta['marker'] in shell('cat /proc/cmdline').split()
print('Android A OK',digest(img))
