"""Generate a QEMU-only payload from the combined link. No Android boot image."""
import json
import hashlib
import subprocess
import sys
from pathlib import Path

from pagani_pack import work, project, duet, image

report = project / "private/ios27-24B119/build/driver-check"
base = Path((project / "private/wsl-builddir.txt").read_text().strip())
kernel = report / "xnu-pagani-combo.unstripped"
cfg = json.loads((report / "combo.json").read_text())
assert cfg["linked"] and not cfg["activated"] and not cfg["unresolved"]
assert hashlib.sha256(kernel.read_bytes()).hexdigest() == cfg["sha256"]
target = work / "test/xnu-combo"
experiment = Path(sys.argv[1]).resolve(strict=True) if len(sys.argv)>1 else None
if experiment:
    assert experiment.parent==work and experiment.name.startswith("headsets-system.")
    target=experiment/"xnu-combo"
subprocess.run([base / "deps/host/bin/strip", "-S", "-o", target, kernel], check=True)
assert not subprocess.check_output(["llvm-nm", "-u", target], text=True).strip()
control = [("loader.efi", (work / "test/qemu.efi").read_bytes()),
           ("kernel", target.read_bytes()), ("ramdisk", ((experiment/"root-audio-qemu.apfs") if experiment else (work / "root-qemu.apfs")).read_bytes()),
           ("identity", (work / "identity.bin").read_bytes())]
assert hashlib.sha256(control[-1][1]).hexdigest() == "4ba23a995e9409554bb5bcc9f3f348053318dca9a931ae0a1e53af35ed063a83"
args = ("cpus=2 console_screen=0 virtio_blk=1 rd=md0 launchd_unsecure_cache=1 "
        "gpu=0 metal=0 ufs=0 thermal=0 wifi=0 bt=0 bl_trace=1 applog=1 loader_return_after=90")
if experiment:
    args += " caenv=CA_DISABLE_ASYNCHRONOUS=1"
payload = image.payload(control, args)
assert dict(image.payload_entries(payload))["kernel"] == target.read_bytes()
qemu = duet.configure((work / "test/qemu.bin").read_bytes(), None, len(payload), uart=0x09000000) + payload
((experiment/"qemu-combo.kernel") if experiment else (work/"test/qemu-combo.kernel")).write_bytes(qemu)
print("QEMU", hashlib.sha256(qemu).hexdigest(), "XNU", hashlib.sha256(target.read_bytes()).hexdigest())
