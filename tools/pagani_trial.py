"""One temporary HakiOS RAM test, with the original slot and GPT verified twice."""
from pathlib import Path
import argparse
import hashlib
import json
import re
import subprocess
import sys
import time
import zlib
from datetime import datetime

from snapshot import ROOT
from pagani_live_dt import refresh
import pagani_gx

base = ROOT / "private/ios27-24B119/build"
started = time.monotonic()


def require(cond, detail):
    if not cond:
        raise RuntimeError(detail)


def output(cmd, timeout=15):
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout)
    text = result.stdout.decode(errors="replace").strip()
    if result.returncode:
        raise RuntimeError(f"{cmd[0]} exited {result.returncode}: {text[-230:]}")
    return text


def devices(tool):
    rows = output([tool, "devices"], timeout=8).splitlines()
    return [line.split()[0] for line in rows if len(line.split()) == 2 and line.split()[1] in ("device", "fastboot")]


def recovery_poll(probe, log, counts, name):
    """Only for non-mutating discovery during a bounded USB reconnect.
    An offline transport is not a failed flash or a completed Android boot.
    Device identity, firmware, partition, and slot checks never pass through
    this helper. Never issue the boot command a second time on an error.
    """
    try:
        return probe()
    except (subprocess.TimeoutExpired, RuntimeError) as exc:
        counts[name] = counts.get(name, 0) + 1
        if counts[name] in (1, 5, 15) or counts[name] % 60 == 0:
            log(f"Reconnect: {name} unavailable ({type(exc).__name__}, {counts[name]} attempts)")
        return None


