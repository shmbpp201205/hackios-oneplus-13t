"""Exercise the startup-only display gate and the four-core recovery payload."""
from pathlib import Path
import subprocess
import tempfile
from pagani_gallery_test import check
from pagani_latency_report import parse
from pagani_stride_test import project, readback, should_fail


def logic(tmp):
    src=tmp/'handoff.cpp'
    src.write_text(r'''
#include <stdint.h>
#include <assert.h>
#include "pagani_handoff.h"
static uint8_t frame[2640*4864];
int main() {
    assert(pkx_boot_window(3,3,0,28746000,0,1));
    assert(pkx_boot_window(4,3,1,29004000,0,0));
    assert(!pkx_boot_window(5,3,2,29004001,0,0));
    assert(!pkx_boot_window(3,3,0,35000000,0,1));
    assert(!pkx_boot_window(3,3,0,28746000,1000,1));
    assert(!pkx_boot_window(3,3,0,28746000,0,0));
    assert(!pkx_boot_window(4,3,0,28746000,0,1));
    assert(!pkx_boot_window(0,0,0,28746000,0,1));
    assert(!pkx_boot_window(6,6,0,28746000,0,1));
    assert(pkx_boot_match(362,0xd0609a1d57919c28ULL));
    assert(!pkx_boot_match(362,0xd0609a1d57919c29ULL));
    assert(!pkx_boot_match(361,0xd0609a1d57919c28ULL));
    assert(!pkx_boot_pixels(nullptr,1216,2640,4864));
    assert(!pkx_boot_pixels(frame,1216,2640,4860));
    assert(!pkx_boot_pixels(frame,1216,2640,4864));
    for (unsigned i=0;i<sizeof(frame);i++) frame[i]=255;
    assert(!pkx_boot_pixels(frame,1216,2640,4864));
}
''')
    exe=tmp/'gate'
    subprocess.run(['c++','-std=c++17','-Wall','-Wextra','-Werror','-fsanitize=undefined,address',
                    '-I',project/'tools',src,'-o',exe],check=True)
    subprocess.run([exe],check=True)


def counters():
    def row(t,held,bytes_,hint):
        return (','.join(map(str,[t,1,1]+[0]*79+[5,2,0,2,370000,4,413,held,bytes_,1,382,0,hint]))+'\n').encode()
    a=row(29004,2,4096,255)
    assert parse(a+row(30000,2,8192,2))[1][89:95]==[2,8192,1,382,0,2]
    for b in [row(30000,3,8192,0),row(30000,1,8192,0),row(30000,2,0,2),row(30000,2,8192,256)]:
        should_fail(parse,a+b)


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        logic(Path(tmp))
    counters()
    args=readback('handoff')
    assert args==readback('early')
    assert {'cpus=4','bootcpu=2','thermal=1','ufs_native=0','loader_return_after=300'}<=set(args)
    check('handoff')
    print('PASS early logo guards, counters, full four-core boot arguments and guest assets')
