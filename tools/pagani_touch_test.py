"""Exercise the compiled PKX110 protocol and event bridge on a mock bus."""
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import sys

root=Path(__file__).resolve().parents[1]
build=Path(sys.argv[1])/"files"
src=root/"research/remote/UniXNU-OnePlus13T-8c182958/UniXNU-Pagani-Drivers/drivers/PaganiInput"
t=(src/"Test/peripherals.cpp").read_text()
proto=(build/"S3910.c").read_text().replace("#include <libkern/libkern.h>","#include <string.h>")
assert 'memcmp(s->payload+2,"S3910",5)' in proto
driver=(build/"pagani_touch.c").read_text()
assert driver==(root/"tools/pagani_touch.c").read_text()
bridge=driver[driver.index("static uint32_t coord("):driver.index("static void worker(")]
cases=t[:t.index('#include "Buttons.h"')]+'#include "S3910.h"\n'
cases+=t[t.index("struct Tcm {"):t.index("struct MMIO {")]
cases+=t[t.index("static void touch() {"):t.index("// Report 2 field map")]
assert cases.count("id[1]=1;")==2
cases=cases.replace("id[1]=1;",'id[1]=1;memcpy(id.data()+2,"S3910",5);')
cases+="""
enum { HAKIOS_TOUCH_DOWN=1, HAKIOS_TOUCH_MOVE, HAKIOS_TOUCH_UP };
static unsigned count;
static void hakios_touch_post(unsigned type,unsigned id,unsigned x,unsigned y) {
    assert(id==3 && x==65535 && y==0 && type==++count);
}
"""+bridge+"""
int main() {
    touch(); touchV2();
    Tcm other; other.startup(); other.reads[1][4]='X';
    auto s=other.device();
    assert(s3910_start(&s)==-71 && other.writes.empty() && !s.ready);
    s3910_frame prev={}, next={}, empty={};
    next.contact[3]={32767,0,1};
    assert(publish(&prev,&next)==8 && publish(&prev,&next)==8);
    assert(publish(&prev,&empty)==0 && publish(&prev,&empty)==0 && count==3);
    puts("PASS mock S3910 v1/v2, CRC, unknown ID, malformed frames, HakiOS DOWN/MOVE/UP");
}
"""
with TemporaryDirectory() as d:
    tmp=Path(d)
    (tmp/"test.cpp").write_text(cases)
    (tmp/"proto.c").write_text(proto)
    flags=["-Wall","-Wextra","-Werror","-O1","-fsanitize=address,undefined","-fno-sanitize-recover=all","-I",str(build)]
    for cmd in [["cc","-std=c11",*flags,"-c","proto.c"],["c++","-std=c++17",*flags,"test.cpp","proto.o","-o","check"],["./check"]]:
        subprocess.run(cmd,cwd=tmp,check=True)
