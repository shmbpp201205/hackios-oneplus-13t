"""Prepare read-only mount trees for the existing PKX110 system. Host only."""
from pathlib import Path
import hashlib
import importlib.util
import json
import os
import plistlib
import shutil
import subprocess
import sys

project = Path(__file__).resolve().parents[1]
src = project/"upstream/hakios-xnu-kernel"
ios = Path("/tmp/ios27-24B119")
candidate, out = [Path(p).resolve(strict=True) for p in sys.argv[1:]]
assert candidate.parent == ios and candidate.name.startswith("headsets-system.")
assert out.parent == ios and out.name.startswith("overlay.")
assert (project/"private/ios27-24B119/build/driver-check/audio/apfsck.log").read_text().strip() == "APFS-CHECK-PASSED"
old = ios/"pagani-image-tree/System/Library"
new = candidate/"tree/System/Library"
ref = json.loads((project/"private/ios27-24B119/build/driver-check/headsets.json").read_text())

def apfs(image, rel):
    return subprocess.check_output([ios/"bin/apfs-tool","cat",image,"/"+rel])

system = candidate/"system-headsets.apfs"
version = apfs(system,"System/Library/CoreServices/SystemVersion.plist")
assert version == apfs(ios/"system-pagani.apfs","System/Library/CoreServices/SystemVersion.plist")
assert plistlib.loads(version)["ProductBuildVersion"] == "24B119"
assert plistlib.loads(version)["ProductVersion"] == "27.2"
for rel in ref["programs"]:
    body = apfs(system,rel)
    assert body == (candidate/"tree"/rel).read_bytes() and hashlib.sha256(body).hexdigest()==ref["files"][rel]
for label in ref["jobs"]:
    rel = "System/Library/LaunchDaemons/"+label+".plist"
    assert apfs(system,rel)==(candidate/"tree"/rel).read_bytes()
cache = "System/Library/xpc/launchd.plist"
a,b = [plistlib.loads(apfs(image,cache)) for image in (ios/"system-pagani.apfs",system)]
before,after = (x.pop("LaunchDaemons") for x in (a,b))
assert a==b
jobs = "/System/Library/LaunchDaemons/"
usb = jobs+"com.apple.usbaudiod.plist"
assert after.keys()-before.keys()=={usb} and before.keys()<=after.keys()
assert [k for k in before if before[k]!=after[k]]==[jobs+"com.apple.bluetoothd.plist"]
for label in ref["jobs"]:
    name = jobs+label+".plist"
    assert after[name] == plistlib.loads((candidate/"tree"/name[1:]).read_bytes())

tree = out/"root"
template = ios/"offscreen.4Ej7s4Qc/root"
shutil.copytree(template,tree,symlinks=True)
for rel in ("etc/inject.conf","lib/libhakios.dylib","sbin/init","etc/rc","sbin/launchd"):
    assert (tree/rel).read_bytes()==apfs(ios/"root-offscreen.apfs",rel)
plugin=tree/"lib/HakiosAudio.driver"
plugin.mkdir()
for name in ["Info.plist","HakiosAudio"]:
    (plugin/name).write_bytes(apfs(candidate/"root-audio.apfs","lib/HakiosAudio.driver/"+name))
(plugin/"HakiosAudio").chmod(0o755)
mounts = ["Audio/Plug-Ins","LaunchDaemons","xpc","UserNotifications/Bundles"]
for sub in mounts:
    assert (old/sub).is_dir() and not (old/sub).is_symlink()
    shutil.copytree(new/sub,tree/"overlay"/sub,symlinks=True)
assert os.readlink(tree/"overlay/Audio/Plug-Ins/HAL/HakiosAudio.driver")=="/hakios/lib/HakiosAudio.driver"
os.environ.update(IOS=str(ios),WORK=str(out/"alert"),PACSTRIP=str(ios/"bin/pacstrip"))
spec = importlib.util.spec_from_file_location("mkimage",src/"darwin/tools/mkimage26.py")
mk = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mk)
mk.PRUNE = False
for basename in ("com.apple.safetyalerts.gen.bundle","com.apple.safetyalerts.bundle","com.apple.safetyalerts.aw.bundle"):
    rel = Path("System/Library/UserNotifications/Bundles")/basename
    directory = ios/"rootfs"/rel
    for path in directory.rglob("*"):
        assert not path.is_symlink()
        if path.is_file():
            mk.place((path.relative_to(ios/"rootfs").as_posix(),str(path)))
        elif path.is_dir():
            (out/"alert"/path.relative_to(ios/"rootfs")).mkdir(exist_ok=True,parents=True)
    shutil.copytree(out/"alert"/rel,tree/"overlay/UserNotifications/Bundles"/basename)
checks=["Audio/Plug-Ins/HAL/BTAudioHALPlugin.driver/BTAudioHALPlugin",
        "Audio/Plug-Ins/HAL/usbaudiodxpc.driver/usbaudiodxpc",
        "Audio/Plug-Ins/HAL/HakiosAudio.driver/HakiosAudio",
        "Audio/Plug-Ins/usbaudio.bundle/usbaudiod",
        "UserNotifications/Bundles/com.apple.safetyalerts.gen.bundle/safetyAlertsSettings.loctable",
        "LaunchDaemons/com.apple.usbaudiod.plist","xpc/launchd.plist"]
stage = (src/"init/stage0dsu.c").read_text()
anchor = '\t\texecve(init_argv[0], init_argv, envp);'
assert stage.count(anchor)==1
code = []
for sub in mounts:
    code.append(f'\t\tif (mount("bindfs","/System/Library/{sub}",MNT_RDONLY,(void *)"/hakios/overlay/{sub}")) '
                f'{{ printf("stage0dsu: bind {sub} failed %d\\n",errno); goto out; }}')
code.append("\t\tstruct stat st;")
for sub in checks:
    path = plugin/"HakiosAudio" if "/HakiosAudio.driver/" in sub else tree/"overlay"/sub
    code.append(f'\t\tif (stat("/System/Library/{sub}",&st) || (st.st_mode&S_IFMT)!=S_IFREG || st.st_size!={path.stat().st_size}) '
                f'{{ printf("stage0dsu: stat {sub} failed\\n"); goto out; }}')
code.append('\t\tprintf("stage0dsu: PKX110 24B119 overlay 4 ro mounts 7 files verified\\n");')
stage = stage.replace(anchor,"\n".join(code)+"\n"+anchor).replace("\treboot(0x08","out:\n\treboot(0x08")
(out/"phone.c").write_text(stage)
(out/"virt.c").write_text(stage.replace("/dev/ufs_dsu","/dev/rvblk0"))
print("Verified 27.2 system, six audio executables, four launch jobs, cache and original bootstrap")
