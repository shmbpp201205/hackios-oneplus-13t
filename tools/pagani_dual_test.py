"""Replay dual EFI and APFS checks entirely on disposable host files."""
from pagani_dual_efi import expected,out,tools,repo
from pagani_pack import work
import tempfile,subprocess,struct
from pathlib import Path

def run(*args,**kw): return subprocess.run(args,check=True,**kw)

with tempfile.TemporaryDirectory(dir=work) as tmp:
    folder=Path(tmp)
    boot=repo/'arch/arm64/boot'
    for case in ('pagani_dual_test','pagani_dual_storage_test'):
        run('cc','-Wall','-Wextra','-Werror','-fsanitize=address,undefined','-I',boot,'-I',boot/'src',tools/(case+'.c'),'-o',folder/case)
    run(folder/'pagani_dual_test')
    data=folder/'Data.apfs'
    template=(out/'var-apfs.tmpl').read_bytes()
    magic,v,bs,blocks,n,reserved,digest=struct.unpack_from('<8sIIQIIQ',template)
    assert (magic,v,bs,blocks,reserved)==(b'HKVAPFS1',1,4096,27254784,0)
    h=0xcbf29ce484222325
    for octet in template[40:]: h=((h^octet)*0x100000001b3)&0xffffffffffffffff
    assert h==digest
    pos=40+n*16
    with data.open('xb') as f:
        f.truncate(blocks*bs)
        last=0
        for i in range(n):
            start,length=struct.unpack_from('<QQ',template,40+16*i)
            assert start>=last and length and start+length<=blocks
            last=start+length
            f.seek(start*bs); f.write(template[pos:pos+bs*length]); pos+=bs*length
    assert pos==len(template)
    checker=work/'local/usr/sbin/apfsck'
    apfs=work/'bin/apfs-tool'
    run(checker,data); run(apfs,'writable',data)
    run(folder/'pagani_dual_storage_test',out.parent/'system.apfs',data,input=dict(expected())['table'])
    src=folder/'seed';src.mkdir()
    (src/'check').write_bytes(b'original')
    small=folder/'test.apfs'
    run('python3',repo/'tools/apfs/mkapfs.py','--slack','4096','-o',small,'Data='+str(src))
    run(apfs,'write',small,'/check','0','-',input=b'new-data')
    assert subprocess.check_output([apfs,'cat',small,'/check'])==b'new-data'
    run(checker,small)
    print('PASS independent APFS write/reopen and apfsck')
