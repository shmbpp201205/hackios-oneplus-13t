"""Validate a paired large-RAM candidate kernel and read-only virtual root.

Host only. QEMU does not exercise the physical GPU, touch controller or panel.
The same complete log supplies the overlay and actual-kernel memory checks.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile

import pagani_gx


ARGS=("cpus=2 console_screen=0 virtio_blk=1 rd=md0 launchd_unsecure_cache=1 "
      "gpu=0 metal=0 ufs=0 thermal=0 wifi=0 bt=0 bl_trace=1 applog=1 "
      "caenv=CA_DISABLE_ASYNCHRONOUS=1 loader_return_after=300")
CONFIG=struct.Struct("<4sIQQQQIIIIQI4xQ")


def sha(value):
    return hashlib.sha256(value).hexdigest()


def require_candidate(name):
    if name not in pagani_gx.RESPONSIVE & pagani_gx.LARGE_RAM:
        raise ValueError("Select a reviewed responsive large-RAM candidate")


def required_markers(name):
    """The same overlay checks consumed by pagani_trial --verify-build."""
    require_candidate(name)
    markers=[
        b"size 340000000, claim status 0",b"memory 13311 MB, page size 16384",
        b"PKX110 24B119 overlay 4 ro mounts 7 files verified",b"35 checks, 0 failed",
        b"hakios: audio: the speaker is with the HAL (/dev/hakios-audio: open)",
        b"PAGANI-APP SpringBoard pid=",b"PAGANI-APP backboardd pid=",
        b"loader_return_after expired",b"OpenDuet: reset asked",
        b"PingFangUI 61473880 and 3 localized frameworks mounted ro",
        b"PKX110 4 stock Adreno firmware files verified by size",
        b"PKX110 Metal bundle, AIR and draw test present",
        b"start path=system" if name in pagani_gx.SYSTEM_METAL else b"start path=plugin",
        b"no AnnibaleGPU service"]
    if name in pagani_gx.SHADERS:
        markers.append(
            b"24B119 MPSCore MPSImage MPSFunctions RenderBox CoreImage IconRendering 15 shader files mounted ro"
            if name in pagani_gx.CORE_SHADERS else
            b"24B119 MPSCore MPSImage MPSFunctions RenderBox 5 shader files mounted ro")
    if name in pagani_gx.HOME:
        markers.append(b"HakiOS SETUP=0 disposable RAM seed present")
        if name!="home": markers.append(b"PKX110 24B119 initial RAM install")
        if name in pagani_gx.TEXTURE:
            markers.extend([b"PKX110 24B119 disposable desktop",
                            b"PAGANI-UI mode try=0 class=1 args=3 types=BQ ready=1"])
        if name in pagani_gx.OFFLINE:
            markers.extend([b"stage0dsu: PKX110 offline UI test 24B119",
                            b"PAGANI-UI PKX110 ram guest=0 check=2",
                            b"[ ok ] mount a memory filesystem on /private/var"])
        if name in pagani_gx.PERF:
            markers.append(b"stage0dsu: PKX110 frame timing and color probes")
        if name in pagani_gx.HANDS_ON:
            markers.append(b"stage0dsu: PKX110 interactive Home without charts")
        elif name in pagani_gx.BLUR:
            markers.append(b"stage0dsu: PKX110 UIKit blur probe")
        if name in pagani_gx.WALL:
            markers.append(b"stage0dsu: PKX110 native poster trial")
        if name in pagani_gx.STRIPE:
            markers.append(b"stage0dsu: PKX110 native Stripe 7370 collection available")
        if name in pagani_gx.GEOMETRY:
            markers.append(b"stage0dsu: PKX110 native Titanium 7580 405w collection available")
        elif name in pagani_gx.TITANIUM:
            markers.append(b"stage0dsu: PKX110 native Titanium 7580 collection available")
    return tuple(markers)


def validate_log(name, data):
    """Check existing raw guest bytes without creating or updating a proof."""
    missing=[marker.decode() for marker in required_markers(name) if marker not in data]
    if missing:
        raise ValueError("Incomplete candidate log: "+", ".join(missing))
    forbidden=(b"panic(cpu",b"hakios: crash SpringBoard[",b"hakios: crash backboardd[",
               b"device class=AnnibaleMetalDevice",b"PAGANI-UI PKX110 ram guest=1")
    if any(marker in data for marker in forbidden):
        raise ValueError("Candidate log contains a crash or invalid QEMU device/mode")
    if any(int(failed) for failed in re.findall(rb"\b\d+ checks, (\d+) failed\b",data)):
        raise ValueError("Candidate log contains failed diagnostics")
    # Journal replay legitimately repeats earlier markers; require the final
    # transcript boundary and reset after the loader's complete observation window.
    clean=data.replace(b"\r",b"")
    end=clean.rfind(b"\n== END OF LOG ==\n")
    reset=clean.rfind(b"OpenDuet: reset asked")
    if (not clean.rstrip().endswith(b"OpenDuet: reset asked") or end<0 or
            not 0<=clean.rfind(b"loader_return_after expired")<end<reset):
        raise ValueError("Incomplete candidate log ending")


def validate_packed_input(data, entries):
    """Bind the exact flat QEMU -kernel input to the supplied input snapshots.

    This only inspects the package; it does not imply QEMU ran it or write proof.
    The parser rejects duplicate, extra, truncated and noncanonical XNUP entries.
    """
    if len(data)<0x40+CONFIG.size or data[56:60]!=b"ARMd":
        raise ValueError("Candidate has no OpenDuet ARM64 header")
    magic,version,offset,base,maximum,fb,width,height,stride,bpp,uart,flags,_=CONFIG.unpack_from(data,0x40)
    if (magic!=b"ODCF" or version!=1 or offset<0x40+CONFIG.size or offset%4096 or
            offset>=len(data) or base!=0xE8000000 or maximum!=80<<20 or
            (fb,width,height,stride,bpp,uart,flags)!=(0,0,0,0,32,0x09000000,0) or
            struct.unpack_from("<Q",data,16)[0]!=((len(data)+4095)&~4095)):
        raise ValueError("Unexpected candidate OpenDuet configuration")
    payload=data[offset:]
    if (len(payload)<8 or len(payload)>(80<<20)-4096 or
            struct.unpack_from("<II",payload)!=(0x50554e58,len(payload)-8)):
        raise ValueError("Invalid candidate payload boundary")
    if tuple(name for name,_ in entries)!=("loader.efi","kernel","ramdisk","identity"):
        raise ValueError("Unexpected candidate input snapshots")
    at=8
    for name,value in [*entries,("cmdline",ARGS.encode()+b"\0")]:
        if at+24>len(payload):
            raise ValueError("Truncated candidate payload entry")
        actual,length,reserved=struct.unpack_from("<16sII",payload,at)
        at+=24
        padded=length+(-length%16)
        if (actual!=name.encode().ljust(16,b"\0") or reserved or length!=len(value) or
                at+padded>len(payload) or payload[at:at+length]!=value or
                any(payload[at+length:at+padded])):
            raise ValueError("Candidate payload differs: "+name)
        at+=padded
    if payload[at:]!=b"\0"*24:
        raise ValueError("Unexpected trailing candidate payload entries")


def validate(name, cold_start=False, full=None):
    from pagani_pack import work, project, duet, image, build_loader

    require_candidate(name)
    if cold_start and name!="response":
        raise ValueError("--cold-start requires response")
    overlay=project/"private/ios27-24B119/build/driver-check"/("gx-"+name)
    source=overlay.with_name("gx-response-cold") if cold_start else overlay
    receipts=source
    drive='system-pagani.apfs'
    if full is not None:
        full=Path(full).resolve(strict=True)
        if (name!='adaptive' or cold_start or full.parent!=work or
                not re.fullmatch(r'pagani-full-[a-z0-9_]{8}',full.name)):
            raise ValueError('Expected an isolated 24B119 full build')
        inventory=json.loads((full/'inventory.json').read_bytes())
        disk=full/'system.apfs'
        if disk.is_symlink() or disk.stat().st_size!=inventory['bytes']:
            raise ValueError('Invalid full disk')
        with disk.open('rb') as stream:
            if hashlib.file_digest(stream,'sha256').hexdigest()!=inventory['sha256']:
                raise ValueError('Full disk changed')
        drive=str(disk)
        receipts=full/'virtual-check'
        receipts.mkdir(exist_ok=True)
    kernel=(source/"xnu-pagani-a830.kernel").read_bytes()
    root=(overlay/"root-virt.apfs").read_bytes()
    identity=(work/"identity.bin").read_bytes()
    if (sha(kernel)!=json.loads((source/"integrated.json").read_bytes())["kernel_sha256"] or
            sha(root)!=pagani_gx.GRAPHICS[name][1] or
            sha(identity)!="4ba23a995e9409554bb5bcc9f3f348053318dca9a931ae0a1e53af35ed063a83"):
        raise ValueError("Candidate inputs changed")
    phone=(overlay/"phone.c").read_bytes()
    virt=(overlay/"virt.c").read_bytes()
    if virt!=phone.replace(b"/dev/ufs_dsu",b"/dev/rvblk0"):
        raise ValueError("Virtual and hardware stage differ beyond the device path")
    folder=Path(tempfile.mkdtemp(prefix="candidate-qemu.",dir=work))
    loader=folder/"qemu.efi"
    build_loader(loader,["-DHAKIOS_QEMU_RAMFB","-DHAKIOS_PAGANI_DRAM",
                        "-DPAYLOAD_MAX_SIZE=0x05000000ULL"])
    loader_bytes=loader.read_bytes()
    entries=[("loader.efi",loader_bytes),("kernel",kernel),
             ("ramdisk",root),("identity",identity)]
    payload=image.payload(entries,ARGS)
    test=folder/"candidate.kernel"
    packed=duet.configure((work/"test/qemu.bin").read_bytes(),None,len(payload),
                          uart=0x09000000,payload_max=80<<20)+payload
    validate_packed_input(packed,entries)
    test.write_bytes(packed)
    if test.read_bytes()!=packed:
        raise ValueError("Candidate QEMU input changed before execution")
    log=folder/"guest.log"
    print(log,flush=True)
    env=dict(os.environ,LD_LIBRARY_PATH=str(work/"local/usr/lib/x86_64-linux-gnu"))
    cmd=["timeout","--kill-after=10","470","./local/usr/bin/qemu-system-aarch64",
         "-L","local/usr/share/qemu","-object","memory-backend-ram,id=ram,size=16G,reserve=off",
         "-M","virt,gic-version=3,memory-backend=ram","-cpu","cortex-a76","-m","16G","-smp","2",
         "-accel","tcg,tb-size=256","-kernel",str(test),"-display","none","-no-reboot",
         "-monitor","none","-device","ramfb","-serial","file:"+str(log),"-nic","none",
         "-global","virtio-mmio.force-legacy=false",
         "-drive",f"file={drive},format=raw,if=none,id=disk0,readonly=on",
         "-device","virtio-blk-device,drive=disk0"]
    # A failed new run must not leave an older successful receipt usable.
    (receipts/"dram-qemu.json").unlink(missing_ok=True)
    subprocess.run(cmd,env=env,cwd=work,check=True)
    data=log.read_bytes()
    validate_log(name,data)
    if ((source/"xnu-pagani-a830.kernel").read_bytes()!=kernel or
            (overlay/"root-virt.apfs").read_bytes()!=root or
            (overlay/"phone.c").read_bytes()!=phone or (overlay/"virt.c").read_bytes()!=virt or
            loader.read_bytes()!=loader_bytes or test.read_bytes()!=packed):
        raise ValueError("Incomplete or mismatched candidate boot")
    proof=dict(kernel=sha(kernel),root=sha(root),loader=sha(loader_bytes),test=sha(packed),
               log=sha(data),checks=35,window=13<<30)
    if full is not None: proof["system_sha256"]=inventory["sha256"]
    (receipts/"dram-qemu.log").write_bytes(data)
    (receipts/"qemu-overlay.log").write_bytes(data)
    (receipts/"dram-qemu.json").write_text(json.dumps(proof,indent=2)+"\n")
    print("PASS paired candidate kernel, root, memory and reset:",name,sha(kernel))


if __name__=="__main__":
    if len(sys.argv)==4 and sys.argv[1]=="--check-log":
        validate_log(sys.argv[2],Path(sys.argv[3]).read_bytes())
        print("PASS complete raw candidate log (no proof written):",sys.argv[2])
    elif len(sys.argv)==3 and sys.argv[1]=="--full":
        validate("adaptive",full=sys.argv[2])
    elif len(sys.argv)==3 and sys.argv[2]=="--cold-start":
        validate(sys.argv[1],cold_start=True)
    elif len(sys.argv)==2:
        validate(sys.argv[1])
    else:
        raise SystemExit("Usage: pagani_candidate_qemu.py NAME [--cold-start] | --check-log NAME PATH")
