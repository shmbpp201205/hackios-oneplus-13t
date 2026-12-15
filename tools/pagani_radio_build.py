"""Cross-compile radio components separately. No device access or runtime activation."""
from pathlib import Path
import hashlib
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
source = root/"research/remote/dodge-radio-6d82333/xnu/files"
out = Path(tempfile.mkdtemp(prefix="radio-build-",dir="/tmp/ios27-24B119"))
tree=out/"files"
report=root/"private/ios27-24B119/build/driver-check"
base=Path((root/"private/wsl-builddir.txt").read_text().strip())
obj=base/"xnu/BUILD/obj/DEVELOPMENT_ARM64_BCM2837"
sys.path.insert(0,str(root/"upstream/hackios-oneplus-13/tools"))
from patch_dodge_radio import bluetooth, change

inventory=json.loads((report/"firmware.json").read_text())
assert inventory["android"]=="PKX110_15.0.2.101(CN01)"
assert inventory["radio_digest"]=="dc9d483831bf58f6e2fc76b9b14dfa8eb0796426b23f3edc84d641fbc56c5d24"
assert inventory["bluetooth"]=="ganges" and inventory["product"]==33 and inventory["wlan"]=="17cb:110e"
for name,info in inventory["files"].items():
    data=(report/"firmware"/name).read_bytes()
    assert len(data)==info["bytes"] and hashlib.sha256(data).hexdigest()==info["sha256"]
    if name in ("gngbtfw20.mbn","amss20.bin"): assert data.startswith(b"\x7fELF\x01\x01\x01")
assert inventory["files"]["amss20.bin"]["bytes"]==6824000
assert inventory["files"]["gngbtfw20.mbn"]["bytes"]==228848
shutil.copytree(source,tree)
dev=tree/"bsd/dev"
bt=dev/"annibale"
mhi=dev/"mhi"
bridge=tree/"iokit/Kernel/AnnibaleBT.cpp"
# Bring in only the UART service from the reference translation unit.
text=bridge.read_text()
text=text[:text.index('class IOMedia :')]+text[text.index('static AnnibaleBT * gAnnibaleBT;'):text.index('static AppleAPFSVolume *')]
text=text.replace('static AnnibaleDisk * gAnnibaleDisk;','')
text=text.replace('\tif (gAnnibaleDisk == NULL) {\n\t\tAnnibaleDiskStart(0);\n\t}\n','')
assert 'gAnnibaleDisk' not in text and 'AnnibaleDiskStart(0)' not in text
bridge.write_text(text)
change(bridge,'bt_publish(bt, platform, "bluetooth")','bt_publish(bt, platform, "marconi-bt")')
change(bridge,"published IOKit service 'bluetooth'","published IOKit service 'marconi-bt'")
bluetooth(bt/"annibale_bt_hci.c")
shutil.copy2(root/"tools/pagani_radio_layout.h",bt)
change(bt/"annibale_bt_hci.c",'#include "annibale_bt_private.h"',
       '#include "annibale_bt_private.h"\n#include "pagani_radio_layout.h"')
change(bt/"annibale_bt_hci.c","if (!nvm_edits(data, size, edit, &edits)) {",
       "if (!pagani_ganges_nvm(data, size) || !nvm_edits(data, size, edit, &edits)) {")
# Do not copy the donor's Bluetooth address into the controller.
path=bt/"annibale_bt_hci.c"
text=path.read_text()
i=text.index("} else if (id == NVM_TAG_BD_ADDR")
j=text.index("\n\t\ti += 12 + len;",i)
path.write_text(text[:i]+"}"+text[j:])
support=out/"pagani_radio_support.c"
support.write_text(r'''
#include <libkern/libkern.h>
#include <sys/sysctl.h>
#include <sys/systm.h>
#include "mhi_pcie_private.h"
SYSCTL_NODE(_kern, OID_AUTO, annibale, CTLFLAG_RD | CTLFLAG_LOCKED, 0, "HakiOS radio state");
int mhi_pcie_say(const char *format, ...) {
    char buf[256];
    va_list args;
    va_start(args, format);
    int n=vsnprintf(buf,sizeof(buf),format,args);
    va_end(args);
    printf("%s",buf);
    return n;
}
''')
sources=[support,mhi/"mhi_boot.c",bt/"annibale_bt_hci.c",bt/"annibale_bt_uart.c",
         bt/"annibale_bt_ios.c",bridge]
