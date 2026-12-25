"""Build a RAM probe with optional read-only DSU and Adreno diagnostics."""
from pathlib import Path
import hashlib
import json
import plistlib
import shutil
import struct
import zlib
import time
import sys
import secrets
from pagani_pack import work, project, duet, image, boot, build_loader, config
from pagani_return import tree_check
import pagani_gx


def install_header(dest):
    source = dest.parents[1]/"dsu"
    data = (source/"lp_metadata").read_bytes()
    if (hashlib.sha256(data).hexdigest()!="156e74939b4ca30e570c3b853d7a80a56ab8df0031de1ad36e1c4d2531a415fd"
        or struct.unpack_from("<QIQI",data,4276)!=(9729464,0,26923008,0)
        or data[4224:4235]!=b"system_gsi\0" or data[4260:4264]!=b"\x01\0\0\0"
        or hashlib.sha256(data[4096:4108]+bytes(32)+data[4140:4224]).digest()!=data[4108:4140]
        or hashlib.sha256(data[4224:]).digest()!=data[4144:4176]
        or hashlib.sha256(data[:8]+bytes(32)+data[40:52]).digest()!=data[8:40]):
        raise ValueError("Unrecognised device or LP layout")
    samples = [0,608091,1193803]
    sums=[]
    with (work/"system-pagani.apfs").open("rb") as f:
        if not (hashlib.file_digest(f,"sha256").hexdigest()==(source/"readback.sha256").read_text().split()[0]
                =="86b742e22fe4d209a2c9c082a59ab144e3441a5caee06f14dc18c97ba9e09e45"):
            raise ValueError("APFS readback differs")
        for n in samples:
            f.seek(n*4096)
            block=f.read(4096)
            if n==0 and block[32:36]!=b"NXSB": raise ValueError("Missing APFS header")
            h = 0xcbf29ce484222325
            for v in block: h=((h^v)*0x100000001b3)&((1<<64)-1)
            sums.append(str(h)+"ULL")
    header = dest/"lp.h"
    header.write_text("#define PAGANI_FIRST_SECTOR 26923008ULL\n"
        "static const unsigned char pagani_lp[]={"+",".join(map(str,data))+"};\n"
        "static const unsigned pagani_sample[]={"+",".join(map(str,samples))+"};\n"
        "static const unsigned long long pagani_sample_hash[]={"+",".join(sums)+"};\n")
    return header


