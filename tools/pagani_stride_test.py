"""Offline trial readback, numeric console events and cumulative counter checks."""
from pathlib import Path
import hashlib
import json
import struct
import subprocess
import tempfile
import zlib
from pagani_gallery_test import check
from pagani_graphics_report import resource_reads
from pagani_latency_report import parse
from pagani_pack import image, duet, project
from pagani_stride_report import events, launch_report, ROW


def should_fail(fn,data):
    try:
        fn(data)
    except ValueError:
        return
    raise AssertionError('invalid data accepted')


def milestones(tmp):
    lines=[
        'PKX-ART load 351 51770','PKX-ART active 351 1 52500',
        'PKX-ART pulse 53800 51','PKX-ART cost 1 53800 51 151000 50990 50000',
        'PKX-GAL beat 0 85 55900 255 55990','PKX-GAL slow 2 206 83732 3 84614',
        'PKX-ART early 34251','PKX-ART warm 1 61/61 bytes=3086005 start=34251 ms=504',
        'PKX-WALL format Preferences v=3','PKX-WALL used MercuryPosterExtension v=1',
        'PKX-ART launch 331 97504 2091000 1002000 960000','PKX-GAL done 2 204 154988 175001']
    bad=['','PKX-', 'PKX-ART pulse 4294967296 1', 'PKX-ART load 1 2x',
         'PKX-ART cost 0 3', 'PKX-GAL beat 0 12 1 23 -1','PKX-WALL used Other v=1',
         'PKX-WALL used SpringBoard v=4',lines[7].replace('/',' '),
         'PKX-ART early '+'0'*420,'PKX-ART request 0 text', 'PKX-WALL format PosterBoard v=',
         'PKX-ART launch 1 2 3 4','PKX-GAL done 2 204 154988 175001 extra']
    src=tmp/'probe.c'
    src.write_text(r'''
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "pagani_stride_events.h"
int main(void) {
    char line[512];
    while (fgets(line,sizeof(line),stdin)) {
        line[strcspn(line,"\n")]=0;
        uint32_t row[8]={0};
        if (pkx_event_parse(line,row)) {
            row[7]=85150;
            if (fwrite(row,sizeof(row),1,stdout)!=1) return 2;
        }
    }
    return 0;
}
''')
    exe=tmp/'probe'
    subprocess.run(['cc','-Wall','-Wextra','-Werror','-fsanitize=address,undefined','-I',
                    project/'tools',src,'-o',exe],check=True)
    data=subprocess.check_output([exe],input=('\n'.join(lines+bad)+'\n').encode())
    assert events(data)==[(85150,s) for s in lines]
    assert list(launch_report(events(data)))==[
        'Preferences 331 from 97504 ms, elapsed 2091000 us, running 960000 us, runnable off CPU 42000 us, not runnable 1089000 us',
        'PosterBoard 204 callback 154988-175001 ms, delay 20013 ms']
    assert 'no breakdown' in next(launch_report([(1,'PKX-ART launch 1 2 100 99 101')]))
    assert len(events(data[:ROW.size]*192))==192
    assert resource_reads('PAGANI-TRIAL pkx-stride-128\n'+lines[7])['icons']['completed_ranges']==61
    for blob in (data[:-1],data[:ROW.size]*193,bytes(32),ROW.pack(10,5,1,0,0,0,0,67),
                 ROW.pack(9,1,1,1,0,0,0,67),ROW.pack(77,1,1,0,0,0,0,67),
                 ROW.pack(11,32,100,0,100,50,0,101),ROW.pack(12,2,32,7000,7040,0,0,7060)):
        should_fail(events,blob)


def counters():
    def row(ms,v,free,cores,hot):
        return (','.join(map(str,[ms,1,1]+[v]*79+[64,1,1,0,free,cores,hot]))+'\n').encode()
    a=row(30000,140,50000,5,531)
    assert parse(a+row(30250,143,3000,4,520))[1][-3:]==[3000,4,520]
    for b in [row(30250,139,50000,5,536),row(30250,143,1234,9,500),
              row(30250,144,3900,5,1700),a,a[:-5]+b'\n']:
        should_fail(parse,a+b)


def readback(stage):
    folder=project/'private/ios27-24B119/build/full-128'/('dual-'+stage)
    meta=json.loads((folder/'lab.json').read_bytes())
    data=(folder/'dual-lab-300s.img').read_bytes()
    assert hashlib.sha256(data).hexdigest()==meta['sha256']
    raw=zlib.decompress(data[2048:2048+struct.unpack_from('<I',data,8)[0]],31)
    config=duet.CONFIG.unpack_from(raw,duet.CONFIG_AT)
    assert config[:2]==(b'ODCF',1) and config[4]==80<<20
    start=config[2]
    assert f'pkx-{stage}-128'.encode() in raw[:start]
    entries=dict(image.payload_entries(raw[start:start+meta['payload_bytes']]))
    assert {k:hashlib.sha256(v).hexdigest() for k,v in entries.items()}==meta['entries']
    args=entries['cmdline'].rstrip(b'\0').decode().split()
    if stage in ('stride','handoff','relay','frames','flow','signal','pulse','tempo','glide','dawn'):
        assert b'PKX stop time=' in entries['loader.efi']
        assert b'pkx_stride_info' in entries['kernel'] and b'pkx_stride_events' in entries['kernel']
        lib=subprocess.check_output(['/tmp/ios27-24B119/bin/apfs-tool','cat',
                                     folder/'root-phone.apfs','/lib/libpagani-home.dylib'])
        for s in (b'kern.pkx_stride_info',b'kern.pkx_stride_events',b'hw.activecpu',
                  b'hw.thermal.hottest',f'pkx-{stage}events-v1.bin'.encode()):
            assert s in lib
        assert b'pkx-early-v1.csv' not in lib
        if stage in ('frames','flow','signal','pulse','tempo','glide','dawn'):
            assert b'pkx_frame_times' in entries['kernel']
            assert b'kern.pkx_frame_times' in lib and f'pkx-{stage}-motion-v1.bin'.encode() in lib
            assert b'pkx-relay-v1.csv' not in lib and b'PKX-GAL done ' in lib
    return [arg for arg in args if not arg.startswith('epoch=')]


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as d:
        milestones(Path(d))
    counters()
    before,after=readback('early'),readback('stride')
    assert before.count('cpus=4')==1 and after==['cpus=5' if x=='cpus=4' else x for x in before]
    assert {'bootcpu=2','thermal=1','ufs_native=0','loader_return_after=300'}<=set(after)
    check('stride')
    print('PASS numeric milestone schema, malformed records, variable gauges, five-core boot payload')
