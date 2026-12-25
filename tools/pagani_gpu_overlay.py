"""Build a separate RAM tree with the four stock PKX110 GPU firmware files."""
from pathlib import Path
import hashlib
import json
import shutil
import tempfile

root=Path(__file__).resolve().parents[1]
check=root/"private/ios27-24B119/build/driver-check"
ios=Path("/tmp/ios27-24B119")
ref=ios/"overlay.f3eigu3j"
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(ref/"root-phone.apfs")=="7afd37834b71e30a1734330421e3b0442ce2cd4b95b359539691c11d35f5d381"
out=Path(tempfile.mkdtemp(prefix="overlay.",dir=ios))
tree=out/"root"
shutil.copytree(ref/"root",tree,symlinks=True)
facts=json.loads((check/"firmware.json").read_text())
assert facts["android"]=="PKX110_15.0.2.101(CN01)"
(tree/"fw").mkdir()
markers=[]
for suffix in ("gmu.bin","sqe.fw","aqe.fw","zap.mbn"):
    name="gen80000_"+suffix
    src=check/"firmware"/name
    entry=facts["files"][name]
    assert entry["source"]=="/vendor/firmware/"+name and entry["sha256"]==sha(src)
    assert entry["bytes"]==src.stat().st_size
    shutil.copyfile(src,tree/"fw"/name)
    assert sha(tree/"fw"/name)==entry["sha256"]
    markers.append(f'\t\tif (stat("/hakios/fw/{name}",&st) || st.st_size!={entry["bytes"]}) goto out;')
markers.append('\t\tprintf("stage0dsu: PKX110 4 stock Adreno firmware files verified by size\\n");')
stage=(ref/"phone.c").read_text()
anchor="\t\texecve(init_argv[0], init_argv, envp);"
assert stage.count(anchor)==1
stage=stage.replace(anchor,"\n".join(markers)+"\n"+anchor)
(out/"phone.c").write_text(stage)
(out/"virt.c").write_text(stage.replace("/dev/ufs_dsu","/dev/rvblk0"))
print(out,flush=True)
