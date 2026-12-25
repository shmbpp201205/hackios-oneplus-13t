"""Build a PKX110 OpenDuet image and a distinct host-only QEMU test payload."""
from pathlib import Path
import hashlib
import json
import os
import plistlib
import shutil
import subprocess
import sys
import time
import zlib

project = Path(__file__).resolve().parents[1]
repo = project / "upstream/hakios-xnu-kernel"
oc = repo / "boot/opencore"
work = Path("/tmp/ios27-24B119")
sys.path.insert(0, str(oc))
from Library import OcBootImageLib as image, OcDuetLib as duet, OcConfigurationLib as config
from Platform.OpenCore import OpenCoreBoot as boot


def build_loader(out, flags):
    obj = out.with_suffix(".obj")
    subprocess.run(["clang", "--target=aarch64-unknown-windows", "-ffreestanding", "-fno-builtin",
                    "-fno-stack-protector", "-fshort-wchar", "-mgeneral-regs-only", "-O1", "-Wall", "-Wextra",
                    "-Wno-unused-parameter", "-I", repo/"build/boards", "-DPAYLOAD_BASE=0xE8000000ULL",
                    *flags, "-c", repo/"arch/arm64/boot/loader.c", "-o", obj], check=True)
    subprocess.run(["lld-link", "/subsystem:efi_application", "/entry:efi_main", "/nodefaultlib",
                    "/base:0xA1000000", "/Brepro", "/out:"+str(out), obj], check=True)


def main():
    efi = work / "test/EFI"
    source = oc / "out/op60f5l1/EFI"
    efi.mkdir(parents=True, exist_ok=True)
    original = plistlib.loads((source/"OC/config.plist").read_bytes())
    original.pop("#Generated", None)
    args = ["cpus=1", "bootcpu=2", "console_screen=0", "gpu=0", "metal=0", "ufs=2", "ufs_native=0",
            "thermal=0", "wifi=0", "bt=0", "rtc=0", "backlight=0", "touchscreen=0", "rd=md0",
            "launchd_unsecure_cache=1", "epoch="+str(int(time.time()))]
    original["Kernel"].update(Firmware=[], Resident="", BootLogo="")
    original["Misc"]["Security"]["AllowFlashWrite"] = False
    original["Misc"]["Boot"]["ShowPicker"] = False
    original["Misc"]["Debug"]["ReturnAfter"] = 90
    original["UEFI"]["Driver"] = "OC/UEFI/OpenDuet-pagani-ro.bin"
    config.set_boot_args(original, args)
    for item in ("OC/Kernel/kernel", "OC/Darwin/identity.bin", "OC/UEFI/device-tree.dtb",
                 "OC/DeviceTree/board.dts", "OC/DeviceTree/soc.dtsi", "OC/Tools/startup.sh"):
        (efi/item).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source/item, efi/item)
    (efi/"BOOT").mkdir(exist_ok=True)
    (efi/"OC/Logs").mkdir(exist_ok=True)
    if ((efi/"OC/Darwin/identity.bin").read_bytes() != (work/"identity.bin").read_bytes()
        or original["PlatformInfo"]["Generic"]["SystemProductName"] != "iPhone16,1"
        or original["PlatformInfo"]["Generic"]["Build"] != "24B119"
        or original["UEFI"]["PayloadBase"] != 0xE8000000
        or original["Booter"]["Fastboot"]["Product"] != "sun"):
        raise ValueError("pagani identity mismatch")
    shutil.copy2(work/"root-pagani.apfs", efi/"OC/Darwin/root.apfs")
    (efi/"OC/config.plist").write_bytes(plistlib.dumps(original, sort_keys=False))
    target = efi/original["UEFI"]["Driver"]
    build_loader(efi/"BOOT/BOOTAA64.EFI", ["-DHAKIOS_PAGANI_ONLY", "-DHAKIOS_PAGANI_NO_SCANOUT"])
    duet.FLAGS.append("-DHAKIOS_PAGANI_ONLY")
    duet.build(target)
    duet.FLAGS.pop()
    errors, warnings = config.validate(efi)
    print("config", errors, warnings)
    if errors:
        raise ValueError("invalid EFI")
    blob = boot.payload_of(efi)
    entries = dict(image.payload_entries(blob))
    if set(entries) != {"loader.efi", "kernel", "ramdisk", "identity", "cmdline"}:
        raise ValueError("unexpected payload entries")
    if entries["cmdline"].rstrip(b"\0").decode().split() != args + ["loader_return_after=90"]:
        raise ValueError("unexpected boot arguments")
    out = boot.image_of(efi, blob, work/"test/pagani-ram-only.img")
    raw = out.read_bytes()
    dec = zlib.decompressobj(31)
    kernel = dec.decompress(raw[original["Booter"]["Fastboot"]["PageSize"]:])
    inner = kernel[target.stat().st_size:]
    if not dec.eof or not inner.startswith(blob) or any(inner[len(blob):]):
        raise ValueError("Android boot image did not round-trip")
    print(json.dumps(dict(image=out.name, sha256=hashlib.sha256(raw).hexdigest(),
                          payload_bytes=len(blob), args=entries["cmdline"].rstrip(b"\0").decode()), indent=2))
    # No phone addressing, storage or CPU selection is used in the virtual machine.
    display = os.environ.get("QEMU_DISPLAY") == "1"
    build_loader(work/"test/qemu.efi", ["-DHAKIOS_QEMU_RAMFB"] if display else [])
    duet.FLAGS.append("-DHAKIOS_TEST_READONLY")
    duet.build(work/"test/qemu.bin")
    entries["loader.efi"] = (work/"test/qemu.efi").read_bytes()
    entries["ramdisk"] = (work/"root-qemu.apfs").read_bytes()
    del entries["cmdline"]
    qargs = "-v cpus=1 virtio_blk=1 rd=md0 launchd_unsecure_cache=1 gpu=0 metal=0 ufs=0 thermal=0"
    if display:
        qargs = qargs.removeprefix("-v ").replace("cpus=1", "cpus=4") + \
            " applog=1 exec_env=SpringBoard:OS_ACTIVITY_DT_MODE=1"
    qblob = image.payload(list(entries.items()), qargs)
    qduet = duet.configure((work/"test/qemu.bin").read_bytes(), None, len(qblob), uart=0x09000000)
    (work/"test/qemu.kernel").write_bytes(qduet+qblob)


if __name__ == "__main__":
    main()