def main():
    dsu = "--dsu" in sys.argv
    keys = "--keys-cx" in sys.argv
    gmu = "--gmu" in sys.argv
    hfi = "--hfi" in sys.argv
    gx = pagani_gx.profile_arg(sys.argv)
    if gx and not hfi: raise ValueError("GX requires --hfi")
    if hfi and not gmu: raise ValueError("HFI needs the GMU profile")
    if gmu and not keys: raise ValueError("GMU needs keys and CX profile")
    gpu_step=13 if hfi else 8 if gmu else 3 if keys else 2
    if gx:
        gpu_step=pagani_gx.PROFILES[gx][0]
        pagani_gx.validate_hfi(project/"private/ios27-24B119/build")
    if keys and "--a830-read" in sys.argv: raise ValueError("Select one GPU mode")
    gpu = "--a830-read" in sys.argv or keys
    live = "--panel-live" in sys.argv
    touch = "--s3910" in sys.argv
    gauge = "--gauge" in sys.argv
    survey = "--survey" in sys.argv
    endurance = "--endurance" in sys.argv
    overlay = "--audio-overlay" in sys.argv
    language = "--language" in sys.argv
    if keys and not language: raise ValueError("Keys and CX require the language baseline")
    if language and not overlay: raise ValueError("Language probe requires the supervised audio baseline")
    if overlay and not endurance: raise ValueError("Overlay requires supervised return")
    if endurance and not survey: raise ValueError("Endurance requires survey")
    if survey and not gauge: raise ValueError("Survey requires gauge")
    if gauge and not touch: raise ValueError("Gauge test includes S3910")
    if touch and not live: raise ValueError("S3910 requires the verified panel path")
    panel = live or "--panel-copy" in sys.argv
    if live and "--panel-copy" in sys.argv: raise ValueError("Select one presentation mode")
    if panel and not gpu: raise ValueError("Panel requires guarded driver build")
    if gpu and not dsu: raise ValueError("A830 requires DSU mode")
    mode = "dsu-font-language-test" if language else "dsu-test" if dsu else "xnu-test"
    if keys: mode="dsu-keys-cx"
    if gmu: mode="dsu-gmu"
    if hfi: mode="dsu-hfi"
    if gx: mode="dsu-gx-"+gx
    dest = project / "private/ios27-24B119/build" / mode
    dest.mkdir(exist_ok=True)
    if keys: shutil.copy2(dest.parent/"dsu-test/live.dtb",dest/"live.dtb")
    graphics = gx in pagani_gx.GRAPHICS
    limit = (80 if graphics else 64) << 20
    tree_check(dest/"live.dtb", limit)
    if graphics:
        if duet.PAYLOAD_BASE!=0xe8000000 or config.PAYLOAD_BASE!=duet.PAYLOAD_BASE:
            raise ValueError("Unexpected graphics payload address")
        duet.PAYLOAD_MAX=limit
        config.PAYLOAD_ROOM=limit-4096
        if gx in pagani_gx.SHADERS:
            # Retain both the APFS check and the full 80 MiB combined bound.
            config.ROOT_IMAGE_LIMIT=62 << 20
    efi = work/("dsu-probe/EFI" if dsu else "xnu-probe/EFI")
    template = work/"test/EFI"
    for p in ["OC/Kernel/kernel","OC/Darwin/identity.bin","OC/UEFI/device-tree.dtb",
              "OC/DeviceTree/board.dts","OC/DeviceTree/soc.dtsi","OC/Tools/startup.sh"]:
        (efi/p).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(template/p,efi/p)
    (efi/"BOOT").mkdir(exist_ok=True)
    (efi/"OC/Logs").mkdir(exist_ok=True)
    if gpu:
        check=dest.parent/"driver-check"
        if touch: check=check/("power" if endurance else "survey" if survey else "gauge" if gauge else "touch")
        if language: check=check.parent/"language"
        if keys: check=check.parent/"keys-cx"
        if gmu: check=check.parent/"gmu"
        if hfi: check=check.parent/"hfi"
        if gx: check=check.parent/pagani_gx.driver_folder(gx)
        driver=check/"xnu-pagani-a830.kernel"
        verified=json.loads((check/"integrated.json").read_text())
        if keys and not (verified["keys"] and verified["cx_probe"] and verified["max_stage"]==gpu_step
                         and verified.get("gmu_probe",False) is gmu and verified.get("hfi_probe",False) is hfi):
            raise ValueError("Unexpected key/GPU driver")
        if verified.get("gx_profile")!=pagani_gx.driver_profile(gx) or (gx and not verified.get("requires_cold_reset")):
            raise ValueError("Different GX profile")
        if (verified["gpu_power_up"] is not (gpu_step>=15) or hashlib.sha256(driver.read_bytes()).hexdigest()!=
            verified["kernel_sha256"] or verified["translation_units"]!=(37 if gx in ("demand","adaptive") else 36 if gx in pagani_gx.LARGE_RAM else 34 if gx in pagani_gx.RECLAIM else 33 if gx in pagani_gx.HOME else 32 if gx in pagani_gx.SYSTEM_METAL else 31 if hfi else 30 if survey else 28 if gauge else 25 if touch else 23)):
            raise ValueError("Unexpected driver build")
        shutil.copy2(driver,efi/"OC/Kernel/kernel")
    volume = work/("root-offscreen.apfs" if dsu else "probe-pid1.apfs")
    if overlay:
        if graphics:
            volume=dest.parent/"driver-check"/("gx-response" if gx=="coldmanual" else "gx-"+gx)/"root-phone.apfs"
            if hashlib.sha256(volume.read_bytes()).hexdigest()!=pagani_gx.GRAPHICS[gx][0]:
                raise ValueError("Unexpected PKX110 graphics volume")
        elif gmu:
            volume=dest.parent/"driver-check/gmu/root-phone.apfs"
            if hashlib.sha256(volume.read_bytes()).hexdigest()!="1bf0a2a0584d4b2ba7f902aeae325f10d492df1bd56b3f0a61af7f79d4e4577f":
                raise ValueError("Unexpected GPU firmware volume")
        elif language:
            candidates=sorted(work.glob("overlay.*/root-phone.apfs"),
                             key=lambda p:p.stat().st_mtime, reverse=True)
            volume=next((p for p in candidates if hashlib.sha256(p.read_bytes()).hexdigest() ==
                         "7afd37834b71e30a1734330421e3b0442ce2cd4b95b359539691c11d35f5d381"),None)
            if volume is None: raise ValueError("Font localization overlay is missing")
        else:
            volume=dest.parent/"driver-check/audio/root-phone.apfs"
            if hashlib.sha256(volume.read_bytes()).hexdigest()!="04e7f448cb98f18723e9de931609c12b7caf083919ed117048a7886cb8fd2fce":
                raise ValueError("Unrecognised headsets overlay")
    shutil.copy2(volume,efi/"OC/Darwin/root.apfs")
    cfg = plistlib.loads((template/"OC/config.plist").read_bytes())
    cfg["UEFI"]["Driver"] = "OC/UEFI/OpenDuet-pagani-ram.bin"
    duration = 300 if endurance else 130 if panel else 70 if gpu else 32 if dsu else 12
    if gx: duration=pagani_gx.PROFILES[gx][3]
    cfg["Misc"]["Debug"]["ReturnAfter"] = duration
    args = ("cpus=1 bootcpu=2 console_screen=0 gpu=0 metal=0 ufs=0 ufs_native=0 "
            "thermal=0 wifi=0 bt=0 rtc=0 backlight=0 touchscreen=0 rd=md0").split()
    if dsu:
        args[args.index("ufs=0")]="ufs=2"
        if gx in pagani_gx.SYSTEM_METAL: args[args.index("metal=0")]="metal=1"
        if panel:
            args[args.index("thermal=0")]="thermal=1"
            args[0]=f"cpus={pagani_gx.PERF.get(gx,(2,1,1))[0]}"
            args+=["pagani_radio_clocks=1","fb_threads=1"]
            if live: args+=["fb_flip=0","fb_scan=0","fb_double=1","bl_trace=1","applog=1"]
        if gx: args+=pagani_gx.cmdline(gx)
        elif gpu: args+=[f"adreno8={gpu_step}","adreno8_pause=0"]
        if keys: args+=["pagani_keys=1"]
        if touch: args+=["pagani_s3910=1"]
        if gauge: args+=["pagani_gauge=1","pagani_swipe=0" if gx in pagani_gx.MANUAL else "pagani_swipe=1"]
        if language and gx not in pagani_gx.HOME: args+=["pagani_lang=1"]
        if survey: args+=["pagani_survey=1",*pagani_gx.compositor_args(gx)]
        args+=["launchd_unsecure_cache=1","epoch="+str(int(time.time()))]
    config.set_boot_args(cfg,args)
    (efi/"OC/config.plist").write_bytes(plistlib.dumps(cfg))
    flags = ["-DHAKIOS_PAGANI_ONLY","-DHAKIOS_PAGANI_XNU_TEST","-DHAKIOS_PAGANI_NO_SCANOUT"]
    if panel: flags+=["-DHAKIOS_PAGANI_PANEL_COPY"]
    if live: flags+=["-DHAKIOS_PAGANI_LIVE"]
    if endurance: flags+=["-DHAKIOS_PAGANI_ENDURANCE"]
    if gx and duration==30: flags+=["-DHAKIOS_PAGANI_GX_SHORT"]
    if graphics and duration==95: flags+=["-DHAKIOS_PAGANI_GX_DIAG"]
    if overlay: flags+=["-DHAKIOS_PAGANI_AUDIO"]
    if dsu:
        trial_id=secrets.token_hex(6)
        flags+=["-DHAKIOS_PAGANI_DSU_TEST",'-DPAGANI_TRIAL_ID="'+trial_id+'"']
    duet.FLAGS.extend(flags)
    file = duet.build(efi/cfg["UEFI"]["Driver"])
    binary = file.read_bytes()
    if (b"pagani: conflicting splash reservation" in binary)!=panel:
        raise ValueError("Missing or unexpected splash check")
    if b"PAGANI-XNU-RAM-V1" not in binary or any(s in binary for s in [b"USB controller",b"RETURN-TEST"]) or \
            any((s in binary)!=dsu for s in [b"UFS controller",b"OpenDuet's list at",b"LUN0 capacity mismatch"]):
        raise ValueError("Unexpected peripheral initialization")
    if dsu: flags.extend(["-include",str(install_header(dest))])
    if graphics: flags.extend(["-DPAYLOAD_MAX_SIZE=0x05000000ULL","-DHAKIOS_PAGANI_GX_CLIENTS"])
    if gx in pagani_gx.HOME: flags.append("-DHAKIOS_PAGANI_HOME")
    if gx in pagani_gx.TEXTURE: flags.append("-DHAKIOS_PAGANI_TEXTURE")
    if gx in pagani_gx.PERF: flags.append("-DHAKIOS_PAGANI_PACE")
    if gx in pagani_gx.BLUR: flags.append("-DHAKIOS_PAGANI_BLUR")
    if gx in pagani_gx.WALL: flags.append("-DHAKIOS_PAGANI_WALL")
    if gx in pagani_gx.GRID: flags.append("-DHAKIOS_PAGANI_GRID")
    if gx in pagani_gx.STUDIO: flags.append("-DHAKIOS_PAGANI_ART")
    if gx in pagani_gx.LARGE_RAM: flags.append("-DHAKIOS_PAGANI_DRAM")
    if gx in pagani_gx.ALLOCATION_LAB: flags.append("-DHAKIOS_PAGANI_BACKING")
    if gx in pagani_gx.CHAIN: flags.append("-DHAKIOS_PAGANI_CHAIN")
    if gx in pagani_gx.RESPONSIVE & (pagani_gx.LAUNCH_SAMPLE | pagani_gx.FIRST_PAGE_DIAG) or gx=="responsepages":
        flags.append("-DHAKIOS_PAGANI_INTERACTION")
    build_loader(efi/"BOOT/BOOTAA64.EFI",flags)
    blob = boot.payload_of(efi)
    entries = dict(image.payload_entries(blob))
    if (set(entries) != {"loader.efi","kernel","ramdisk","identity","cmdline"} or
        entries["cmdline"].rstrip(b"\0").decode().split() != args+[f"loader_return_after={duration}"] or
        entries["ramdisk"] != volume.read_bytes() or
        entries["identity"] != (work/"identity.bin").read_bytes() or
        (b"pagani: 55s host deadline" if gx and duration==30 else b"pagani: 120s host deadline" if graphics and duration==95 else b"pagani: 325s host deadline" if endurance else b"pagani: 155s host deadline" if panel else b"pagani: 95s host deadline" if dsu else b"pagani: 25s host deadline") not in entries["loader.efi"] or
        (b"pagani: panel snapshot pixel differences" in entries["loader.efi"])!=(panel and not live) or
        (b"pagani: live scanout 1216x2640 pitch=4864" in entries["loader.efi"])!=live or
        (b"pagani: supervised heartbeat" in entries["loader.efi"])!=endurance or
        (b"matched DSU metadata" in entries["loader.efi"])!=dsu or
        b"hv_wdt_pet=1" in entries["loader.efi"] or
        cfg["Misc"]["Security"]["AllowFlashWrite"]):
        raise ValueError("Unexpected payload")
    out = boot.image_of(efi,blob,dest/("pagani-dsu-ro.img" if dsu else "pagani-xnu-only.img"))
    raw = out.read_bytes()
    if image.header_version(raw) != 1 or len(raw) != 96*1024**2 or raw[-64:-60] != b"AVBf":
        raise ValueError("Unexpected image format")
    n = struct.unpack_from("<I",raw,8)[0]
    decomp = zlib.decompressobj(31)
    kernel = decomp.decompress(raw[2048:2048+n])
    if not decomp.eof or decomp.unused_data != (template/"OC/UEFI/device-tree.dtb").read_bytes():
        raise ValueError("Unexpected device trees")
    epoch = duet.CONFIG.unpack_from(kernel,duet.CONFIG_AT)[-1]
    if len(blob)>limit-4096: raise ValueError("PKX110 RAM window exceeded")
    expected = duet.configure(binary,(0xfc800000,1216,2640,1216),len(blob),payload_max=limit,epoch=epoch) + blob
    if kernel != expected + bytes(-len(expected)%16):
        raise ValueError("OpenDuet payload mismatch")
    record = dict(file=out.name,sha256=hashlib.sha256(raw).hexdigest(),bytes=len(raw),
                  kernel_bytes=len(kernel),payload_bytes=len(blob),display=live,panel_copy=panel and not live,ufs=dsu,usb=False,
                  args=entries["cmdline"].rstrip(b"\0").decode(),
                  entries={name:hashlib.sha256(data).hexdigest() for name,data in entries.items()})
    if dsu:
        if ("PAGANI-TRIAL "+trial_id).encode() not in binary:
            raise ValueError("Trial ID missing")
        record["trial_id"]=trial_id
        if gpu:
            if record["entries"]["kernel"]!=verified["kernel_sha256"]: raise ValueError("A830 mismatch")
            record["a830_read"]=not keys
            record["a830_stage"]=gpu_step
            if keys: record["keys_cx"]=True
            if gmu: record["gmu_probe"]=True
            if hfi: record["hfi_probe"]=True
            if gx: record["gx_profile"]=gx
            if graphics: record["payload_limit"]=limit
            record["s3910"]=touch
            record["gauge"]=gauge
            record["survey"]=survey
            record["endurance"]=endurance
            record["cable_report"]=endurance
            record["audio_overlay"]=overlay
            if language: record["language"]=True
            if language: record["font_overlay_sha256"]=hashlib.sha256(volume.read_bytes()).hexdigest()
            control=[("loader.efi",(work/"test/qemu.efi").read_bytes()),
                     ("kernel",entries["kernel"]),("ramdisk",(work/"root-qemu.apfs").read_bytes()),
                     ("identity",entries["identity"])]
            probe=image.payload(control,"cpus=2 console_screen=0 virtio_blk=1 rd=md0 launchd_unsecure_cache=1 gpu=0 metal=0 ufs=0 thermal=0 bl_trace=1 applog=1 loader_return_after=90")
            (work/"test/qemu-a830.kernel").write_bytes(
                duet.configure((work/"test/qemu.bin").read_bytes(),None,len(probe),uart=0x09000000)+probe)
    print(json.dumps(record,indent=2))
    (dest/"manifest.json").write_text(json.dumps(record,indent=2)+"\n")
    if dsu:
        shutil.copy2(volume,dest/volume.name)
        return
    # Control run uses the same PID1 and XNU, without any real board code.
    entries["loader.efi"]=(work/"test/qemu.efi").read_bytes()
    del entries["cmdline"]
    qblob=image.payload(list(entries.items()),"cpus=1 rd=md0 gpu=0 ufs=0 loader_return_after=12")
    qduet=duet.configure((work/"test/qemu.bin").read_bytes(),None,len(qblob),uart=0x09000000)
    (work/"xnu-probe/qemu.kernel").write_bytes(qduet+qblob)


if __name__ == "__main__":
    main()
