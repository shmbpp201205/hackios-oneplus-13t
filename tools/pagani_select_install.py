"""Install the specific PKX110 A-slot selector after temporary tests. Never touch B, GPT or userdata."""
import argparse, json, hashlib, time, re, subprocess
from pagani_select_run import preflight
from pagani_trial import output, devices, require, base
from snapshot import read, geometry, BACKUP
from pagani_device import required_serial

SERIAL=required_serial()
ANDROID='930e1ee6bec213badada861888db16f57c65697486f58c8a513cf7da6127f573'
COMBINED='0f44dc302fdd87fb6c94c0cc80420d9ab2de509d788750f4a9266152ca577b13'
LAB=base/'full-128/dual-lab'
STOCK=BACKUP/'boot_a.img'
IMG=LAB/'select-v4.img'
F=['fastboot','-s',SERIAL]
A=['adb','-s',SERIAL]

def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def shell(cmd):return read(cmd,SERIAL).decode().strip()
def log(msg):
    print(msg,flush=True)
    with (LAB/'install.log').open('a',encoding='utf-8') as f:f.write(time.strftime('%F %T ')+str(msg)+'\n')

def audit(expected):
    record=json.loads((BACKUP/'snapshot.json').read_bytes())
    require(shell('getprop ro.product.model')=='PKX110' and shell('getprop ro.boot.slot_suffix')=='_a' and shell('getprop sys.boot_completed')=='1','phone, slot or startup')
    require(geometry(SERIAL)==record['gpt'],'partition table change')
    require(digest(STOCK)==ANDROID==record['parts']['boot_a']['sha256'],'original boot backup')
    require(len(record['parts'])==14,'backup incomplete')
    for name,info in record['parts'].items():
        require(re.fullmatch(r'(boot|init_boot|vendor_boot|dtbo|vbmeta|vbmeta_vendor|vbmeta_system)_[ab]',name),'name')
        require(digest(BACKUP/(name+'.img'))==info['sha256'],name+' original backup changed')
        want=expected if name=='boot_a' else info['sha256']
        require(shell('sha256sum /dev/block/by-name/'+name).split()[0]==want,name+' readback mismatch')
    for name in ('recovery_a','recovery_b'):
        require(shell('sha256sum /dev/block/by-name/'+name).split()[0]==digest(BACKUP/'dual128'/(name+'.img')),name)
    log('Both GPT copies per LUN, 13 other boot components, both recovery images match baseline. boot_a '+expected)

def loader():
    require(devices('fastboot')==[SERIAL],'fastboot identity')
    for name,value in [('product','sun'),('current-slot','a'),('unlocked','yes')]:
        require(re.search(r'(?m)^'+name+r':\s*'+value+r'\s*$',output(F+['getvar',name])),name)
    size=output(F+['getvar','partition-size:boot_a'])
    m=re.search(r'partition-size:boot_a:\s*(0x[\da-fA-F]+|\d+)',size,re.I)
    require(m and int(m.group(1),0)==96*1024**2,'boot_a size '+size)

def flash(p,h):
    require(p in (IMG,STOCK) and p.stat().st_size==96*1024**2 and digest(p)==h,'image')
    reply=output(F+['flash','boot_a',str(p)],timeout=120)
    log(reply); require('OKAY' in reply and 'Writing' in reply,'flash acknowledgement')

def install():
    require(digest(IMG)==COMBINED,'unreviewed selector')
    normal=json.loads((LAB/'selector-20261223-133802/status.json').read_bytes())
    second=json.loads((LAB/'selector-20261223-134053/status.json').read_bytes())
    require(normal['sha256']==second['sha256']==COMBINED and normal['marker'] and not second['marker'] and
            not normal['fallback'] and not second['fallback'] and second['elapsed']>300,'temporary tests not complete')
    audit(ANDROID)
    preflight(SERIAL,COMBINED)
    old=shell('cat /proc/sys/kernel/random/boot_id')
    log('Verified DSU, A-slot stock image, temporary boot results and selector. Entering fastboot.')
    output(A+['reboot','bootloader']);start=time.monotonic()
    while SERIAL not in devices('fastboot'):
        require(time.monotonic()-start<100,'fastboot timeout');time.sleep(1)
    try:
        loader()
        try:flash(IMG,COMBINED)
        except Exception:
            loader();flash(STOCK,ANDROID);raise
    finally:
        if SERIAL in devices('fastboot'):log(output(F+['reboot']))
    start=time.monotonic()
    while time.monotonic()-start<260:
        time.sleep(3)
        if SERIAL in devices('adb'):
            if output(A+['shell','getprop','sys.boot_completed'])=='1':break
        elif time.monotonic()-start>55 and SERIAL in devices('fastboot'):
            loader();flash(STOCK,ANDROID);log(output(F+['reboot']));raise RuntimeError('Unexpected bootloader return, original boot restored')
    else:raise RuntimeError('No Android completion, inspect device')
    require(old!=shell('cat /proc/sys/kernel/random/boot_id'),'did not restart')
    verify_installed()

def verify_installed():
    audit(COMBINED)
    require('pkx.selector=4212f32b3896' in shell('cat /proc/cmdline').split(),'selector marker absent')
    require(shell('gsi_tool status').splitlines()[:3]==['installed','disabled','[0] hakios27'],'DSU status')
    log('PASS installed selector marker, Android completed on A with DSU disabled')

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--install-tested-a',action='store_true')
    if parser.parse_args().install_tested_a:install()
    else:verify_installed()
