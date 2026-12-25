"""Offline startup and transport checks for the temporary Dawn image."""
from pathlib import Path
import json
import subprocess
import tempfile

from pagani_flow import dawn_receipt
from pagani_pulse_test import packed
from pagani_stride_report import events, launch_report, callback_report, ROW
from pagani_stride_test import project, should_fail
from pagani_tempo_report import report, startup
from pagani_tempo_test import transport, window_test


def probes(tmp):
    transport(tmp)
    executable=tmp/'probe-dawn'
    subprocess.run(['clang','-Wall','-Wextra','-Werror','-fsanitize=address,undefined',
                    '-DPKX_TEMPO=1','-DPKX_GLIDE=1','-DPKX_DAWN=1','-I',project/'tools',
                    tmp/'probe.c','-o',executable],check=True)
    rows=[
        'PKX-GAL wait 0 32 45143 2 17 858',
        'PKX-GAL site 0 32 45143 1281 0 0',
        'PKX-WALL png 32 2 44790 44802 1',
        'PKX-WALL png 32 2 44790 0 0',
        'PKX-WALL png 32 3 44795 44795 0',
        'PKX-GAL done 0 32 45143 47001']
    bad=[rows[0].replace('45143','44999'),rows[1].replace('45143','90001'),
         rows[1].replace('1281','65'),rows[2].replace('32 2','32 4'),
         rows[2].replace('44802','44789'),rows[2].replace('44802','0'),
         rows[3].replace('44790','90001'),rows[5].replace('47001','45144')]
    raw=subprocess.check_output([executable],input=('\n'.join(rows+bad)+'\n').encode())
    data=events(raw,dawn=True)
    assert [line for _,line in data]==rows
    for pos in range(0,len(raw),ROW.size):
        should_fail(lambda b:events(b,glide=True),raw[pos:pos+ROW.size])
    for packed_row in [(16,0,32,44999,2,17,858,50000),(18,0,32,90001,1,0,0,95000),
                       (27,32,4,44800,0,0,0,46000),(27,32,2,44800,0,1,0,46000),
                       (27,32,2,44800,44799,1,0,46000),(12,0,32,45143,45144,0,0,46000)]:
        should_fail(lambda b:events(b,dawn=True),ROW.pack(*packed_row))
    text='\n'.join(launch_report(data))
    assert 'SpringBoard 32 main default' in text and 'elapsed 12 ms, nonnil 1' in text
    assert 'elapsed 0 ms, nonnil 0' in text and 'libxpc.dylib' in text
    assert 'sync port receive, acknowledged at +1858 ms' in next(callback_report(data))
    assert 'acknowledgement absent' in next(callback_report(data[:-1]))
    print('PASS delayed SpringBoard callback, module IDs, reordered format events, bounds and old profile isolation')


def check_startup(tmp):
    def row(t,delay=0,waiting=0,hint=255):
        return [t,1,1,t,0,0,0,delay,waiting]+[0]*85+[hint]
    first=row(28520)
    assert 'acknowledged 44717 ms' in next(startup([first,row(44808,16197)]))
    assert 'uncertain' in next(startup([first,row(44775)]))
    folder=tmp/'dual-dawn'
    folder.mkdir()
    (folder/'dawnevents.bin').write_bytes(ROW.pack(16,0,32,45143,2,17,858,46001))
    (folder/'glideevents.bin').write_bytes(b'invalid')
    sample=[first]+[row(ms,0,ms-first[0],2) for ms in range(45000,47000,250)]
    (folder/'samples.csv').write_text(''.join(','.join(map(str,r))+'\n' for r in sample))
    out='\n'.join(report(folder,[(28520,46750)]))
    assert 'no motion file' in out and 'unacknowledged through 46750' in out
    assert 'hint 2 in 8 consecutive samples' in out and 'sync receive' in out
    (folder/'motion.bin').write_bytes(b'invalid')
    should_fail(lambda x:list(report(x,[(28520,46750)])),folder)
    print('PASS first ping timings, missing motion file, malformed motion rejection, isolated Dawn log')


def verify_image():
    folder=project/'private/ios27-24B119/build/full-128/dual-dawn'
    receipt=dawn_receipt(project,Path('/tmp/ios27-24B119/graphics-k90'))
    assert json.loads((folder/'flow-driver.json').read_bytes())['receipt']==str(receipt)
    def read(profile,path):
        return subprocess.check_output(['/tmp/ios27-24B119/bin/apfs-tool','cat',
                folder.parent/('dual-'+profile)/'root-phone.apfs',path])
    assert read('dawn','/etc/inject.conf')==read('tempo','/etc/inject.conf')
    assert b'PKX-WALL png ' in read('dawn','/lib/libpagani-poster.dylib')
    assert b'PKX-WALL png ' not in read('tempo','/lib/libpagani-poster.dylib')
    kernel=folder.parents[1]/'driver-check/gx-adaptive-dawn/xnu-pagani-a830.kernel'
    assert b'WALL png ' in kernel.read_bytes()
    print('PASS pinned Tempo binaries, unchanged client list, format probe and numeric kernel reader')


if __name__=='__main__':
    window_test()
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)
        probes(d)
        check_startup(d)
        verify_image()
        packed(d,'dawn')
