"""Offline checks for the four-core relay image and legacy captures."""
from pathlib import Path
import subprocess
import tempfile
from pagani_gallery_test import check
from pagani_handoff_test import counters, logic
from pagani_latency_report import parse
from pagani_stride_test import milestones, project, readback


if __name__=='__main__':
    tools=project/'tools'
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)
        milestones(d)
        logic(d)
        for src,flags in [('relay',[]),('pages',['-DPKX_RELAY=1','-pthread']),
                          ('pages',['-pthread']),('demand',[])]:
            subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-fsanitize=address,undefined',
                            *flags,tools/f'pagani_{src}_test.c','-o',d/src],check=True)
            subprocess.run([d/src],check=True)
    counters()
    base=project/'private/ios27-24B119/build/full-128'
    for csv in sorted(base.glob('dual-*/samples.csv')):
        print(csv.parent.name,len(parse(csv.read_bytes())))
    assert readback('relay')==readback('handoff')==readback('early')
    check('relay')
    lib=base/'dual-relay/root-phone.apfs'
    for name in ('home','poster'):
        raw=subprocess.check_output(['/tmp/ios27-24B119/bin/apfs-tool','cat',lib,f'/lib/libpagani-{name}.dylib'])
        assert b'PKX-GAL done ' in raw
        if name=='home':
            assert b'launch %d %u %llu %llu %llu' in raw and b'pkx-handoff-v1.csv' not in raw
    print('PASS launch clocks, acknowledgement events, independent trace paths and unchanged boot arguments')
