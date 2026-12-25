"""Temporary fastboot boot of the reviewed no-storage menu probe only."""
import time,hashlib,subprocess,sys
from pagani_trial import output,devices,recover_console,base,require
from snapshot import read

def run(serial,digest):
    a=['adb','-s',serial]; f=['fastboot','-s',serial]
    lab=base/'full-128/dual-lab'; img=lab/'menu-return-only.img'
    token,expected=(lab/'probe-id.txt').read_text().split()
    require(devices('adb')==[serial] and not devices('fastboot'),'device')
    require(hashlib.sha256(img.read_bytes()).hexdigest()==expected==digest,'image changed')
    require(output(a+['shell','getprop','ro.product.model'])=='PKX110' and output(a+['shell','getprop','ro.boot.slot_suffix'])=='_a','board')
    require(read('cat /sys/firmware/fdt',serial)==(lab/'live.dtb').read_bytes(),'DT')
    require('mWakefulness=Asleep' in output(a+['shell','dumpsys','power']),'phone in use')
    old=output(a+['shell','cat','/proc/sys/kernel/random/boot_id'])
    output(a+['reboot','bootloader']); start=time.monotonic(); sent=False
    try:
        while serial not in devices('fastboot'):
            require(time.monotonic()-start<90,'bootloader timeout')
            time.sleep(1)
        for key,val in [('product','sun'),('current-slot','a'),('unlocked','yes')]:
            reply=output(f+['getvar',key]); require(key+': '+val in reply,key)
        reply=output(f+['boot',str(img)],timeout=100);print(reply,flush=True)
        sent='Booting' in reply and 'OKAY' in reply
        require(sent,'boot not acknowledged')
    finally:
        if not sent and serial in devices('fastboot'): print(output(f+['reboot']))
    matched=False
    for i in range(140):
        time.sleep(2)
        if serial in devices('adb'):
            if not matched:
                for area in ('pmsg','console'):
                    data=subprocess.run(a+['exec-out','cat','/sys/fs/pstore/'+area+'-ramoops-0'],capture_output=True,timeout=10).stdout
                    if len(data)<2*0x9000: continue
                    folder=lab/token/area; folder.mkdir(exist_ok=True,parents=True)
                    result=recover_console(data,folder)
                    report=folder/'verified.txt'
                    if report.exists() and token.encode() in report.read_bytes():
                        print(result,report.read_bytes()[:620],flush=True)
                        matched=True
                        break
            if output(a+['shell','getprop','sys.boot_completed'])=='1': break
        elif i==38 and serial in devices('fastboot'): print(output(f+['reboot']))
    else: raise RuntimeError('Android boot timeout')
    require(output(a+['shell','getprop','ro.boot.slot_suffix'])=='_a' and output(a+['shell','cat','/proc/sys/kernel/random/boot_id'])!=old,'boot id or slot')
    print('Android _a boot complete, verified menu log:',matched)

if __name__=='__main__': run(*sys.argv[1:])