def recover_console(raw, logdir):
    if not 2 * 0x9000 <= len(raw) <= 0x200000-12:
        return f"No complete RAM log ({len(raw)} bytes)"
    # Retention errors predominantly clear set bits. Use a low voting
    # threshold and only accept a whole record when its CRC verifies.
    def syndrome(record):
        return zlib.crc32(record[:64]) ^ int.from_bytes(record[64:], "little")

    original = syndrome(bytes(68))
    flips = {syndrome((1<<bit).to_bytes(68,"little")) ^ original: 1<<bit for bit in range(544)}

    def decode(blocks):
        values = [int.from_bytes(b,"little") for b in blocks if len(b)==68]
        votes = [0]*(max(7,len(values))+1)
        for value in values:
            for n in range(len(votes)-1,1,-1):
                votes[n] |= votes[n-1] & value
            votes[1] |= value
        if not votes[1]:
            return None
        for v in [votes[max(2,len(values)//2)], votes[max(2,len(values)//3)],votes[2],votes[3],votes[1],votes[4],*values]:
            block = v.to_bytes(68,"little")
            if not syndrome(block):
                return block[:64]
        v = votes[2]
        s = syndrome(v.to_bytes(68,"little"))
        mask = flips.get(s,0)
        if not mask:
            for delta,bit in flips.items():
                other=flips.get(s ^ delta,0)
                if other:
                    mask=bit|other
                    break
        if mask:
            fixed=(v ^ mask).to_bytes(68,"little")
            if not syndrome(fixed):
                return fixed[:64]
        return b""

    # Android can report the ring after losing high bits of its start/size.
    # Derive a rotation only from CRC-protected headers in the retained copies.
    (logdir/"console.bin").write_bytes(raw)
    def record(pos):
        return decode([raw[at:at+68] for at in range(pos,len(raw),0x9000)])
    offset=0
    for k in range(0,0x9000,1024):
        header=record(k)
        if header and header.startswith(b"PAGANI-XNU-RAM-V1"):
            offset=k
            break
    # A reduced start and size split the original buffer into two spans.
    # Copy starts straddling the resulting seam are closer than 0x9000.
    # Never vote with the following copy or beyond the captured data.
    markers=(b"PAGANI-XNU-RAM-V1\nHAKIOS-PAGANI OpenDuet / read-only storage\n",
             b"PAGANI-XNU-RAM-V1\nHAKIOS-PAGANI OpenDuet / independent APFS\n")
    candidates=[]
    for k in range(0,len(raw)-68,1024):
        score=min(sum((a^b).bit_count() for a,b in zip(marker,raw[k:k+len(marker)]))
                  for marker in markers)
        if score<110 and sum(x!=0 for x in raw[k:k+64])>43:
            candidates.append(k)
    if len(candidates)>=2 and (decode([raw[k:k+68] for k in candidates]) or b"").startswith(markers):
        spans = [(k, min(k+0x9000,n)) for k,n in zip(candidates,candidates[1:]+[len(raw)])]
        def record(pos):
            return decode([raw[pos+k:pos+k+68] for k,end in spans if k+pos+68<=end])
        offset=0
    lines = bytearray()
    verified = 0
    damaged = 0
    for at in range(0,0x9000-67,68):
        decoded = record((at+offset)%0x9000)
        if decoded is None: break
        if decoded:
            lines.extend(decoded)
            verified += 1
        else:
            lines.extend(b"\n<unverified block omitted>\n")
            damaged += 1
    if b"PAGANI-XNU-RAM-V1" not in lines:
        return f"No verified header ({verified} good, {damaged} bad)"
    (logdir/"verified.txt").write_bytes(lines)
    if b"matched DSU metadata" in lines:
        return (f"RAM log {verified} verified records, {damaged} omitted, "
                f"Apple launchd={b'launchd.darwin' in lines}, SpringBoard path={b'SpringBoard.app/' in lines}")
    return f"RAM log {verified} verified records, {damaged} omitted, PID1 marker={b'PAGANI-APFS pid=1' in lines}"


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--return-test", action="store_true")
    mode.add_argument("--xnu-test", action="store_true")
    mode.add_argument("--dsu-test", action="store_true")
    parser.add_argument("--language", action="store_true")
    parser.add_argument("--keys-cx",action="store_true")
    parser.add_argument("--gmu",action="store_true")
    parser.add_argument("--hfi",action="store_true")
    parser.add_argument("--gx",choices=pagani_gx.PROFILES)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--verify-build",action="store_true",
                        help="Verify all local artifacts, then return before device discovery")
    args = parser.parse_args()
    require(not args.language or args.dsu_test, "Language test requires DSU mode")
    require(not args.keys_cx or args.language,"Keys require language mode")
    require(not args.gmu or args.keys_cx,"GMU requires CX mode")
    require(not args.hfi or args.gmu,"HFI requires GMU mode")
    gx=args.gx
    require(not gx or args.hfi, "GX requires HFI")
    trial = base / ("dsu-gx-"+gx if gx else "dsu-hfi" if args.hfi else "dsu-gmu" if args.gmu else "dsu-keys-cx" if args.keys_cx else "dsu-font-language-test" if args.language else
                    "dsu-test" if args.dsu_test else "return-test" if args.return_test else "xnu-test")
    manifest = json.loads((trial/"manifest.json").read_text())
    keys = manifest.get("keys_cx",False)
    gmu=manifest.get("gmu_probe",False)
    hfi=manifest.get("hfi_probe",False)
    require(hfi is args.hfi,"Different HFI mode")
    require(gmu is args.gmu,"Different GMU mode")
    gpu_step=13 if hfi else 8 if gmu else 3 if keys else 2
    require(manifest.get("gx_profile")==gx,"Different GX profile")
    graphics=gx in pagani_gx.GRAPHICS
    if gx:
        require(gx != "submit", "Retired image. ZAP memmove triggered a device alignment fault")
        pagani_gx.validate_hfi(base)
        gpu_step=pagani_gx.PROFILES[gx][0]
    if graphics:
        pagani_gx.validate_service(base)
        if gx in pagani_gx.SYSTEM_METAL: pagani_gx.validate_draw(base)
        require(manifest.get("payload_limit")==80<<20 and manifest["payload_bytes"]<=(80<<20)-4096,
                "Invalid GPU RAM window")
    require(keys is args.keys_cx and (not keys or manifest.get("a830_read") is False),
            "Wrong key / CX profile")
    endurance = manifest.get("endurance",False)
    cable = manifest.get("cable_report",False)
    overlay = manifest.get("audio_overlay",False)
    language = manifest.get("language",False)
    require(type(language) is bool and language is args.language and (not language or overlay), "Invalid language mode")
    require(type(overlay) is bool and (not overlay or cable), "Invalid overlay mode")
    if overlay:
        audio=base/"driver-check/language" if language else base/"driver-check/audio"
        if gmu: audio=base/"driver-check/gmu"
        if graphics: audio=base/"driver-check"/pagani_gx.driver_folder(gx)
        virt=(audio/"qemu-overlay.log").read_bytes()
        if gx in pagani_gx.LARGE_RAM:
            proof=json.loads((audio/"dram-qemu.json").read_bytes())
            guest=(audio/"dram-qemu.log").read_bytes()
            require(proof["kernel"]==manifest["entries"]["kernel"] and
                    proof["log"]==hashlib.sha256(guest).hexdigest() and
                    proof["root"]==pagani_gx.GRAPHICS[gx][1] and proof["window"]==13<<30 and
                    all(token in guest for token in (b"size 340000000, claim status 0",
                        b"memory 13311 MB, page size 16384",b"35 checks, 0 failed",
                        b"PAGANI-APP SpringBoard pid=",b"PAGANI-APP backboardd pid=",
                        b"loader_return_after expired",b"OpenDuet: reset asked")) and
                    all(token not in guest for token in (b"panic(cpu",b"hakios: crash SpringBoard[",
                         b"hakios: crash backboardd[")), "Unverified large RAM XNU")
        markers=[b"PKX110 24B119 overlay 4 ro mounts 7 files verified",b"35 checks, 0 failed",
                 b"hakios: audio: the speaker is with the HAL (/dev/hakios-audio: open)",
                 b"PAGANI-APP SpringBoard pid=",b"PAGANI-APP backboardd pid=",
                 b"loader_return_after expired",b"OpenDuet: reset asked"]
        if language:
            markers.append(b"PingFangUI 61473880 and 3 localized frameworks mounted ro")
        if gmu: markers.append(b"PKX110 4 stock Adreno firmware files verified by size")
        if graphics:
            markers.extend([b"PKX110 Metal bundle, AIR and draw test present",
                            b"start path=system" if gx in pagani_gx.SYSTEM_METAL else b"start path=plugin",
                            b"no AnnibaleGPU service"])
            require(b"device class=AnnibaleMetalDevice" not in virt, "QEMU claimed a physical GPU")
            if gx in pagani_gx.SHADERS:
                if gx in pagani_gx.CORE_SHADERS:
                    markers.append(b"24B119 MPSCore MPSImage MPSFunctions RenderBox CoreImage IconRendering 15 shader files mounted ro")
                else:
                    markers.append(b"24B119 MPSCore MPSImage MPSFunctions RenderBox 5 shader files mounted ro")
            if gx in pagani_gx.HOME:
                markers.append(b"HakiOS SETUP=0 disposable RAM seed present")
                if gx!="home": markers.append(b"PKX110 24B119 initial RAM install")
                if gx in pagani_gx.TEXTURE:
                    markers.extend([b"PKX110 24B119 disposable desktop",
                                    b"PAGANI-UI mode try=0 class=1 args=3 types=BQ ready=1"])
                if gx in pagani_gx.OFFLINE:
                    markers.extend([b"stage0dsu: PKX110 offline UI test 24B119",b"PAGANI-UI PKX110 ram guest=0 check=2",
                                    b"[ ok ] mount a memory filesystem on /private/var"])
                    require(b"PAGANI-UI PKX110 ram guest=1" not in virt,"Guest mode unexpectedly enabled on QEMU")
                if gx in pagani_gx.PERF: markers.append(b"stage0dsu: PKX110 frame timing and color probes")
                if gx in pagani_gx.HANDS_ON: markers.append(b"stage0dsu: PKX110 interactive Home without charts")
                elif gx in pagani_gx.BLUR: markers.append(b"stage0dsu: PKX110 UIKit blur probe")
                if gx in pagani_gx.WALL: markers.append(b"stage0dsu: PKX110 native poster trial")
                if gx in pagani_gx.STRIPE: markers.append(b"stage0dsu: PKX110 native Stripe 7370 collection available")
                if gx in pagani_gx.GEOMETRY:
                    markers.append(b"stage0dsu: PKX110 native Titanium 7580 405w collection available")
                elif gx in pagani_gx.TITANIUM:
                    markers.append(b"stage0dsu: PKX110 native Titanium 7580 collection available")
        require((audio/"virt.c").read_bytes()==(audio/"phone.c").read_bytes().replace(b"/dev/ufs_dsu",b"/dev/rvblk0"),
                "Virtual and hardware stage differ beyond the device path")
        require(all(s in virt for s in markers) and
                all(s not in virt for s in (b"panic(cpu",b"hakios: crash backboardd[",b"hakios: crash SpringBoard[")),
                "Unverified QEMU overlay")
        if graphics:
            require(hashlib.sha256((audio/"root-virt.apfs").read_bytes()).hexdigest()==
                    pagani_gx.GRAPHICS[gx][1], "Different GPU test virtual root")
        elif gmu:
            require(hashlib.sha256((audio/"root-virt.apfs").read_bytes()).hexdigest()==
                    "5d109af3242f71675c390b9f5df35976687690a941891586b38f5723dde45e94",
                    "Different GPU virtual root")
        elif language:
            require(hashlib.sha256((audio/"root-virt.apfs").read_bytes()).hexdigest()==
                    "554eee51b40e83db50cb6351f3bb9d3f3f7f2524520076124016e8dd38566de9",
                    "Different localized virtual root")
        else:
            require(hashlib.sha256((audio/"root-virt.apfs").read_bytes()).hexdigest()==
                    "4c33a2714f69c41ce1d2e4db6fafa625a537982c662b281c59c638966924f459",
                    "Different virtual stage")
    require(type(cable) is bool and (not cable or endurance), "Invalid cable reporting profile")
    require(type(endurance) is bool and (not endurance or (args.dsu_test and manifest.get("survey") and
            manifest.get("gauge") and (manifest.get("a830_read") or keys) and manifest.get("s3910") and
            manifest.get("display"))), "Invalid endurance profile")
    img = trial/("pagani-dsu-ro.img" if args.dsu_test else "pagani-return-only.img" if args.return_test else "pagani-xnu-only.img")
    require(manifest["file"] == img.name and (manifest["payload_bytes"] == 0) == args.return_test and
            manifest["ufs"]==args.dsu_test and manifest["usb"] is False and
            type(manifest["display"]) is bool and (args.dsu_test or not manifest["display"]), "Wrong test")
    if args.dsu_test:
        kernel = json.loads((base/"xnu-test/manifest.json").read_text())["entries"]["kernel"]
        extra = ""
        live = manifest["display"]
        require(not live or manifest.get("panel_copy") is False,"Ambiguous panel mode")
        panel = live or manifest.get("panel_copy",False)
        if live:
            sample=(base/"dsu-test/20261215-094845/verified.txt").read_text()
            require(all(s in sample for s in ("PAGANI-TRIAL 7bf97242d2d3","panel geometry match 1",
                "panel snapshot pixel differences=0 frames advanced=57","35 checks, 0 failed",
                "DSU reads=77015 errors=0 bytes=1734676480 writes=0")), "Snapshot not verified")
        require(type(panel) is bool and (not panel or manifest.get("a830_read") or keys), "Invalid panel mode")
        if manifest.get("a830_read") or keys:
            require(manifest.get("a830_stage")==gpu_step, "Unreviewed probe mode")
            extra = f"adreno8={gpu_step} adreno8_pause=0 " + ("pagani_keys=1 " if keys else "")
            if gx: extra=" ".join(pagani_gx.cmdline(gx))+" pagani_keys=1 "
            driver=base/"driver-check/xnu-pagani-a830.kernel"
            gauge=manifest.get("gauge",False)
            survey=manifest.get("survey",False)
            require(not survey or gauge,"Survey without gauge")
            require(not gauge or manifest.get("s3910"),"Gauge without input build")
            if manifest.get("s3910"):
                driver=driver.parent/("power" if cable else "endurance" if endurance else "survey" if survey else "gauge" if gauge else "touch")/driver.name
                if language: driver=base/"driver-check/language"/driver.name
                if keys: driver=base/"driver-check/keys-cx"/driver.name
                if gmu: driver=base/"driver-check/gmu"/driver.name
                if hfi: driver=base/"driver-check/hfi"/driver.name
                if gx: driver=base/"driver-check"/pagani_gx.driver_folder(gx)/driver.name
                extra+="pagani_s3910=1 "
                ramdisk="f47b06bd70ea49421eaecf713aaa346d2f870da062dd5b913287b8ce8a112c1a"
                if gauge:
                    extra+="pagani_gauge=1 pagani_swipe="+("0" if gx in pagani_gx.MANUAL else "1")+" "
                    if language and gx not in pagani_gx.HOME: extra+="pagani_lang=1 "
                    if survey: extra+=" ".join(["pagani_survey=1",*pagani_gx.compositor_args(gx)])+" "
                    ramdisk="11d0a0926eda44817f58efab71a5148b49d9436e7df65f3fc06599ea23c23893"
                    if endurance:
                        ramdisk="7715233d2d491e827602df9a313cff096926412d2bb21a1f6accb20a6debda33"
                    if overlay and not language:
                        ramdisk="04e7f448cb98f18723e9de931609c12b7caf083919ed117048a7886cb8fd2fce"
                    if language:
                        ramdisk="7afd37834b71e30a1734330421e3b0442ce2cd4b95b359539691c11d35f5d381"
                    if gmu:
                        ramdisk="1bf0a2a0584d4b2ba7f902aeae325f10d492df1bd56b3f0a61af7f79d4e4577f"
                    if graphics: ramdisk=pagani_gx.GRAPHICS[gx][0]
                require(live and manifest["entries"]["identity"]=="4ba23a995e9409554bb5bcc9f3f348053318dca9a931ae0a1e53af35ed063a83"
                        and manifest["entries"]["ramdisk"]==ramdisk,
                        "Unexpected identity or root volume")
            kernel=hashlib.sha256(driver.read_bytes()).hexdigest()
            allowed=("9fbce02309914870308a9a43a5613a1a15bd03707b02f664e898db7726abb2f2",) if language else (
                ("ccc84ead24abe23e537e15ba478fbe597415e0e2e773f1ea23ca5addf06cd8c0",) if manifest.get("s3910") else (
                     "c008117680403477159925e6ee31f64fcdb4272f8e4f54f3a26fa9bb5442252e",
                     "8db2e420f927b636345c241e6bc808fe7b616c6a649feb18a5c535e646502d12",
                     "166a78db9d6bfb58dc515c7e406da26afb7df8ab624d8e717b802ce497c832a0"))
            if gauge and not language:
                allowed=("0b477e92da3a33d5a801993c9bceab731062978ecdf0e11d1d7b83b483a9a521",)
            if survey and not language:
                allowed=("1d0c1dfe782c3d2f7ec0d02ed6d6081889d628230b4b96d90c2e46383ee5d5d8",)
            if cable:
                short_gx=gx and pagani_gx.PROFILES[gx][3]==30
                required_loader=("e512aa74b77dd3f25f6f0051f94f935ba2ab5de342b0439287bdb649fa43e3fd" if short_gx
                                 else "30514c22fa48c557d8a1fe65e6cf4cb317fdeeda481cfce277fbeebee50d7f42")
                if graphics: required_loader="4513c5c15e49210fb3c9feab60925b333516c23a10223f691dd282d887c99d51"
                if gx in ("trace","mps"): required_loader="dd38a1212fe2140153803c097cd870ed0091d9ecd44712c04f579cb004db829a"
                if gx=="surface": required_loader="96f4482d41ca28c57eb4cb8c8e56664e92bdf6ee424707b3b873044e1c8c02b8"
                if gx=="journal": required_loader="d9bd37cc47cfca73ed9dabebd560f409c5052c2cedcba7ce2f79c92c5b464324"
                if gx in ("render","native"): required_loader="cbe55e5515f5ef35ba47cab93d4dc61175ee59c7c00c78383773ffd135b83867"
                if gx in pagani_gx.HOME: required_loader="4bfdf822254fe6c0016c5839e063dc637d1bfc6887ec0f11092e1e212da02fea"
                if gx in pagani_gx.TEXTURE: required_loader="691225599bdb0cb1d3f7917924c22f65b56d83ccd31b9e536ef7a82173386bfd"
                if gx in pagani_gx.PERF: required_loader="e3be4adf20a6aab528caffa98a54aa5827f81f70b57fede48205a23bfaf469ec"
                if gx in pagani_gx.BLUR: required_loader="47b411ff048158f428e0705826c016b7675dfa02d0846d4f47798a1640e671f6"
                if gx in pagani_gx.WALL: required_loader="47bdb88aaa288198868e8b9cafee8c7463b03fffeefbe08ad77be2b4fa720bfb"
                if gx in pagani_gx.GRID: required_loader="d3ab3f9e690ed770168f987a8e98012a065755975c122e356bd5937016f7fe16"
                if gx in pagani_gx.STUDIO: required_loader="3848f0dc04fc01cc976571d28b794e1921612c7543de3b8dae9d412b96302a40"
                if gx in pagani_gx.WITNESS: required_loader="44427c2fa72a73245747ac6dced7d85ff75d19a1b4a180e9b3230249e3b699a9"
                if gx in pagani_gx.LARGE_RAM and gx in pagani_gx.CORE_LIVE:
                    required_loader="55bb21ef2bb55e336a54fe34735a0f8defac2d12f3b87506cffdd9fa9cd29d13"
                if gx in pagani_gx.LARGE_RAM and gx in pagani_gx.WITNESS:
                    required_loader="d883713b024426c42efa410bc9d556e4ef8edf787c107bf97c86c683b5331ccc"
                if gx in pagani_gx.ALLOCATION_LAB:
                    required_loader="f8abdd65150944ec8e8fb25736a01c6e8341afd156a307201c4156d4d1942059"
                if gx in pagani_gx.CHAIN & pagani_gx.ALLOCATION_LAB:
                    required_loader="5d904c51dde5c8017c9311fe5280b2316c24914a53ee065246b472a7c93c85dd"
                if gx in ("adaptive","demand","prefetch","cadence","coldmanual"):
                    required_loader="70c8078be4c42eca90cad8e127c0a6543ca3f380d2b1dd4fb8238b6b35e47ed9"
                if gx=="response":
                    required_loader="afbf7e93dbf82ebe84f564066b020037bd786c85749a49374a3d43a3bbbaeea7"
                if gx=="responsepages":
                    required_loader="7492ae8fea212c7a98d5451a9a6b07f787d8bf7aaa0264801b68e0c82d599edb"
                require(manifest["entries"]["loader.efi"] in (
                        ("a4d59e60a5393650cea3df343a963d5b4dad97a1a224f6f1aebca03359993dc1",
                         required_loader) if overlay else
                        ("ccf25973018a885ea7fb1e520f7cb476567853d357893d29382bdde4c74007a1",)),
                        "Unverified power report loader")
                allowed=("9fbce02309914870308a9a43a5613a1a15bd03707b02f664e898db7726abb2f2",) if language else (
                    "ceabbb44c411921f18d37b6d3e07124fbbb64ebfefe27e559a7b56c9648d367f",)
                if language:
                    require(manifest["entries"]["loader.efi"]==required_loader,
                            "Unexpected language probe loader")
                    allowed=("9fbce02309914870308a9a43a5613a1a15bd03707b02f664e898db7726abb2f2",)
                    if keys:
                        allowed=("7a700b88da1e560cf3338030bf80e3267ee20eef34ce1e4dd06faa7684e1ac8c",)
                        prior=(base/"dsu-font-language-test/20261215-145923/verified.txt").read_bytes()
                        require(hashlib.sha256(prior).hexdigest()=="6a6f9982a4ffe923ea3123f09c3a04383b596313ca119a8b638d4d5b5d607820"
                            and b"zh-Hans y=25652 height=852" in prior and b"zh glyphs=1" in prior
                            and b"language skipped hash=90c17331ef566ef5" in prior,"Unverified language row")
                    if gmu:
                        allowed=("8f1a187f501e5d49b0f984d9380ed604c628fa06034eb83fe28c40ae53d5e9b0",)
                        cx=(base/"dsu-keys-cx/20261215-150809/verified.txt").read_bytes()
                        require(hashlib.sha256(cx).hexdigest()=="f3687c22f621d422ea4b88bc60155545bb89103b245df5fb4eeb074295a1b728"
                            and b"CX restored=0x222f801 expected=0x222f801" in cx,
                            "Unverified CX baseline")
                    if hfi:
                        from pagani_result import summary
                        result=summary(base/"dsu-gmu/20261215-153236")
                        require(result["log_sha256"]=="955d40458f4fff13b1a435f2db8c03a7f069ffd65fea6629b9b7f19aa63e023f"
                                and result["return_timer_seen"] and result["base_checks"]
                                and result["dsu"]["writes"]==result["dsu"]["errors"]==0,
                                "Unverified GMU baseline")
                        allowed=("06f924f45adc5cbb49339e2afcf29eee136e4833408f14c06840ea09e45d070e",)
                    if gx:
                        known={"route":"355a781cdebafbbda99df8d84f17a8f26ec966082753f58157453daa0c0ba036",
                               "contextmap":"94e8b14d326f5e37f829b085d303d36e315eb71a477342c095c5da62fe37e821",
                               "power":"bc0d1f6981ca2b28bf9c4ab2d44774e303b12a766c2f535eb229fa6e2ea963db",
                               "cp":"f9001c22010e22c28ec064da11573f359ed795180ad46059ab851ec59b397bc6",
                               "submit32":"7ddbb5f39f313d4fed65276ddc8c64b0712938ceadfcf058e68f9cdf8de8978a",
                               "service":"ce6b6733c3ce8f2e2c8ec37915b07fbf5f61aa6afb0a3b5b3d606568449c2a46",
                               "draw":"88b714e0a429e2ba4206691cc8cd58aa52f824f7fc6787a74928f919f437264f",
                               "metal":"f78ca5fb7afb6a0a0678e0caf1deeed86ed99b44cf035faeebeb3332a8f7d153",
                               "trace":"1be21ce191db9d944f15427855551ea524cc66223464d336fe62235678628bd4",
                               "mps":"485bf48a097fce0435a6de91999bde3903280a8d6a24b6ef9efc228ffe148f10",
                               "surface":"2becc8d22e7888d7d42dd5f7461be9ed06be8d16fcecd9475885009317de2148",
                               "journal":"276a714a97598280f2bcc93b291af6ce2b7e730a96bf5e11cd17311a64760af7",
                               "render":"91215c3bc28b1050f07800ebe5cc152418d88d6e773fbc3d881cdc999af318ad",
                               "native":"b7cb918fc7229b1a2667b4b7dffdcba6f9069bc07bc68688be076c035d3f3ef0",
                               "home":"849923580fde5b7006ee5c844d5728b39ad5b04a6f07d4a7a91866a68a6a972f",
                               "fresh":"f08afddf643b9cfaf82a012ca5067656f82adbc0bb3065f9283255fa77de755b",
                               "desktop":"963435fb5423add3006b15c16bf562f197283c6b02075ae001e8b1ca7f55f505",
                               "offline":"3f33694a7ccc02f684bce1bb3ec0a23530a24a10acacb13ea216f9489b3bdc42",
                               "pace":"0ea7e86643492613d5b2aa169cba09317c7e1fc9a3e128ab394230b1ca17daa5",
                               "glide":"48cba255c664e1ec785f287ea08c61a544951a0b00bc3235e9084ef000853748",
                               "async":"045ffa42d9cea8c6736bcd1e65191b8d16ca19df282e24c4ac29dbc99a133981",
                               "blur":"35a95aa04872b22d5c50e36be018426f7321211f7d1c911f225b5aad67853a12",
                               "fast":"03b79a911be6c54931831721647be2c0b1200bd99ad4dcd40d18e5f9ca8d7b1a",
                               "scan":"8bfd92bb1bb54b11bdbc69b62554c12a7c9590c2fef3350630d50a94d6daa4e9",
                               "wall":"ff22e86c0ef35c0ccd3c6354597f031c746e7a069cffbd4100edcd905c9f3bce",
                               "passes":"70352019c5a9c2205c336116f1a2728865e17191c2986273958c81c536975fa0",
                               "phase":"7910fe5ffcdc051c7d845d56a2295a6a71b397ff237fd6e70d61d7bd5233577c",
                               "pages":"9c5a4f666f4586145f6772ad901ab9761b3bf36a913615b138b4d3a4a0fcdbe4",
                               "stripe":"b0a657136b09fc169e5896019d42f75026caffc3b04e9605d1ea0de14537bb04",
                               "reuse":"02ca4345e3916202d19e295261fa7904044c6a2b6a614564527e1fa050118ae6",
                               "family":"a40b15dc7b06783dc6dd42aaa1bfbe2066910e4d8efe06fe661cc78cea439952",
                               "repeat":"2d699415c2f625d5075bb7ef4e8599cc8b32c7eae68c71b9125084c1e99947aa",
                               "inspect":"edd0333294bc4b1d0b8e6d07c0dc916ff7a7df2dc9f421f3e17d1979a6f6533f",
                               "apple":"bc11f06ab5bd6d3978cc57891fbf1135963079bd1f088d8c2de6569e8059ce81",
                               "bound":"b4681e0fd99a64bc50785ec203ba4f8d79ccd77a35b4af7a070a083f88c42086",
                               "titanium":"84cef45f8aa40bd2cfa71d2fa2bc5455f862c5561fdfc46e5c194b0dfcccdda6",
                               "source":"d0cc20886b8a3e989f70dc61316af7872e879a129eccf63a6c29695afdff7965",
                               "cool":"741d0c64e2339e0001f15aaac823ba90fb2386bf5422756c1df74cc3d3018ce2",
                               "mirror":"38a6bd2af13ca554a925cf3c7f633fa40e252deb540d1b78f48588343e3475ed",
                               "sleepy":"70dbcd508589985b54ca1e4faacabf1ca687f45f0267537a83f63c65b7f18af7",
                               "subset":"692ecde522d7b5ac8a1322d396e793f74ca7a884e55ca10e4dfefba25f36ce4d",
                               "capture":"36e1701dcfb1cdc0d0e9f971ec21820ee31a03b9beaf5aad2d8e354c7a3d6610",
                               "audit":"7737deb0777a35eb7e11bbbe663e383e60f6c3a06b67f5e5ed7aafb44dce4c16",
                               "proof":"add3a3f92237ca45158270d434437754a7c524b4017b64c4d5a8b01037258271",
                               "pagesafe":"5700e804c60d3386dbf40c344e56232eeece1f5ac0fb0dc5a70c14d74088e437",
                               "renderpass":"2c42d89470c1ff6747230822de8d12c85630fd2c3f1d08b083fc6a5d67cd5cb6",
                               "subpass":"4c61790f224560cc92b1dec85330a0049c928003aa5ef7e3f7134bb21cd6db3b",
                               "replica":"4859dfef3324fa1001aa4b3444f80589a25733d9b7582da43643e28274083191",
                               "subwall":"3a621c00cfe7fe7af114e4da77ce59ec7efb4629700b252e696f2c1fdbf4a28a",
                               "staging":"09ac7c86d4b7ad1368681e3bc1957568e6a7ce6a5996cbd581a1048c4fd05c9d",
                               "offscreen":"0b2e9237aef78f64d1c2936749b17a787db77f856e00ef33ea2ea85e20d91cb6",
                               "lowfamily":"fdb1c3c42ca5bcad436f64cf578bb9552ab4c889fb29e9fc86ce0d5a87824765",
                               "still":"e0b81a85a823fe7a7241c64eae3a1316fe4b0e6bb9068fab41846018f3f99702",
                               "unmerged":"ef34c3a693df25a36babafe729c3d0977e3a7db99e77c4399e7e41c35db424e5",
                               "owned":"8851df633fbd13a7440f1542164481ba522a6d59342e5c00593762f44a6229ef",
                               "culling":"6fa4ecdbad40897641be141f46744218984ad08d7c784ef2270879eec9c1f591",
                               "geometry":"715ae35833a1ae72d9f2b6367927d17549955fc4d010442f5066336370fc6d10",
                               "scene":"fc2fc205786f9f574d899bfcb37567cfac3c99a3c08223d8194e7adea29bdb58",
                               "raster":"86c88a2e424781c503e50ac3d6a01c0d09620f260d11c7130bcffcb7d7091c9f",
                               "separate":"98ad8e280ce5e90dd9b4fca813d7aea839993cffe4df42085db6585189db6ccb",
                               "nativeglass":"0dd7ffa883bc1fb7dfe3ba9b4dabf1d33e781b814c1aabb85711dc2dcf53e0d6",
                               "lens":"cfd95a18d8df9cee548190a5344fa2c19fcb074060b1ee2aef573f8c8ae6f0d9",
                               "generic":"8377473ed925a21c69fa30234eda8aa3fa07633b58e5cfd3a9ded4a23da2f55e",
                               "stream":"4b074d63987c44460deb5dad941db214cbba1ba8243dd0eb3d915f818e438374",
                               "silk":"34c50023edbdcbfd3eca592f6ef098e29a977b9425021d2070359d36ca2e8793",
                               "canvas":"b283b489823fdcefafff5b8c544800bc5e9db3f100ebdffae05055f2a36e7c5a",
                               "library":"7da40f0817b8594bae540ed86f1770534e1f152d361c93435ce34458b2964bd0",
                               "split":"6d6293e966e9102b6d06be7118488b0ed6131e506614157221286aad3bbd278a",
                               "hints":"88d580782cf57c52057ba3bb020dc65d8f8dcfb889ebd31f37c755503c5a08a3",
                               "detached":"88afe2dd35246eab5d517410491ac1ae31d2fde64d2397a944633a26b4c70214",
                               "quiet":"f5503c5ccc07d00a908cf009e3e6529bbbd8d7eb51968a74ccc17c6e02c22a6b",
                               "even":"a2ee8332971185bd7f2b72038e45bf06d1b7a5a8d461813e16c6c5650aca4b32",
                               "held":"c67f02e22345d1347e784b73259c1fdaa95ea1cddfe0109861f7ed942e1d9ee5",
                               "steady":"495bb0a4b30ba964dec604f71d4e95a3af601520452eac372b86767702e2b88f",
                               "normal":"637a6120e6777b48d8d13b62f3a0f8648cc8150694807dd2a9747934e684576d",
                               "silent":"9bf0eba7cb0ce48e6735d75457f2fd70cc7be6c1dda9be0b097d96453e57c746",
                               "track":"37ee1f6502ea55c6ccb88311619358febbd15f5c14634cf96949478ce308c163",
                               "fluid":"c52542711181309fc8908b6a744f3674d070b37b718a566b0a63937431beb820",
                               "float":"a8236635723aec5e34a01f43a368926deb9b12f196d4f0b76bcb35b3b6cf0211",
                               "flow":"cfc5b33e0122fb872a86b7cc37836a9528261a260efd0512557996dd8cb8e030",
                               "dawn":"65abbb0d28b29dbe7b470c6452399d952b1d79eea341479053b951164c576495",
                               "day":"b9ee709c7610e4728f20ee0f92d6c1be5eb03be57c9fbf0f20b24be23f3e03e7",
                               "beam":"de9bca1e40703363deebe31b0127cc094bb87b96661b4c0e22d480e1139c052d",
                               "sun":"5ae31797a93a1027cf25cbafd94837906c13118258de0cd885274a48a32dc8ed",
                               "slab":"fce8a0dff377e7e2126fc0f73fb9332431096a6eff7d6ea6fc910851c42928d7",
                               "clear":"cd74cb5af71032b0c89cb51aee9677e1926338c82ad713f0b02b00e71d2bfbf4",
                               "calm":"049fd0ea0a21ca2b81db00da00a58683c77790091a7021b674c0158e005d5ef0",
                               "swift":"dde93d6c8f98fe055ad2206cc261f3ec99a71505aabee054aca9fec143836d5c",
                               "breeze":"67c52cf6554f737d3fb84bce9f1128a99421a84b8a33d7ade171b55087e59479",
                               "twice":"16328bf74425de68ae72eafe2164cd96cb0434f05e02b5701efc39dd823a5c24",
                               "double":"45f7d12dc8f6c0dd1b670b67fa5406a3502626408c5102b7cd87b51cbbc435d0",
                               "pulse":"006f76262852c108b0b397c8f68db941bdda5d91635b3214c634f3b5406e97d0",
                               "chill":"9d33faae555d8c24b30be0a7d0d357229d17f135da3e12cd682b716de0baa2b6",
                               "tempo":"efd88d1126f68b93ea68765b32971b5e94ac063d1c349824e182751a0227d821",
                               "lake":"8ef81b8804334d1349d4932aec920d30ac8e763293a639894689eaa88af3673f",
                               "trio":"115f1d58b93207c5780588c37e5d0fab6db121f970cf7b9f1b09f746c681320e",
                               "triple":"8cdb45d8bbd38e4c27d066b913781920e32703eb37dd8fbe9cbdf75d53f3762e",
                               "ocean":"7cf7ffbeec13033be328a10b2ac8abcec2affc5b64771094975a18ca19b2dfa1",
                               "desk":"8239840912fd35d208bd9422c972d4667af43166ee20a708a4f8eacb6bf89c49",
                               "hands":"09c4e7ae50708b899141fcb567987485ba2edaca4badf345edd029e09f76cc1b",
                               "river":"360ed21556dc4f14e421da154aa7f9d2cf090313c9b38426ef7b828415ade49a",
                               "delta":"59f0c31f8c721f9ba1d98cefea19d427f20b0521df7f1db96324c67b40145197",
                               "table":"0304f9f7760f00d1f17c966dcd3c69f46bbd6608c6750c0eb6f2239b1b993c57",
                               "direct":"2c34211d16ab3806eae4dfbfc86476f9759733135ee5bb26163744067532b3dc",
                               "tide":"508641824efaa4eb8380582596348ff0dc1bbd740652bf27998c4735bfc74c6c",
                               "brook":"a942753688c07ba74d44aa3f4a7b9123938db4c488bd506560f77ac6276400e8",
                               "surf":"243a5a6f15d54e22342cdc0e45f5d2dee45bc0afcf6a62d34fe5c8b927448391",
                               "wave":"56c59642e6e54f7d3d82e8dde937ee0e3f08a186f0eec09c11ff6f9c56723fcb",
                               "glint":"4c7430b4e8142874e28d7f4af6b587038a3fdaadec5faabb83f9e5703ad964f5",
                               "vista":"f0204bcbc600ed84bc8180f7f8c276b21b9b1667740b0879e4eec1a0fe187ad2",
                               "swipe":"75cee91106b40717438d5c0a602bf529d44eddef8a1987aeaf14ef5a5aa1c4a6",
                               "mist":"73f3dc51b487c3e47cb5b2341ffe6150e3a44957ac26e82959a82cda0a2cb124",
                               "blue":"14b5724cf5a6253ea299cce1e13df6aa0513fbddc940ad7ad2cc7536fe716414",
                               "palm":"1bf316698905ef311ee9499957ea09ea0db51de7bf03a117868495b09fe60b44",
                               "gleam":"0ec061aa985666f2daf387f5bafc079f2a170e146b75c0d09398d3fd016c2047",
                               "aurora":"b8c6599e6a9adedfe18039873477bac55a7fdc552e9626232a6091a08bfef788",
                               "hand":"46d35f30e55c2e29bb4bff3b2484953249cfd9ce3d462364f44bec78b715bd04",
                               "prismtime":"cfe0a894cdf230863afdf55d944c1f327966ad2427ab8c8413caf86c6026c444",
                               "tally":"a86aa0646d4e3b98a7cf74ad4824699b9fe140844b1d48155828d59b0d11448a",
                               "unique":"9cdf390893b083ebf7fa0f12b19c0d2abe4ba6d32e1af169dbca587ed81c78f4",
                               "nav":"d26f2e69873c21fe7b9f54937c82b2eb3f94049b181d9c5026e7c2e676dc452d",
                               "ring":"c78c5e5b805707f7081eebbf51c5f979f8a691d43b22cf995a972260de550a8c",
                               "lead":"1904d4e764bc89d71d6e51d458ce289d8387849efbdcea5dcf72eba292362b9d",
                               "scope":"af029385e6ef3a68b44723a05cd2f199d654e8bcda23ff21c19e2c94bb35fe9f",
                               "trim":"bf8a792e19bd689613a751c094ab4a65131cf77c522e42e9f2d02a85ac2ae2b9",
                               "labels":"22ca776ae96169534d591571a45d234ba70fd40ee1df4c5ebc2a92bcf7512964",
                               "reread":"e313cb998973f9ef8b73f1808113051393689046090bc553a104fa87c109b0e2",
                               "constants":"4e0af242e94497b17179bf4079ac7f9aa6073ce85c28544b89685f494546e59d",
                               "fifo":"0ee0bd9d10ab56fe1da167d9ed4b3f060150d86764254e5fd7c27bbdc6bc4085",
                               "planes":"37b2c046e5bc3bce1dd72d69397df92c25e0e7f3684b5906d5a56f34bad8bd24",
                               "compact":"c2df1a81ddeb16fdecc824ef5fe4be8cbd1da7cfa3c39b443fc4b7663ae5acf7",
                               "phasecut":"cbdfc656d7c04a6990cab9b2ac2bb93542d3e07a8dcf89d52d83ee7ec29a0fa5",
                               "flight":"0a243cb1f0a0ca9f3b21f4a90e121da7f5057da8bdfe7df12167784074fb015e",
                               "slices":"8b00d00504a4f26edeed9ddc01048410c0304b3e4b2228c3e8a9f752c0602236",
                               "pieces":"2484edb57f510bffc79cb2c834f75c4fe68aa71b9703a69fa08756a020ea19dc",
                               "snow":"74a3595f6c4333379fa0c3c8697e27eb859ec7cb33eda06b9af364abefdfad0a",
                               "flick":"e2afd0a1e83b7c224abf6fce505831022e8926f40d0e2524809e4f6eb2f4955e",
                               "turnaround":"2bca3da9bbecf9ac72f8c7e2e77b5ff7d822da2b776992ccf77aad304b0ad188",
                               "orbit":"d9992cc3461bce25019c0f35c195272ac6e5978eab6ce58fd8e12b364bcb055c",
                               "palette":"889c5cc8f19597bc4044fa302d69e4cf6e1d64a9ddd78cb4c164f5ab4014158a",
                               "studio":"f23013102617f05d8e1e88ddec6bb46b3b51b1d9ddd373c7d050d6f6b8ea116a",
                               "prismatics":"e600e231893b40ae47927c4350a895f5f5574fd73a81c3970f6831cefe87df3a",
                               "pigment":"f5d3d6dd4d1c4356ae31fbc378d6934ed93efa30a0ef04ffc2717ab4c49e64a7",
                               "witness":"4372f51d6a119aff70e24cca0a3908b53ac029e1b835dc4ac4bd2d28b6320625",
                               "pastel":"832236db86ee68c81e414bb18a7926b83d04cc2c94feb81509f255ac03c45a0a",
                               "fresco":"10d6620e509ba50944dddb695f384840459cb63dcfa3bb531c62acbc91291bb9",
                               "ochre":"a8e4b2c6852a0e9c173c24d46a442b3682336549f576f4a54bcc3808e2ecef78",
                               "cerulean":"9b7daecfef7d8440fcb3acb6bbc34d3c929b94bd2e682717ea2a6e7af587f5da",
                               "lagoon":"00ff3a111e8bf61ce257338d2e3c8742fa3c8516a6b9baa1e5b898f72831ed0a",
                               "flint":"4f4a8ad3118a5ead0d7c190aae8eb3ac1029d9a2aa10b95a4f21cc42b67ca8a6",
                               "quartz":"e38bb20682da46a75259f0af39599d7f9cbbc63546e4ebea254478e7409f8711",
                               "mica":"d8c12aea842615ac449a33104da654f56f645a6e235dee0ced48032e762807b5",
                               "jasper":"2e1599af4de756f064ad529bffb0eb3ecb1c414ac760c3261e6dfc18b2185c40",
                               "birch":"d3a36a0f1a508536840607cfc4867c2967caefda007da1029278d387194e5997",
                               "coral":"0290751de0473789648185059e6d003a78eb3774edc4b56b1a0c74230d127cc5",
                               "basil":"a82e67eeb5a1a74ebe72e5c3f34c64a9e23b9f45ef981c1c1ea9ab60d8057416",
                               "morning":"d4bc50650911b1c69f3a0851f7c9cddc1ded7bbc78f66c31b8d7a214d1cbb04c",
                               "touchstart":"dd2f54ca285045da982c01bff104b0cdb2f5be8b1f16638bbf7a66998075a800",
                               "daybreak":"8b9860a7942c514f8e7da1d77f53ddd40adc687456cc528352704c8b0830ee6a",
                               "finger":"76bfa3754c73f55f86cf65923abd8adefe3d27f794b3d0217275c98dcc458eb3",
                               "glacier":"1c890c7f1b7019350f75b6fe070dd83c70211a3db38dd2e5f6d8e425e991f600",
                               "freedrag":"84d2efd21af3e8d54d5acf11a072161bf810bfb7c84d2d83f3481c4118dc836d",
                               "drift":"25e5fba686380e8a5ecd6a493135802b45fc23c646e5f42ea384bba80d68468b",
                               "winter":"cf7edc1e3832a8d4c4b518354faeb04813854c386f1f2fed749c4584e91096dc",
                               "ivory":"e414cae73049c397ad9f7288998acc8f17a2c48f4c58484b33c449a4d1db08c7",
                               "linen":"1ae84cbb109fe68fd69fdde17282bc38658f43dea71279b794edc833cb06ed0d",
                               "cedar":"3e2c03df08f1a05f3ce55bc7e7b5625eb23cc2c2c09e37898af0dbf3861d5934",
                               "maple":"260d8c562582e4ee0a82fd8c7eed75f3bebebf1b024d39c25e22c8f24c9a3e50",
                               "ash":"1c96aff5e6462bf09922bc656b9eb36144c938a1c999a27e99d79c8b05ef5dde",
                               "elm":"e93bf3935514158a958d23b3ab9cbd779bbe38cb576e7e0bd0603e97deec8e4d",
                               "spruce":"4b217ec270bd03aee8a10ee07eb10b4744be1ea4151a2a3edc46ebed8662835f",
                               "rush":"0f0a967c1f215f77cd5fff1b5b74e6b0f64e483ace2c2712f9b2eb417350ff7b",
                               "fir":"a86f5f99c244b1ba842fde01e502a122595de94908094ca70e26cf3ab958cf97",
                               "willow":"dc50c0f0492abb7fcde15f8b1da6f7c6b087f4e186d60761c43325ba82f795ad",
                               "chalk":"e39c28f1bc1660bf101af83c8e00a7c5739cfba7b5b96cb8a5a0c4e1b084600a",
                               "manualglass":"2815e2f271c0841cedb6e9e586d3e02c8e8667f87899f3e7e731b797190e7c43",
                               "folio":"e7302d9f8d1375cd8bad87a784ed362a700b0adbfd4a2914b3971f1d170ac537",
                               "touchonly":"0b82add3275ae264a50d9f0066f03b8cf6a09a171f4d45ff23b74c010461cb81"}
                        known["cadence"]="bde2a25efc2f55ac0e389056c854c64b39c2b38af25cff9973402edb87aed804"
                        known["prefetch"]=known["cadence"]
                        known["adaptive"]="a5ad95a950adcce372e0cdee037178745549422c2a506fa712f7aafed373671b"
                        known["demand"]="8e3cc61fefecb9925b6c8a00e013500219befd8ded487d38936726f043df697e"
                        known["coldmanual"]="ca5691ff38f4738fcf37a7661e15613a48e15a34cf535ae84d011de1e2dd5d7c"
                        known["response"]="c370c72698643e7dd471e5236a1895e00ad987f570e454552718bfdb087f6b20"
                        known["responsepages"]="5e6c27ac1e09079aad860284b61ac43638e89ec0ec1af35042c838c14a897871"
                        allowed=(known[gx],)
                        build=json.loads((driver.parent/"integrated.json").read_text())
                        require(build["gx_profile"]==pagani_gx.driver_profile(gx) and build["requires_cold_reset"] is True
                                and build["max_stage"]==gpu_step and build["gpu_power_up"] is (gpu_step>=15),
                                "Unexpected driver reset or power profile")
            elif endurance:
                require(manifest["entries"]["loader.efi"] ==
                        "280f6578dd253c9ab2f862995978e9d189bd4f874c7e1e9d0bd1da53e046be17",
                        "Loader cannot supervise a 300 s USB-free run")
                allowed=("b6525aa19de95600ccbe97f41467164d60674b7b83cf9d7ea28acac0d38c12b4",)
            require(kernel==json.loads((driver.parent/"integrated.json").read_text())["kernel_sha256"]
                    and kernel in allowed,"Unreviewed driver")
        if panel:
            evidence=(base/"dsu-test/20261215-092814/verified.txt").read_text()
            require(all(s in evidence for s in ("PAGANI-TRIAL c47d5d383ac7","panel geometry match 1",
                "split pipe 0 source 0 output a500260 destination 0","split pipe 1 source 260 output a500260 destination 260",
                "adreno8: 2: completed","35 checks, 0 failed")), "No matching display baseline")
        thermal="thermal=1 " if panel else "thermal=0 "
        duration="300" if endurance else "130" if panel else "(32|70)"
        if gx: duration=str(pagani_gx.PROFILES[gx][3])
        if live: extra="fb_flip=0 fb_scan=0 fb_double=1 bl_trace=1 applog=1 "+extra
        if panel: extra="pagani_radio_clocks=1 fb_threads=1 "+extra
        metal_flag="1" if gx in pagani_gx.SYSTEM_METAL else "0"
        cpus=pagani_gx.PERF.get(gx,(2,1,1))[0] if panel else 1
        require(re.fullmatch(f"cpus={cpus}"+r" bootcpu=2 console_screen=0 gpu=0 metal="+metal_flag+r" ufs=2 ufs_native=0 "
                +thermal+r"wifi=0 bt=0 rtc=0 backlight=0 touchscreen=0 rd=md0 "+extra+r"launchd_unsecure_cache=1 "
                r"epoch=[0-9]{10} loader_return_after="+duration,manifest["args"]), "Unexpected DSU args")
        require(manifest["entries"]["ramdisk"]==hashlib.sha256((trial/("root-phone.apfs" if overlay else "root-offscreen.apfs")).read_bytes()).hexdigest()
                and manifest["entries"]["kernel"]==kernel,
                "Unexpected DSU kernel or ramdisk")
    if args.xnu_test:
        require(manifest["args"] == "cpus=1 bootcpu=2 console_screen=0 gpu=0 metal=0 ufs=0 ufs_native=0 "
                "thermal=0 wifi=0 bt=0 rtc=0 backlight=0 touchscreen=0 rd=md0 loader_return_after=12",
                "Unexpected XNU args")
    require(hashlib.sha256(img.read_bytes()).hexdigest() == manifest["sha256"] == args.sha256,
            "RAM image differs from reviewed image")
    if args.verify_build:
        print(f'Local image verified {manifest["sha256"]} before device discovery')
        return
    candidates = devices("adb")
    require(len(candidates) == 1 and not devices("fastboot"), "Need exactly one phone")
    serial = candidates[0]
    adb = ["adb", "-s", serial]
    fastboot = ["fastboot", "-s", serial]
    logdir = trial/datetime.now().strftime("%Y%m%d-%H%M%S")
    logdir.mkdir()
    for name in ("manifest.json","build.log"):
        if (trial/name).is_file():
            (logdir/name).write_bytes((trial/name).read_bytes())

    def log(msg):
        line = f"+{time.monotonic()-started:.1f}s " + msg.replace(serial, "[phone]")
        print(line, flush=True)
        with (logdir/"events.log").open("a", encoding="utf8") as f:
            print(line, file=f)

    def read(command):
        return output([*adb, "exec-out", "su", "-c", command], timeout=12)

    def check(phase):
        text = output([sys.executable, str(ROOT/"tools/snapshot.py"), "--serial", serial, "--check"], timeout=180)
        (logdir/(phase+".log")).write_text(text+"\n")
        require(text.count(" verified ") == 14 and "GPT copies" in text, "Incomplete baseline")
        log(f"{phase}: GPT and 14 boot components match the original backup")

    def variable(name):
        reply = output([*fastboot, "getvar", name])
        match = re.search(r"(?m)^\s*(?:\(bootloader\)\s*)?"+re.escape(name)+r":\s*(\S+)", reply)
        require(match, "Missing fastboot variable " + name)
        log("fastboot "+name+"="+match[1])
        return match[1]

    check("before")
    require(read("getprop ro.boot.serialno") == serial and read("getprop ro.product.model") == "PKX110" and
            read("getprop ro.build.display.id") == "PKX110_15.0.2.101(CN01)" and
            read("getprop sys.boot_completed") == "1" and read("getprop ro.boot.slot_suffix") == "_a",
            "Unexpected device or Android state")
    original_dsu = None
    def check_dsu():
        nonlocal original_dsu
        require(not read("ls -A /metadata/ota/snapshots"),"Pending OTA")
        if args.dsu_test:
            # This RAM loader matches the pinned hakios27 LP metadata directly.
            # The Android DSU selector belongs to the user. Never switch it.
            status=read("gsi_tool status").splitlines()
            selected=read("cat /metadata/gsi/dsu/active")
            slots=[s for s in status[2:] if re.match(r"^\[\d+\] ",s)]
            require(status[:3]==["installed","disabled","[0] hakios27"] and
                    selected in ("hakios27","emui16t338") and
                    all(s.startswith(f"[{i}] ") for i,s in enumerate(slots)) and
                    sum(s == f"[{i}] {selected}" for i,s in enumerate(slots))==1 and
                    read("cat /metadata/gsi/dsu/"+selected+"/complete")=="OK" and
                    read("cat /metadata/gsi/dsu/install_status")=="disabled" and
                    read("cat /metadata/gsi/dsu/hakios27/complete")=="OK" and
                    read("sha256sum /metadata/gsi/dsu/hakios27/lp_metadata").split()[0]==
                    "156e74939b4ca30e570c3b853d7a80a56ab8df0031de1ad36e1c4d2531a415fd","DSU state or extents changed")
            signature=(status, selected, read("sha256sum /metadata/gsi/dsu/active"))
            if original_dsu is None:
                original_dsu=signature
            require(signature==original_dsu,"Android DSU selection or inventory changed")
            # All sectors in the single extent specified by that exact LP record.
            digest=output([*adb, "exec-out","su","-c",
                    "dd if=/dev/block/by-name/userdata bs=4096 skip=3365376 count=1216183 2>/dev/null | sha256sum"],timeout=90)
            require(digest.split()[0]=="86b742e22fe4d209a2c9c082a59ab144e3441a5caee06f14dc18c97ba9e09e45",
                    "Unexpected on-disk HakiOS content")
            log("DSU selection and inventory verified, full read-only APFS SHA-256 matches")
        else:
            require(read("gsi_tool status") == "normal" and not read("ls -A /metadata/gsi/dsu"),"DSU pending")
    check_dsu()
    require(read("cat /sys/class/power_supply/battery/health") == "Good" and
            int(read("cat /sys/class/power_supply/battery/capacity")) >= 50 and
            50 <= int(read("cat /sys/class/power_supply/battery/temp")) < 380, "Battery check")
    require([int(read("cat /sys/module/ramoops/parameters/"+s)) for s in
             "mem_address mem_size console_size pmsg_size record_size ftrace_size ecc".split()] ==
            [0x880000000,0x240000,0x40000,0x200000,0,0,0], "Ramoops geometry changed")
    if args.dsu_test:
        log("PKX110 DT verified, only RPC identifiers and normal/reboot may change " + refresh(trial/"live.dtb", serial))
    (logdir/"live.dtb").write_bytes((trial/"live.dtb").read_bytes())
    require(read("sha256sum /sys/firmware/fdt").split()[0] == hashlib.sha256((logdir/"live.dtb").read_bytes()).hexdigest(),
            "Live device tree sync mismatch")
    boot_id = read("cat /proc/sys/kernel/random/boot_id")
    require(len(boot_id) == 36, "Boot ID unavailable")
    if gx in pagani_gx.LOAD:
        # Recheck at the end of the read-only preflight. The phone can be
        # picked up while the multi-gigabyte DSU inventory is being read.
        power_state=read('dumpsys power | grep "mWakefulness=" | head -1').strip()
        require(power_state=="mWakefulness=Asleep","Display in use, skipping temporary boot")
        sensors=read('for z in /sys/class/thermal/thermal_zone*; do case $(cat $z/type) in gpuss-0|shell_front|shell_back|battery) echo $(cat $z/type) $(cat $z/temp);; esac; done')
        temperatures={k:int(v) for k,v in (s.split() for s in sensors.splitlines())}
        limits={"gpuss-0":45000,"shell_front":36000,"shell_back":36000,"battery":36000}
        require(set(temperatures)==set(limits) and all(5000<temperatures[k]<=v for k,v in limits.items()),
                "Unexpected temperature before temporary boot")
        log("display off and thermal preflight checked after full APFS read")
    log("PKX110 _a, DSU "+("hakios27 disabled" if args.dsu_test else "normal")+", power and live DT verified. "+img.name+" "+args.sha256)
    output([*adb, "reboot", "bootloader"])
    sent = False
    deadline = time.monotonic()+90
    try:
        while serial not in devices("fastboot"):
            require(time.monotonic() < deadline, "No matching fastboot device")
            time.sleep(1)
        require(variable("product") == "sun" and variable("current-slot") == "a" and
                variable("unlocked") == "yes", "Fastboot device, slot or unlock mismatch")
        result = output([*fastboot, "boot", str(img)], timeout=100)
        log(result)
        sent = "OKAY" in result and "Booting" in result
        require(sent, "No temporary boot acknowledgement")
    finally:
        if not sent and serial in devices("fastboot"):
            log("Returning to Android from stock fastboot")
            output([*fastboot, "reboot"])
    deadline = time.monotonic()+(480 if endurance else 300)
    recovered = False
    seen = False
    captured={}
    tries=0
    reconnect_errors={}
    while time.monotonic() < deadline:
        visible=recovery_poll(lambda: devices("adb"),log,reconnect_errors,"adb devices")
        if visible is not None and serial in visible:
            if not seen:
                log("ADB returned")
                seen = True
            if args.dsu_test and "trial_id" in manifest and tries<6 and "early-pmsg" not in captured:
                tries+=1
                for key in ("pmsg","console"):
                    if "early-"+key in captured: continue
                    try:
                        capture=subprocess.run([*adb,"exec-out","cat",f"/sys/fs/pstore/{key}-ramoops-0"],
                                               capture_output=True,timeout=8)
                        if capture.returncode==0 and 2*0x9000<=len(capture.stdout)<=0x200000-12:
                            captured["early-"+key]=capture.stdout
                            log(f"Early {key} length={len(capture.stdout)} digest={hashlib.sha256(capture.stdout).hexdigest()[:16]}")
                        elif tries in (1,6):
                            log(f"Early {key} try={tries} rc={capture.returncode} bytes={len(capture.stdout)}")
                    except subprocess.TimeoutExpired:
                        log(f"Early {key} not ready")
            ready=recovery_poll(lambda: output([*adb,"shell","getprop","sys.boot_completed"],timeout=8),
                                log,reconnect_errors,"boot completion")
            if ready == "1":
                break
        elif (visible is not None and not recovered and time.monotonic() > deadline-240 and
              serial in (recovery_poll(lambda: devices("fastboot"),log,reconnect_errors,"fastboot devices") or [])):
            if variable("product") == "sun" and variable("current-slot") == "a":
                log("Returned to stock fastboot. Requesting Android reboot")
                output([*fastboot, "reboot"])
                recovered = True
        time.sleep(2)
    else:
        raise RuntimeError("Android did not report boot completion over ADB within the recovery window")
    if reconnect_errors:
        log("Transient read failures during reconnect: "+json.dumps(reconnect_errors,sort_keys=True))
    require(output([*adb, "shell", "getprop", "ro.boot.slot_suffix"]) == "_a", "Slot changed")
    log("Android _a boot complete, bootreason="+output([*adb, "shell", "getprop", "ro.boot.bootreason"]))
    current_id=output([*adb,"exec-out","cat","/proc/sys/kernel/random/boot_id"])
    require(len(current_id)==36 and current_id!=boot_id, "No Android restart")
    def root_available():
        try:
            return read("id -u")=="0"
        except (RuntimeError,subprocess.TimeoutExpired):
            return False
    have_root=root_available()
    if args.xnu_test or args.dsu_test:
        diag = read("dmesg | grep -E 'ramoops:|reserved.*ramoops-region|pstore: Registered|Could not read input file.*console-ramoops' | cut -c1-240") if have_root else "Android root not ready at boot completion"
        (logdir/"retention.log").write_text(diag+"\n")
        best=None
        for path in ("/sys/fs/pstore/pmsg-ramoops-0", "early-pmsg", "/sys/fs/pstore/console-ramoops-0", "early-console", "/data/debugging/last_kmsg.txt"):
            if path.startswith("early-") and path not in captured: continue
            cmd=[*adb,"exec-out","su","-c",f"test -r {path} && cat {path}"] if have_root else [*adb,"exec-out","cat",path]
            data = captured[path] if path in captured else subprocess.run(cmd,capture_output=True,timeout=12).stdout
            log(f"{path} length={len(data)} digest={hashlib.sha256(data).hexdigest()[:16]}")
            if path.startswith("/data/") and ("trial_id" not in manifest or not data):
                continue
            # A vendor copy can be stale. Never replace a captured pstore file.
            outdir = logdir/path if path in captured else logdir/"pmsg" if "pmsg-" in path else logdir/"console" if path.startswith("/sys/") else logdir/"vendor"
            outdir.mkdir(exist_ok=True)
            log(recover_console(data,outdir))
            verified = outdir/"verified.txt"
            if verified.exists() and ("trial_id" not in manifest or
                ("PAGANI-TRIAL "+manifest["trial_id"]).encode() in verified.read_bytes()):
                body=verified.read_bytes()
                before=body.split(b"OpenDuet: reset asked")[0]
                rank=(b"== END PAGANI XNU LOG ==" in before,b"OpenDuet: reset asked" in body,
                      -before.count(b"<unverified block omitted>"),len(before))
                if best is None or rank>best:
                    best=rank
                    (logdir/"verified.txt").write_bytes(body)
                    log("Selected CRC-verified source "+outdir.name)
                if rank[:3]==(True,True,0) or not args.dsu_test: break
                continue
            if verified.exists(): verified.rename(outdir/"unmatched.txt")
        if args.dsu_test and "trial_id" in manifest:
            verified=logdir/"verified.txt"
            if verified.exists() and ("PAGANI-TRIAL "+manifest["trial_id"]).encode() in verified.read_bytes():
                log("Matched trial "+manifest["trial_id"])
            else:
                if verified.exists(): verified.rename(logdir/"unmatched.txt")
                log("No CRC-confirmed trial ID. Do not attribute this log to the boot.")
    else:
        marker = read("grep -ahFo 'HAKIOS-PAGANI RETURN-TEST WDT-ON PSCI-SMC' /sys/fs/pstore/console-ramoops* "
                      "/data/system/dropbox/SYSTEM_LAST_KMSG@*.txt 2>/dev/null | head -1")
        log("Return marker: "+(marker or "not recovered"))
    if not have_root:
        log("Read-only shell collection finished, waiting for existing Android root access for post-check")
        until=time.monotonic()+210
        while time.monotonic()<until and not root_available():
            time.sleep(5)
        require(root_available() and read("cat /proc/sys/kernel/random/boot_id")==current_id,
                "Post-check requires the existing root permission in the same Android boot")
    check("after")
    log("DSU "+"\n".join(read("gsi_tool status").splitlines()[:3]))
    check_dsu()


if __name__ == "__main__":
    main()
