"""Use the trial's own XNU and D83 identity on the original read-only DSU image."""
import hashlib
import os
import re
import sys
from pathlib import Path
from pagani_pack import work, project, duet, image, build_loader

run=Path(sys.argv[1]).resolve(strict=True)
if os.environ.get("PKX_RAM_BUILD")=="1":
    parent=Path("/dev/shm")/("pagani-24B119-"+str(os.getuid()))
    if run.parent!=parent or any(p.stat().st_uid!=os.getuid() or p.stat().st_mode&0o077
                                 for p in (parent,run)):
        raise ValueError("Invalid temporary RAM directory")
elif run.parent!=work:
    raise ValueError("Invalid work directory")
if not re.fullmatch(r"overlay\.[A-Za-z0-9]{8}",run.name):
    raise ValueError("Invalid overlay name")
driver=project/"private/ios27-24B119/build/driver-check/power/xnu-pagani-a830.kernel"
kernel=driver.read_bytes()
identity=(work/"identity.bin").read_bytes()
assert hashlib.sha256(kernel).hexdigest()=="ceabbb44c411921f18d37b6d3e07124fbbb64ebfefe27e559a7b56c9648d367f"
assert hashlib.sha256(identity).hexdigest()=="4ba23a995e9409554bb5bcc9f3f348053318dca9a931ae0a1e53af35ed063a83"
loader = work/"test/qemu.efi"
limit = 64 << 20
if (run/"root/bin/pkx_draw").is_file():
    limit = 80 << 20
    loader = run/"qemu.efi"
    build_loader(loader, ["-DHAKIOS_QEMU_RAMFB","-DPAYLOAD_MAX_SIZE=0x05000000ULL"])
entries=[("loader.efi",loader.read_bytes()),("kernel",kernel),
         ("ramdisk",(run/"root-virt.apfs").read_bytes()),("identity",identity)]
args=("cpus=2 console_screen=0 virtio_blk=1 rd=md0 launchd_unsecure_cache=1 "
      "gpu=0 metal=0 ufs=0 thermal=0 wifi=0 bt=0 bl_trace=1 applog=1 "
      "caenv=CA_DISABLE_ASYNCHRONOUS=1 loader_return_after=300")
payload=image.payload(entries,args)
assert all(dict(image.payload_entries(payload))[k]==v for k,v in entries)
assert len(payload)<=limit-4096
qemu=duet.configure((work/"test/qemu.bin").read_bytes(),None,len(payload),uart=0x09000000,payload_max=limit)+payload
(run/"qemu-overlay.kernel").write_bytes(qemu)
print("QEMU overlay",hashlib.sha256(qemu).hexdigest(),flush=True)
