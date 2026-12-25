"""Assemble the one-shot 300s lab build only. No phone or partition access."""
from pagani_pack import boot, config, duet, image, work
from pagani_dual_efi import out
from pathlib import Path
import hashlib, json, plistlib, shutil, struct, tempfile, time, zlib
import pagani_gx

def pack(efi):
    template=work/'test/EFI'
    for name in ('OC/Darwin/identity.bin','OC/UEFI/device-tree.dtb','OC/DeviceTree/board.dts','OC/DeviceTree/soc.dtsi','OC/Tools/startup.sh'):
        (efi/name).parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(template/name,efi/name)
    driver=out.parents[1]/'driver-check/gx-adaptive-dual128'
    if out.name in ('dual-latency','dual-fair','dual-account','dual-queue','dual-deadline','dual-gallery','dual-early','dual-stride','dual-handoff','dual-relay','dual-frames','dual-flow','dual-signal','dual-pulse','dual-tempo','dual-glide','dual-dawn'): driver=driver.with_name('gx-adaptive-'+out.name[5:])
    if out.name=='dual-same': driver=driver.with_name('gx-adaptive-account')
    kernel=driver/'xnu-pagani-a830.kernel'
    assert hashlib.sha256(kernel.read_bytes()).hexdigest()==json.loads((driver/'integrated.json').read_text())['kernel_sha256']
    (efi/'OC/Logs').mkdir()
    for source,name in [(kernel,'OC/Kernel/kernel'),(out/'root-phone.apfs','OC/Darwin/root.apfs'),
                        (out/'OpenDuet-one-shot.bin','OC/UEFI/OpenDuet-lab.bin'),(out/'loader.efi','BOOT/BOOTAA64.EFI')]:
        (efi/name).parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(source,efi/name)
    cfg=plistlib.loads((template/'OC/config.plist').read_bytes())
    cfg['UEFI']['Driver']='OC/UEFI/OpenDuet-lab.bin'
    cfg['Misc']['Security']['AllowFlashWrite']=True
    cfg['Misc']['Debug']['ReturnAfter']=300
    cpus=5 if out.name=='dual-stride' else 4
    args=(f'cpus={cpus} bootcpu=2 console_screen=0 gpu=0 metal=1 ufs=2 ufs_native=0 ufs_write=1 var_apfs=1 root_apfs=ufs_darwin '
          'thermal=1 wifi=0 bt=0 rtc=0 backlight=0 touchscreen=0 rd=md0 pagani_radio_clocks=1 fb_threads=1 '
          'fb_flip=0 fb_scan=0 fb_double=1 bl_trace=1 applog=1').split()
    args+=pagani_gx.cmdline('adaptive')
    args+='pagani_keys=1 pagani_s3910=1 pagani_gauge=1 pagani_swipe=0 pagani_survey=1'.split()
    args+=pagani_gx.compositor_args('adaptive')+['launchd_unsecure_cache=1','epoch='+str(int(time.time()))]
    limit=80<<20
    duet.PAYLOAD_MAX=limit
    config.PAYLOAD_ROOM=limit-4096
    config.ROOT_IMAGE_LIMIT=62<<20
    config.set_boot_args(cfg,args)
    (efi/'OC/config.plist').write_bytes(plistlib.dumps(cfg))
    blob=boot.payload_of(efi)
    entries=dict(image.payload_entries(blob))
    assert len(blob)<=limit-4096 and entries['cmdline'].rstrip(b'\0').decode().split()==args+['loader_return_after=300']
    if out.name in ('dual-stride','dual-handoff','dual-relay','dual-frames','dual-flow','dual-signal','dual-pulse','dual-tempo','dual-glide','dual-dawn'):
        assert [x for x in args if x.startswith(('cpus=','cpumask=','bootcpu=','thermal='))]==[f'cpus={cpus}','bootcpu=2','thermal=1']
        assert f'pkx-{out.name[5:]}-128'.encode() in (out/'OpenDuet-one-shot.bin').read_bytes()
    for key,src in [('kernel',kernel),('ramdisk',out/'root-phone.apfs'),('loader.efi',out/'loader.efi')]:
        assert entries[key]==src.read_bytes()
    data=boot.image_of(efi,blob,efi.parent/'lab.img').read_bytes()
    assert len(data)==96*1024**2 and data[-64:-60]==b'AVBf' and image.header_version(data)==1
    dec=zlib.decompressobj(31)
    raw=dec.decompress(data[2048:2048+struct.unpack_from('<I',data,8)[0]])
    assert dec.eof and dec.unused_data==(template/'OC/UEFI/device-tree.dtb').read_bytes()
    epoch=duet.CONFIG.unpack_from(raw,duet.CONFIG_AT)[-1]
    expected=duet.configure((out/'OpenDuet-one-shot.bin').read_bytes(),(0xfc800000,1216,2640,1216),len(blob),payload_max=limit,epoch=epoch)+blob
    assert raw==expected+bytes(-len(expected)%16)
    record=dict(status='one-shot lab only, NOT for boot or recovery installation',sha256=hashlib.sha256(data).hexdigest(),payload_bytes=len(blob),
                entries={name:hashlib.sha256(value).hexdigest() for name,value in entries.items()})
    (out/'dual-lab-300s.img').write_bytes(data)
    (out/'lab.json').write_text(json.dumps(record,indent=2))
    print(record)

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as d: pack(Path(d)/'EFI')
