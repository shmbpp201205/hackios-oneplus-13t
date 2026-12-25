"""Host-only APFS check of the D83 audio components absent from the small image."""
from pathlib import Path
import hashlib
import importlib.util
import json
import os
import plistlib
import subprocess as sp
import sys
import tempfile

project=Path(__file__).resolve().parents[1]
repo=project/"upstream/hakios-xnu-kernel"
ios=Path("/tmp/ios27-24B119")
firmware=plistlib.loads((ios/"BuildManifest.plist").read_bytes())
assert firmware["ProductBuildVersion"]=="24B119" and firmware["SupportedProductTypes"]==["iPhone16,1"]
dest=Path(tempfile.mkdtemp(dir=ios,prefix="headset-"))
tree=dest/"root"
jobs=dest/"jobs"
jobs.mkdir()
tree.mkdir(mode=0o755)
os.environ.update(IOS=str(ios),WORK=str(tree),PACSTRIP=str(ios/"bin/pacstrip"),
                  PAGANI_HEADSETS="1",LAUNCHDAEMONS=str(jobs),ALLOW="audio bluetooth")

def load(name):
    spec=importlib.util.spec_from_file_location(name,repo/f"darwin/tools/{name}.py")
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

select=load("select-system")
image=load("mkimage26")
image.PRUNE=True
root=ios/"rootfs"
labels=["com.apple."+x for x in ("usbaudiod","bluetoothaudiod","bluetoothd","audiomxd")]
sp.run([sys.executable,repo/"userland/userland/mkjobs.py",ios/"job-input/rootfs",jobs,*labels],check=True)
files=set()
executables=set()
for item in ("HAL/BTAudioHALPlugin.driver","HAL/usbaudiodxpc.driver","usbaudio.bundle"):
    folder=root/"System/Library/Audio/Plug-Ins"/item
    info=plistlib.loads((folder/"Info.plist").read_bytes())
    if item=="usbaudio.bundle":
        # The D83 bundle advertises "usbaudio", but the actual daemon is
        # usbaudiod. Follow Apple's launchd job and verify the source listing.
        job=plistlib.loads((jobs/"com.apple.usbaudiod.plist").read_bytes())
        executable=root/job["ProgramArguments"][0].lstrip("/")
        assert executable==folder/"usbaudiod" and info["CFBundleIdentifier"]==job["Label"]
        assert "Path = "+executable.relative_to(root).as_posix()+"\n" in (ios/"listing.txt").read_text()
    else:
        executable=folder/info["CFBundleExecutable"]
    executables.add(executable.relative_to(root).as_posix())
    for path in folder.rglob("*"):
        if path.is_symlink() or not path.is_file():
            continue
        rel=path.relative_to(root).as_posix()
        if select.wanted_file(rel,path.stat().st_size) and not image.pruned(rel):
            files.add(rel)
assert executables<=files
for label in labels:
    job=jobs/(label+".plist")
    data=plistlib.loads(job.read_bytes())
    assert data["Label"]==label
    path=(data.get("Program") or data["ProgramArguments"][0]).lstrip("/")
    assert (root/path).is_file() and ".." not in Path(path).parts
    files.add(path)
    executables.add(path)
    target=tree/"System/Library/LaunchDaemons"/job.name
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_bytes(job.read_bytes())
for rel in sorted(files):
    image.place((rel,str(root/rel)))
image.write_job_cache(str(jobs))
cache="System/Library/xpc/launchd.plist"
items=plistlib.loads((tree/cache).read_bytes())["LaunchDaemons"]
assert set(items)=={f"/System/Library/LaunchDaemons/{n}.plist" for n in labels}
package=dest/"audio-test.apfs"
sp.run([sys.executable,image.APFS,"-z","-o",package,"System="+str(tree)],check=True)
sp.run([ios/"local/usr/sbin/apfsck",package],check=True)
digests={}
for item in sorted(tree.rglob("*")):
    if not item.is_file():
        continue
    rel=item.relative_to(tree).as_posix()
    if rel in executables:
        assert os.access(item,os.X_OK)
    body=sp.check_output([ios/"bin/apfs-tool","cat",package,"/"+rel])
    assert body==item.read_bytes(),rel
    digests[rel]=hashlib.sha256(body).hexdigest()
report=project/"private/ios27-24B119/build/driver-check/headsets.json"
report.write_text(json.dumps(dict(build="24B119",host_only=True,installed=False,playback_tested=False,
                   files=digests,programs=sorted(executables),jobs=labels),indent=2)+"\n")
print("APFS readback OK",len(digests),"files,",len(executables),"executables,",len(labels),"jobs")
