"""Read-only inspection for the migrated device, from fastboot or rooted Android."""
from pagani_select_install import SERIAL,A,F,LAB,devices,output,require,loader,shell,digest
from snapshot import BACKUP,read,geometry,sha
from pagani_dual_efi import expected
import re,json,struct,time

plan=json.loads((BACKUP/'dual128/plan.json').read_bytes())['partitions']

def check():
    if devices('fastboot')==[SERIAL]:
        loader()
        for item in plan:
            key='partition-size:'+item['name'];s=output(F+['getvar',key]);print(s,flush=True)
            m=re.search(re.escape(key)+r':\s*(0x[\dA-Fa-f]+|\d+)',s)
            require(m and int(m[1],0)==item['bytes'],key)
        print('PASS partition sizes via bootloader only');return
    require(devices('adb')==[SERIAL],'connect this device in fastboot or Android with debugging enabled')
    require(output(A+['shell','getprop','ro.product.model'])=='PKX110','model')
    print(output(A+['shell','df','-k','/data']))
    require(shell('id -u')=='0','root required for raw GPT and APFS readback')
    target=dict(expected());disk=geometry(SERIAL);orig=json.loads((BACKUP/'snapshot.json').read_bytes())['gpt']
    for d in orig:
        if d!='sda':require(disk[d]==orig[d],d)
    for index,k in enumerate(('primary','backup')):
        item=disk['sda'][index];require(item['header']==sha(target[k]) and item['entries']==sha(target['table']),k)
    require(shell('sha256sum /dev/block/by-name/boot_a').split()[0]=='3b226e8eb71dd8528de531732b233b2db6d77d8921734f816ada3d55a2cceb90','boot_a')
    for item in plan:
        path='/dev/block/by-name/'+item['name'];require(int(shell('blockdev --getsize64 '+path))==item['bytes'],path)
        if item['name'] not in ('darwin','darwin_var'):continue
        h=read('dd if='+path+' bs=4096 count=1 2>/dev/null',SERIAL)
        require(len(h)==4096 and h[32:36]==b'NXSB' and struct.unpack_from('<IQ',h,36)==(4096,(17167732736 if item['name']=='darwin' else item['bytes'])//4096),path)
        print(item['name'],h[72:88].hex(),int.from_bytes(h[16:24],'little'))
    print('PASS both GPTs, other LUNs, boot_a, sizes and APFS container headers')
if __name__=='__main__':check()
