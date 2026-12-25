"""Host-only regression checks for the PKX110 early one-shot image."""
from pathlib import Path
import re
import struct
import subprocess
import tempfile

from pagani_early import resources, catalog_parts
from pagani_prefetch import plan
from pagani_gallery import journal
from pagani_gallery_test import check
from pagani_graphics_report import resource_reads


def test_worker(tmp):
    (tmp/'a').write_bytes(bytes(81920))
    (tmp/'pagani_prefetch_files.inc').write_text(
        '{"a",0,1,0},{"a",1,2,2},{"a",0,81920,1},')
    (tmp/'test.c').write_text(r'''
#define _POSIX_C_SOURCE 200809L
#define PKX_GALLERY 1
#define PKX_EARLY 1
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
static unsigned now, calls;
static unsigned pkxArtMS(void) { return now; }
#define pkxStockLog printf
#define DISPATCH_QUEUE_PRIORITY_DEFAULT 0
static int dispatch_get_global_queue(int q, int flags) { assert(!q && !flags); return 1; }
static void dispatch_async_f(int queue,void *ctx,void (*fn)(void *)) {
    assert(queue==1 && (uintptr_t)ctx==1);
    ++calls;
    fn(ctx);
}
#include "pagani_prefetch.h"
#include "pagani_early.h"
int main(void) {
    now=25000; pkxPrefetch(NULL); assert(calls==0);
    pkxCheckEarly(33999); assert(!calls);
    now=34000; pkxCheckEarly(now); pkxCheckEarly(35000); assert(calls==1);
    struct pkxRange r={"a",0,81920,1};
    now=36199; assert(!pkxExpired(&r,34000));
    now=36200; assert(pkxExpired(&r,34000));
    now=42000; assert(pkxExpired(&r,41998)); pkxPrefetch((void *)(uintptr_t)1);
    r.stage=0; assert(!pkxExpired(&r,41998));
    assert(pkx_newer_slot(1,15,2,12,16));
    assert(!pkx_newer_slot(1,15,1,12,16));
    assert(!pkx_newer_slot(1,15,2,12,15));
    assert(!pkx_newer_slot(1,15,2,16,16));
    assert(!pkx_newer_slot(1,15,2,0,16));
    assert(!pkx_newer_slot(1,UINT32_MAX,2,13,1));
}
''')
    subprocess.run(['cc','-Wall','-Wextra','-Werror','-std=c11','-I.', '-I',
                    str(Path(__file__).resolve().parent),'test.c','-o','test'],cwd=tmp,check=True)
    log=subprocess.check_output(['./test'],cwd=tmp,text=True,timeout=3)
    assert log.count('warm 1 ')==2 and log.count('early ')==1
    for item in ('warm 2 1/1 bytes=3', 'warm 1 1/1 bytes=81920', 'warm 1 0/1 bytes=0'):
        assert item in log


def test_resources(tmp):
    tree=Path('/tmp/ios27-24B119/pagani-full-i8ywg2g3/tree')
    entries=resources(tree,[r for r in plan(tree) if r[3]==1])
    assert len(entries)==61 and sum(n for _,_,n,_ in entries)==3086005
    for name,offset,size,stage in entries:
        assert stage==1 and 0<=offset<offset+size<=(tree/name[1:]).stat().st_size
    catalog=tmp/'test.car'
    catalog.write_bytes(b'BOMStore'+bytes(8)+struct.pack('>4I',131072,32,131008,48)+bytes(131072))
    assert catalog_parts(catalog)==[(0,16384),(114688,16416)]
    catalog.write_bytes(catalog.read_bytes()[:-1])
    try:
        catalog_parts(catalog)
    except ValueError:
        pass
    else:
        raise AssertionError('truncated index accepted')
    def verify(_,old,new):
        if old.startswith('unsigned remaining'):
            sizes=list(map(int,re.findall(r'\d+',new)))
            assert len(sizes)==36 and sum(sizes)<=13500 and sizes[-1]==530
        else:
            assert 'HAS("PKX-GAL slow ")' in new
    journal(None,verify,early=True)
    log=('PAGANI-TRIAL pkx-early-128\nPKX-ART warm 0 1/4 bytes=3012824 start=25616 ms=3606\n'
         'PKX-ART warm 1 61/61 bytes=3086005 start=34251 ms=504\n')
    assert resource_reads(log)['icons']['bytes_read']==3086005


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as folder:
        test_worker(Path(folder))
        test_resources(Path(folder))
    print('PASS prefetch timing, duplicate submission checks, stock name tables and index bounds')
    check('early')
