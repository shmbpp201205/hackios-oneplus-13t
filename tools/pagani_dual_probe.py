"""Build a temporary menu-only return probe without UFS initialization or payload."""
from pagani_dual_efi import out, tools, edit
from pagani_pack import duet, work, boot, image
from pagani_return import tree_check
from pathlib import Path
import secrets, hashlib, plistlib, tempfile, shutil, struct, zlib

tree_check(out/'live.dtb')
with tempfile.TemporaryDirectory() as folder:
    tmp=Path(folder)
    shim=tmp/'shim'
    shutil.copytree(duet.SOURCE,shim)
    src=shim/'OpenDuet.c'
    edit(src,'void duet_main(const uint8_t *dtb, uint8_t *base)\n{','#include "pagani_dual_menu.h"\n#include "pagani_dual_menu.inc"\nvoid duet_main(const uint8_t *dtb, uint8_t *base)\n{')
    edit(src,'\ttables_build(dtb);','''    pkx_menu();
    rt_reset_system(0,0,0,NULL);
    for (;;) __asm__ volatile ("wfe");
    tables_build(dtb);''')
    token=secrets.token_hex(6)
    edit(src,'#if defined(HAKIOS_PAGANI_DSU_TEST) && defined(PAGANI_TRIAL_ID)', '#ifdef PAGANI_TRIAL_ID')
    duet.FLAGS.append('-DPAGANI_TRIAL_ID="'+token+'"')
    duet.SOURCE=shim
    duet.FLAGS.extend(['-DHAKIOS_PAGANI_ONLY','-DHAKIOS_PAGANI_XNU_TEST','-DHAKIOS_PAGANI_PANEL_COPY','-I'+str(tools)])
    efi=tmp/'EFI'
    template=work/'test/EFI/OC'
    cfg=plistlib.loads((template/'config.plist').read_bytes())
    cfg['UEFI']['Driver']='OC/UEFI/OpenDuet-menu.bin'
    shimfile=duet.build(efi/cfg['UEFI']['Driver'])
    (efi/'OC/config.plist').write_bytes(plistlib.dumps(cfg))
    tree=template/'UEFI/device-tree.dtb'
    shutil.copyfile(tree,efi/'OC/UEFI/device-tree.dtb')
    raw=boot.image_of(efi,b'',out/'menu-return-only.img').read_bytes()
    assert image.header_version(raw)==1 and len(raw)==96*1024**2 and raw[-64:-60]==b'AVBf'
    d=zlib.decompressobj(31)
    kernel=d.decompress(raw[2048:2048+struct.unpack_from('<I',raw,8)[0]])
    assert d.eof and d.unused_data==tree.read_bytes()
    fields=duet.CONFIG.unpack_from(kernel,duet.CONFIG_AT)
    assert fields[:-1]==(b'ODCF',1,0,0xe8000000,0x4000000,0xfc800000,1216,2640,1216,32,0,0)
    assert kernel==duet.configure(shimfile.read_bytes(),(0xfc800000,1216,2640,1216),0,epoch=fields[-1])
    assert b'PKX MENU timeout' in kernel and b'conflicting splash' in kernel
    assert not any(x in kernel for x in (b'UFS controller',b'USB controller',b'loader.efi at',b'LUN0 capacity'))
    (out/'probe-id.txt').write_text(token+' '+hashlib.sha256(raw).hexdigest())
    print(token,hashlib.sha256(raw).hexdigest())
