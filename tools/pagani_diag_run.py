from pagani_select_install import *
from pagani_trial import recover_console
import sys
mode=sys.argv[2] if len(sys.argv)>2 else 'diagnostic'
if mode not in ('diagnostic','fastcrc','resources','latency','account','same','queue','deadline','gallery','early','handoff','relay','frames','flow','signal','pulse','tempo','dawn'):
    raise ValueError(mode)
folder=LAB.with_name('dual-'+mode);img=folder/'dual-lab-300s.img'
assert digest(img)==sys.argv[1] and devices('adb')==[SERIAL]
assert output(A+['shell','getprop','ro.product.model'])=='PKX110' and output(A+['shell','getprop','sys.boot_completed'])=='1'
output(A+['reboot','bootloader']);start=time.monotonic()
while SERIAL not in devices('fastboot'):
    assert time.monotonic()-start<90;time.sleep(1)
from pagani_migrated_check import check
check();print(output(F+['boot',str(img)],timeout=90),flush=True)
from concurrent.futures import ThreadPoolExecutor
def grab(area):
    cmd=A+['wait-for-device','exec-out','cat','/sys/fs/pstore/'+area+'-ramoops-0']
    for attempt in range(8):
        r=subprocess.run(cmd,timeout=440,capture_output=True);blob=r.stdout
        if len(blob)>=73728:
            target=folder/(area+str(int(time.time())));target.mkdir();print(target,recover_console(blob,target),flush=True)
            if mode in ('flow','signal','pulse','tempo','dawn') and (target/'verified.txt').is_file():
                import json
                from pagani_graphics_report import preview_flow
                rows=preview_flow((target/'verified.txt').read_text(errors='replace'))
                if rows:
                    (target/'preview-flow.json').write_text(json.dumps(rows,indent=2)+'\n')
            return
        print(area,len(blob),blob[:80],r.stderr[:80],flush=True);time.sleep(.15)
with ThreadPoolExecutor(2) as pool:list(pool.map(grab,('pmsg','console')))
print('return',time.monotonic()-start)
