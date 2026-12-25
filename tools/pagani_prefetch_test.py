"""Offline tests for the 24B119 prefetch worker and its diagnostics."""
import os
from pathlib import Path
import struct
import subprocess
import tempfile

from pagani_prefetch import ranges, MIB
from pagani_graphics_report import preferences_activation, resource_reads
import pagani_gx as gx

assert gx.driver_profile('prefetch') == 'cadence'
assert gx.driver_folder('prefetch') == 'gx-prefetch'
assert gx.cmdline('prefetch') == gx.cmdline('cadence')
assert 'prefetch' in gx.MANUAL
log = ('PKX-ART warm 0 4/4 bytes=3900000 start=23000 ms=181\n'
       'PKX-ART warm 1 8/9 bytes=7000000 start=23000 ms=320\n'
       'PKX-ART warm 0,0,0,0,0\n')
assert resource_reads(log)['icons']['bytes_read'] == 3100000
dual = log.replace('warm 1 ', 'warm 2 ') + 'PKX-ART warm 1 1/1 bytes=7100000 start=23000 ms=350\n'
assert not resource_reads(dual)
dual = 'PAGANI-TRIAL pkx-resources-128\n' + dual
assert resource_reads(dual)['wallpaper']['bytes_read'] == 3100000
assert resource_reads(dual)['icons']['bytes_read'] == 100000
assert not resource_reads(dual + dual)
assert not resource_reads(log+log)
assert not resource_reads(log.replace('8/9','10/9'))
assert not resource_reads(log.replace('7000000','43000000'))
assert not resource_reads(log.replace('320','100'))
events = ('PKX-ART load 375 85758\nPKX-ART active 375 1 86861\n'
          'PKX-ART active 375 8 153927\nPKX-ART active 551 1 187916\n')
assert [s['load_to_active_ms'] for s in preferences_activation(events)] == [1103]
assert not preferences_activation(events.replace('86861','301000'))
assert not preferences_activation(events.replace('86861','81861'))
assert not preferences_activation(events.replace('375 1','375 8'))
with tempfile.TemporaryDirectory() as name:
    tmp = Path(name)
    file = tmp/'asset'
    file.write_bytes(b'a'*65536 + b'b'*16384)
    assert ranges(file) == [(0,81920)]
    (tmp/'link').symlink_to(file)
    os.mkfifo(tmp/'fifo')
    car = tmp/'Assets.car'
    with car.open('wb') as out:
        out.write(b'BOMStore'+bytes(8)+struct.pack('>4I',4*MIB,256,4*MIB-128,128))
        out.truncate(4*MIB+256)
    assert ranges(car) == [(0,65536),(4*MIB-128,384)]
    with car.open('ab') as out:
        out.truncate(4*MIB)
    try:
        ranges(car)
    except ValueError:
        pass
    else:
        raise AssertionError('invalid table accepted')
    (tmp/'pagani_prefetch_files.inc').write_text(
        '{"asset",0,81920,0},{"missing",0,2,0},{"asset",65536,1,1},')
    (tmp/'test.c').write_text(r'''
#define _POSIX_C_SOURCE 200809L
#include <assert.h>
#include <stdio.h>
static unsigned now,step;
static unsigned pkxArtMS(void) { unsigned t=now; now+=step; return t; }
#define pkxStockLog printf
#include "pagani_prefetch.h"
int main(void) {
    unsigned total=0;
    char b[PKX_CHUNK];
    struct pkxRange r={"asset",0,81920,0};
    assert(pkxReadRange(&r,b,0,&total) && total==81920 && b[0]=='b');
    total=PKX_MAX_READ-1;
    assert(!pkxReadRange(&r,b,0,&total) && total==PKX_MAX_READ-1);
    total=0; step=1500;
    assert(!pkxReadRange(&r,b,0,&total) && total==65536);
    step=now=total=0;
    r.offset=1;
    assert(!pkxReadRange(&r,b,0,&total));
    r.offset=0; r.length=1;
    const char *bad[]={".","missing","link","fifo"};
    for (unsigned i=0;i<4;i++) {
        r.path=bad[i]; assert(!pkxReadRange(&r,b,0,&total) && !total);
    }
    pkxPrefetch(NULL);
}
''')
    subprocess.run([os.environ.get('CC','cc'),'-std=c11','-Wall','-Wextra','-Werror',
                    '-I',str(Path(__file__).resolve().parent),'-I.', 'test.c','-o','test'],
                   cwd=tmp,check=True)
    output=subprocess.check_output(['./test'],cwd=tmp,timeout=5,text=True)
    assert 'warm 0 1/2 bytes=81920' in output and 'warm 1 1/1 bytes=81921' in output
print('prefetch worker and range tests passed')
