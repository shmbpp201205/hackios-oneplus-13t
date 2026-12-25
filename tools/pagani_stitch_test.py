"""Host-only regression test. Pass the pinned K90 userland-driver source directory."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from pagani_stitch import compact


def run(src):
    with tempfile.TemporaryDirectory() as work:
        dest=Path(work)
        for part in ("diag","stitch","device"):
            name=f"annibalemetal_{part}.inc"
            shutil.copyfile(src/name,dest/name)
        compact(dest)
        header=r'''
#include <stdlib.h>
#include <stdio.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <string.h>
#include <assert.h>
static _Atomic int rw_audit_wanted_frame=-1;
static _Atomic bool rw_audit_active=false;
static unsigned lookups,notify;
static const char *setting;
static void rw_audit_setup_notify(void) { ++notify; }
static const char *probe_env(const char *name) {
    assert(!strcmp(name,"ANNIBALE_AUDIT_FRAME"));
    ++lookups;
    return setting;
}
#define getenv probe_env
'''
        body=r'''
int main(void) {
    for(unsigned i=1;i<=10000;i++) assert(!rw_audit_frame_active(i));
    assert(notify==10000);
    assert(lookups==EXPECTED);
    atomic_store(&rw_audit_active,true);
    assert(rw_audit_frame_active(10001));
    atomic_store(&rw_audit_active,false);
    assert(!rw_audit_frame_active(10001));
    setting="67";
    atomic_store(&rw_audit_wanted_frame,-1);
    assert(!rw_audit_frame_active(66));
    assert(rw_audit_frame_active(67));
    assert(!rw_audit_frame_active(68));
    setting="all";
    atomic_store(&rw_audit_wanted_frame,-1);
    assert(rw_audit_frame_active(300));
    assert(rw_audit_frame_active(301));
    return 0;
}
'''
        for folder,n in ((src,10000),(dest,1)):
            s=(folder/"annibalemetal_diag.inc").read_text()
            start=s.index("static bool\nrw_audit_frame_active(unsigned commit)")
            function=s[start:s.index("\n}",start)+2]
            binary=dest/"probe"
            subprocess.run(["cc","-std=c11","-Wall","-Wextra","-Werror","-O2",
                            "-DEXPECTED="+str(n),"-x","c","-","-o",str(binary)],
                           input=(header+function+body).encode(),check=True)
            subprocess.run([binary],check=True)
        print("PASS native audit selector, inactive lookups 10000 -> 1, notifications, single frame and all")


if __name__=="__main__":
    run(Path(sys.argv[1]))