log=""
objects=[]
for src in sources:
    spec="iokit/DEVELOPMENT/MiniIOMobileFramebuffer.cpo.json" if src.suffix==".cpp" else "bsd/DEVELOPMENT/adreno.o.json"
    entry=json.loads((obj/spec).read_text().strip().rstrip(","))
    args=entry["arguments"]
    args[args.index(entry["file"])]=str(src)
    dest=out/(src.stem+".o")
    args[args.index("-o")+1]=str(dest)
    for flag in ("-MF","-MJ","-MT","-MQ","-dependency-file","-serialize-diagnostics"):
        while flag in args:
            n=args.index(flag)
            del args[n:n+2]
    args=[v for v in args if v not in ("-MD","-MMD","-MP")]
    args+=["-I"+str(mhi),"-I"+str(bt),"-Dannibale_image_file=hakios_image_file","-ferror-limit=8"]
    proc=subprocess.run(args,cwd=entry["directory"],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
    log+=src.name+" "+("compiled" if not proc.returncode else "failed")+"\n"+proc.stdout
    if not proc.returncode: objects.append(dest)
(report/"radio-compile.log").write_text(log)
print(out, len(objects),"/",len(sources),"compiled")
print("\n".join(line for line in log.splitlines() if "error:" in line)[:1200])
if len(objects)!=len(sources): raise SystemExit(1)
def symbols(paths):
    lines=subprocess.check_output(["llvm-nm","-g",*paths],text=True).splitlines()
    undefined=set()
    defined=set()
    for row in lines:
        parts=row.split()
        if len(parts)>=2:
            (undefined if parts[-2]=="U" else defined).add(parts[-1])
    return defined,undefined
defined,undefined=symbols(objects)
supplied=set(subprocess.check_output(["llvm-nm","-j",report/"xnu-pagani-a830.unstripped"],text=True).splitlines())
missing=sorted(undefined-defined-supplied)
record=dict(compiled=[p.name for p in sources],unresolved=missing,linked=False,activated=False)
(report/"radio-objects.json").write_text(json.dumps(record,indent=2)+"\n")
print("unresolved against candidate:",missing[:20])
if missing: raise SystemExit(1)
candidate=json.loads((report/"integrated.json").read_text())
directories=[d for d in out.parent.glob("sm8750-*") if (d/candidate["file"]).exists()
             and hashlib.sha256((d/candidate["file"]).read_bytes()).hexdigest()==candidate["sha256"]]
if not directories: raise ValueError("Rebuild Adreno objects first")
listing=out/"radio.filelist"
listing.write_text((directories[0]/"integrated.filelist").read_text()+"".join(str(f)+"\n" for f in objects))
cmd=shlex.split((obj/".LDFLAGS").read_text().rstrip("\0\n"))
assert cmd[0]=="xnu-clang++" and cmd[-1]=="-lcc_kext"
cmd[0]=str(base/"deps/host/bin/xnu-clang++")
target=out/"xnu-pagani-radio.unstripped"
cmd=cmd[:-1]+["-filelist",str(listing),"lastkerneldataconst.o","lastkernelconstructor.o",
              "nonlto.o","version.o","-o",str(target),cmd[-1]]
cmd+=shlex.split((obj/"mach.development.bcm2837.link/mach.development.bcm2837.linkarchives").read_text())
r=subprocess.run(cmd,cwd=obj,env=dict(os.environ,XNU_CLANG_DIR="/usr/lib/llvm-21/bin"),
                 stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
(report/"radio-link.log").write_text(r.stdout)
print(r.stdout[-1000:])
r.check_returncode()
names=subprocess.check_output(["llvm-nm","-j",target],text=True).splitlines()
for symbol in ("_AnnibaleBTStart","_annibale_bt_start","_mhi_bhie_table","_adreno8_init"):
    assert names.count(symbol)==1,symbol
assert "_AnnibaleDiskStart" not in names
shutil.copy2(target,report/target.name)
record.update(linked=True,sha256=hashlib.sha256(target.read_bytes()).hexdigest(),
              notes="Ganges UART/HCI, iOS bridge and MHI table helpers. No Wi-Fi stack, power sequencing or device launch.")
(report/"radio-objects.json").write_text(json.dumps(record,indent=2)+"\n")
