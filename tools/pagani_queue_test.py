"""Reproduce excess commits and check crash recovery on sparse host copies only."""
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
from pagani_queue import patch_writer

root = Path(__file__).resolve().parents[1]
repo = root/'upstream/hakios-xnu-kernel'
tools = repo/'tools/apfs'
work = Path('/tmp/ios27-24B119')
src = Path((root/'private/wsl-builddir.txt').read_text().strip())/'xnu/bsd/miscfs/apfs'
template = (root/'private/ios27-24B119/build/full-128/dual-lab/var-apfs.tmpl').read_bytes()
checker = work/'local/usr/sbin/apfsck'
reader = work/'bin/apfs-tool'


def fresh(path):
    magic,v,bs,blocks,n,_,_ = struct.unpack_from('<8sIIQIIQ',template)
    assert (magic,v,bs,blocks)==(b'HKVAPFS1',1,4096,27254784)
    pos = 40 + 16*n
    with path.open('xb') as f:
        f.truncate(bs*blocks)
        for i in range(n):
            start,count=struct.unpack_from('<QQ',template,40+i*16)
            assert count and start+count<=blocks
            f.seek(start*bs)
            f.write(template[pos:pos+count*bs])
            pos+=count*bs
    assert pos==len(template)


def edit(path,a,b):
    s=path.read_text()
    assert s.count(a)==1
    path.write_text(s.replace(a,b))


def run(*cmd, **env):
    subprocess.run(cmd, check=True, timeout=100, env=dict(os.environ,**env))


with tempfile.TemporaryDirectory(dir=work) as d:
    tmp=Path(d)
    local=tmp/'src'
    shutil.copytree(src,local)
    script=(tools/'build-wtest.sh').read_text().replace(
        'HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)',f'HERE="{tools}"').replace(
        '"$HERE/apfs-wtest.c"',f'"{root}/tools/pagani_queue_test.c"')
    exe=tmp/'test'
    for version in ('original','fixed'):
        if version=='fixed':
            patch_writer(local/'apfs_w.c',edit)
        run('bash','-c',script,'build',exe,APFS_SRC=str(local))
        image=tmp/version
        fresh(image)
        run(exe,'compare',image,**({'PKX_BASELINE':'1'} if version=='original' else {}))
        run(checker,image)
        assert len(subprocess.check_output([reader,'census',image,'/']).splitlines())==512
    image=tmp/'flush-failure'
    fresh(image)
    run(exe,'compare',image,PKX_FAIL_SYNC='1')
    run(checker,image)
    names={s.split(b'\t')[0] for s in subprocess.check_output([reader,'census',image,'/']).splitlines()}
    assert names=={f'/entry-{i:04d}'.encode() for i in range(256)}, sorted(names)[:2]
    for seed,interval,crash in [(13,64,0),(8750,256,0),(110,64,5)]:
        image=tmp/f'ops-{seed}'
        fresh(image)
        run(exe,'ops2',image,'4096',str(seed),str(interval),APFS_WTEST_DEFER='1',APFS_WTEST_CRASH=str(crash))
        run(checker,image)
        if not crash:
            run('python3',tools/'verify-ops.py',reader,image)
        run(exe,'purge',image)
        run(checker,image)
    print('PASS PKX110 APFS queue and deferred checkpoints')
