"""Temporary v4 selector test. No flash, slot switch or DSU activation."""
import sys,time,json,hashlib,subprocess
from pagani_trial import output,devices,base,require,recover_console
from pagani_live_dt_reference import canonical,load_reference
from snapshot import read,ROOT
from pagani_select_test import verify

def preflight(s,digest):
    require(devices('adb')==[s] and not devices('fastboot'),'single device expected')
    lab=base/'full-128/dual-lab';img=lab/'select-v4.img'
    meta=json.loads((lab/'select-v4.json').read_bytes())
    require(meta['sha256']==digest==hashlib.sha256(img.read_bytes()).hexdigest(),'unexpected image')
    verify()
    def phone(cmd): return read(cmd,s).decode().strip()
    for k,v in [('ro.product.model','PKX110'),('ro.build.display.id','PKX110_15.0.2.101(CN01)'),('ro.boot.slot_suffix','_a'),('sys.boot_completed','1')]:
        require(phone('getprop '+k)==v,k)
    dt=read('cat /sys/firmware/fdt',s)
    if dt[2809:].startswith(meta['marker'].encode()+b' ') and dt[2152:2156]==(1374).to_bytes(4,'big') and dt[3533]==0:
        arg=dt[2160:3533].replace(meta['marker'].encode(),b'',1)+b' silent_boot.mode=nonsilent\0'
        require(len(arg)==1376,'bootargs length')
        dt=dt[:2152]+(1376).to_bytes(4,'big')+dt[2156:2160]+arg+dt[3536:]
    require(canonical(dt)==canonical(load_reference(ROOT)),'DT mismatch')
    require(not phone('ls -A /metadata/ota/snapshots') and phone('cat /sys/class/power_supply/battery/health')=='Good' and int(phone('cat /sys/class/power_supply/battery/capacity'))>=50,'power or OTA')
    require(phone('gsi_tool status').splitlines()[:3]==['installed','disabled','[0] hakios27'] and phone('cat /metadata/gsi/dsu/install_status')=='disabled','DSU changed')
    require(phone('sha256sum /metadata/gsi/dsu/hakios27/lp_metadata').split()[0]=='156e74939b4ca30e570c3b853d7a80a56ab8df0031de1ad36e1c4d2531a415fd','metadata changed')
    require(phone('dd if=/dev/block/by-name/userdata bs=4096 skip=3365376 count=1216183 2>/dev/null | sha256sum').split()[0]=='86b742e22fe4d209a2c9c082a59ab144e3441a5caee06f14dc18c97ba9e09e45','DSU changed')
    require(phone('sha256sum /dev/block/by-name/boot_a').split()[0]=='930e1ee6bec213badada861888db16f57c65697486f58c8a513cf7da6127f573','stock boot changed')
    require('mWakefulness=Asleep' in phone('dumpsys power'),'device in use')
    return lab,img,meta

def run(s,digest):
    lab,img,meta=preflight(s,digest)
    a=['adb','-s',s];f=['fastboot','-s',s];old=output(a+['shell','cat','/proc/sys/kernel/random/boot_id'])
    print('preflight passed',flush=True);output(a+['reboot','bootloader']);start=time.monotonic(); sent=False
    try:
        while s not in devices('fastboot'):
            require(time.monotonic()-start<90,'bootloader timeout');time.sleep(1)
        for k,v in [('product','sun'),('current-slot','a'),('unlocked','yes')]:
            require(k+': '+v in output(f+['getvar',k]),k)
        reply=output(f+['boot',str(img)],timeout=100);print(reply,flush=True)
        sent='Booting' in reply and 'OKAY' in reply; require(sent,'boot failed')
    finally:
        if not sent and s in devices('fastboot'): print(output(f+['reboot']))
    seen=False; restored=False
    folder=lab/time.strftime('selector-%Y%m%d-%H%M%S');folder.mkdir()
    for i in range(252):
        time.sleep(2)
        if s in devices('adb'):
            if not seen:
                seen=True; print('ADB after',int(time.monotonic()-start),'s',flush=True)
                for area in ('pmsg','console'):
                    blob=subprocess.run(a+['exec-out','cat','/sys/fs/pstore/'+area+'-ramoops-0'],timeout=10,capture_output=True).stdout
                    if len(blob)<73728:continue
                    target=folder/area;target.mkdir();print(recover_console(blob,target),flush=True)
            if output(a+['shell','getprop','sys.boot_completed'])=='1':break
        elif i>=25 and not restored and s in devices('fastboot'):
            print(output(f+['reboot']));restored=True
    else:raise RuntimeError('Android return timeout')
    require(output(a+['shell','getprop','ro.boot.slot_suffix'])=='_a' and output(a+['shell','cat','/proc/sys/kernel/random/boot_id'])!=old,'Android restart')
    result=dict(android=True,marker=meta['marker'] in read('cat /proc/cmdline',s).decode().split(),elapsed=int(time.monotonic()-start),fallback=restored,sha256=digest,code=[l for l in read('cat /proc/iomem',s).decode().splitlines() if 'Kernel code' in l])
    print(result);(folder/'status.json').write_text(json.dumps(result,indent=2))
if __name__=='__main__':run(*sys.argv[1:])
