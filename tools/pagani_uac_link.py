"""Link the unregistered headset sink alongside the PKX110 combined drivers."""
import hashlib
import json
import os
import shlex
import subprocess as sp
from pagani_combo import root,base,obj,out,report,compile_one,digest,scratch,symbols

audio=report/"audio"
cfg=json.loads((report/"combo.json").read_text())
assert cfg["linked"] and not cfg["activated"] and not cfg["shared_ufs_vote"]
previous=next(p.parent for p in scratch.glob("combo-*/xnu-pagani-combo.unstripped") if digest(p)==cfg["sha256"])
inputs=(previous/"combo.filelist").read_text().splitlines()
src=root/"tools/pagani_uac_sink.c"
sink,rc,text=compile_one(src)
if rc: raise RuntimeError(text)
assert "_hakios_audio_set_sink" in symbols([sink],False)
listing=out/"audio.filelist"
listing.write_text("\n".join(inputs+[str(sink)])+"\n")
cmd=shlex.split((obj/".LDFLAGS").read_text().rstrip("\0\n"))
assert cmd[0]=="xnu-clang++" and cmd[-1]=="-lcc_kext"
cmd[0]=str(base/"deps/host/bin/xnu-clang++")
target=out/"xnu-uac.unstripped"
cmd=cmd[:-1]+["-filelist",str(listing),"lastkerneldataconst.o","lastkernelconstructor.o",
              "nonlto.o","version.o","-o",str(target),cmd[-1]]
cmd+=shlex.split((obj/"mach.development.bcm2837.link/mach.development.bcm2837.linkarchives").read_text())
result=sp.run(cmd,cwd=obj,env=dict(os.environ,XNU_CLANG_DIR="/usr/lib/llvm-21/bin"),
              stdout=sp.PIPE,stderr=sp.STDOUT,text=True)
(audio/"uac-link.log").write_text(result.stdout)
result.check_returncode()
exports=symbols([target])
assert not symbols([target],False)
for name in ("_pagani_uac_get_packet","_pagani_uac_attach","_pagani_uac_detach","_pagani_uac_match",
             "_hakios_audio_set_sink","_annibale_bt_start","_adreno8_init","_pagani_touch_init",
             "_pagani_gauge_init","_pagani_peach_lx_start"):
    assert name in exports,name
record=dict(sha256=digest(target),kernel=str(target),base=cfg["sha256"],linked=True,
            source={name:digest(root/"tools"/name) for name in ("pagani_uac.h","pagani_uac_sink.c")},
            unresolved=[],registered=False,controller_present=False,device_test=False,
            profile="UAC1 full speed synchronous 48000 Hz S16LE stereo; no xHCI transport")
(audio/"uac-link.json").write_text(json.dumps(record,indent=2)+"\n")
print(target,record["sha256"])
