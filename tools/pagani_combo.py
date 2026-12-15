"""Build a host-only XNU link check for the PKX110 radio stack. No boot package."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
import json
import os
import shlex
import shutil
import subprocess as sp
import sys
import tempfile

from pagani_wifi_build import root, src, report, reference, check_inputs
from patch_dodge_radio import change, patch_radio

base = Path((root / "private/wsl-builddir.txt").read_text().strip())
obj = base / "xnu/BUILD/obj/DEVELOPMENT_ARM64_BCM2837"
scratch = Path("/tmp/ios27-24B119")
out = Path(tempfile.mkdtemp(prefix="combo-", dir=scratch))
k = out / "k"
dev = k / "xnu/files/bsd/dev"
mhi = dev / "mhi"
ann = dev / "annibale"
inventory = json.loads((report / "wifi-objects.json").read_text())


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def prepare():
    check_inputs()
    shutil.copytree(src, k)
    patch_radio(k, reference)
    # PKX110 includes L8B. Its RFA2 regulator is also the UFS parent.
    # Remove the donor's unconditional vote for that shared supply.
    power=mhi/"mhi_pcie_power.c"
    evidence=json.loads((report.parent/"dsu-test/20261215-125503/result.json").read_text())
    assert evidence["trial"]=="b6c17d77e842" and evidence["backup_verified"]
    rails=evidence["wireless_rails"]
    assert rails["vdd-wlan-ant-share"]["requested_mV"]==[2800,2800]
    assert rails["vdd-wlan-ant-share"]["ppid"]=="0x1c8"
    assert rails["vdd-wlan-rfa2"]["ufs_parent"] and rails["vdd-wlan-rfa2"]["ppid"]=="0x8ad"
    change(power,'\t{ "smpd4", "Peach AON / BT DIG",',
           '\t{ "ldob8", "PKX110 antenna share", 2800, 2800000, 2800000, true },\n'
           '\t{ "smpd4", "Peach AON / BT DIG",')
    change(power,'\t{ "smpi7", "Peach RFA2", 1312, 1312000, 1340000, false },\n','')
    change(power,'\tuint32_t smps_hpm = 0;', '''\tuint32_t smps_hpm = 0;
    for (unsigned j=0; j<sizeof(supplies)/sizeof(supplies[0]); ++j)
        if ((found[j] & ~0xffu)==0x40600u) return false;
    if ((xo & ~0xffu)==0x40600u) return false;''')
    change(power,'\tw = windows;', '''    extern bool pagani_wireless_shared_ready(void);
    if (!pagani_wireless_shared_ready()) return false;
    w = windows;''')
    assert '"smpi7"' not in power.read_text()
    # Use exactly one RPMh owner and the same TCS lock as A830.
    gpu_header = root / "research/remote/dodge-kernel-6d82333/xnu/files/bsd/sys/annibale_rpmh.h"
    assert digest(gpu_header) == digest(dev.parent / "sys/annibale_rpmh.h")
    net = ann / "annibale_net.c"
    data = net.read_text()
    a = data.index("/*\n * Boot-arg net_wireless=1:")
    b = data.index("void\nannibale_net_init(void)", a)
    data = (data[:a] + data[b:]).replace("AnnibaleWLANStart", "HakiosWLANStart")
    net.write_text(data.replace("\tannibale_net_stub_init();\n\tannibale_virtio_net_init();\n", ""))
    # The Ganges parts and IOKit bridge are already in the standalone radio
    # build. Retain its firmware checks and exclusion of the donor MAC.
    qrtr = ann / "annibale_qrtr.c"
    data = qrtr.read_text()
    a = data.index("\t\tif (header->from_node == 0 && control->words[2] == 0 &&")
    b = data.index("\t\tlck_mtx_lock(&qrtr_lock);", a)
    assert data[a:b].count("annibale_mpss_discovery_add") == 1
    qrtr.write_text(data[:a] + data[b:])
    # No board is allowed to enter the donor's power-on path in this build.
    # A volatile check retains all driver references for the link test.
    change(mhi / "mhi_pcie.c", 'if (!platform_is_dodge() || !PE_parse_boot_argn("dodge_radio",',
           'static volatile const bool validated_power = false;\n'
           '\tif (!validated_power || !PE_parse_boot_argn("pagani_radio",')
    # Match an actual HakiOS allocation, never a broad range of addresses.
    trial = report.parent / "dsu-test/20261215-112208"
    log = (trial / "verified.txt").read_text(errors="replace")
    assert "PAGANI-TRIAL bc8ad62b5ef3" in log and "lowdma=0xcce20000 lowdma_mb=128" in log
    assert "Matched trial bc8ad62b5ef3" in (trial / "events.log").read_text()
    fw = mhi / "mhi_pcie_fw.c"
    shutil.copy2(root / "tools/pagani_radio_layout.h", mhi)
    change(fw, '#include "mhi_boot.h"', '#include "pagani_radio_layout.h"')
    change(fw, "disk_size != 6840384", "disk_size != PKX_AMSS")
    change(fw, "if (size != 6840384 || segments != 14) return false;\n"
           "\tentries = mhi_bhie_table(table, 4096 / sizeof(MhiBhieEntry), seg_pa + 1, size - SEGMENT, SEGMENT);",
           '_Static_assert(SEGMENT == PKX_SEGMENT, "Peach segment size");\n'
           '\tentries = pagani_peach_vectors(table, 4096 / sizeof(MhiBhieEntry), seg_pa, segments, size);\n'
           '\tif (entries != PKX_SEGS - 1) return false;')
    change(fw, "which = ((soc_version >> 8) & 0xf) == 2 ? 2 : 1;",
           "which = 2; /* 17cb:110e was verified above. The MHI length is not a chip ID. */")
    assert "6840384" not in fw.read_text()
    change(fw, "if (at + bytes > dma.size) {", "if (at > dma.size || bytes > dma.size - at) {")
    change(fw, "bytes = (bytes + 4095) & ~4095ull;",
           "if (!pa || !bytes || bytes > dma.size || !align || (align & (align-1)) || align > dma.size) return NULL;\n"
           "\tbytes = (bytes + 4095) & ~4095ull;")
    change(fw, "for (align = 4096; align < bytes; align <<= 1) {",
           "if (!bytes || bytes > (128ull << 20)) return NULL;\n"
           "\tfor (align = 4096; align < bytes; align <<= 1) {")
    # Keep an actual Wi-Fi stream collision check in the XNU that owns the
    # camera. This build has no separate donor audio or DPA device.
    change(fw, "\tuint32_t smrs[ANNIBALE_APPS_SMMU_MAX_SMRS];", "")
    change(fw, "\t\tsmrs[i] = smr;", "")
    change(fw, "\tannibale_dpa_record_smrs(smrs, smmu_streams);", "")
    smmu = ann / "annibale_apps_smmu.c"
    body = smmu.read_text()
    smmu.write_text(body[:body.index("static LCK_GRP_DECLARE")] +
                    "extern lck_mtx_t hakios_smmu_lock;\n" +
                    body[body.index("void\nannibale_apps_smmu_lock"):].replace("&apps_smmu_lock", "&hakios_smmu_lock"))
    camera = out / "camera.c"
    camera.write_text((base / "xnu/bsd/dev/board/camera.c").read_text() + """
bool annibale_camera_smmu_bank_retained(uint32_t);
bool annibale_camera_smmu_bank_retained(uint32_t bank)
{
    return (smmu_on || smmu_match_taken) && bank == smmu_context_n;
}
""")
    change(fw, "low < 0xb90c0000ull || low > 0xcc0af000ull", "low != 0xcce20000ull")
    change(mhi / "dodge_radio_dma.inc",
           "dodge_radio_physical < 0xb90c0000ull || dodge_radio_physical > 0xcc0b0000ull ||\n"
           "\t    dodge_radio_physical + dma.size > 0xd40af000ull",
           "dodge_radio_physical != 0xcce20000ull || dma.size != (128ull << 20) ||\n"
           "\t    dodge_radio_physical + dma.size != 0xd4e20000ull")
    # XNU-12377 moved the kmem declarations into its internal header.
    for p in dev.rglob("*.c"):
        text = p.read_text()
        if "#include <vm/vm_kern.h>" in text and "<vm/vm_kern_xnu.h>" not in text:
            change(p, "#include <vm/vm_kern.h>", "#include <vm/vm_kern.h>\n#include <vm/vm_kern_xnu.h>")
    support = out / "pagani_radio_sysctl.c"
    support.write_text('#include <sys/sysctl.h>\n#include <sys/systm.h>\n'
                       'SYSCTL_NODE(_kern, OID_AUTO, annibale, CTLFLAG_RD | CTLFLAG_LOCKED, 0, "HakiOS radio state");\n')
    # Resolve readiness by fresh observer samples. Neither an old survey nor
    # an Android regulator constraint is a live voltage indication.
    shutil.copy2(root/"research/remote/UniXNU-OnePlus13T-8c182958/UniXNU-Pagani-Drivers/drivers/PaganiWifi/WifiPmic.h",out)
    shutil.copy2(root/"tools/pagani_wireless_guard.h",out)
    with support.open("a") as stream:
        stream.write((root/"tools/pagani_wireless_guard.c").read_text())
    gic = out / "gic_v3_irq.c"
    gic.write_text((base / "xnu/osfmk/arm64/gic_v3_irq.c").read_text() + r'''
#include <kern/misc_protos.h>
bool gic_v3_spi_state(uint32_t, unsigned *, unsigned *);
int gic_v3_spi_route_report(uint32_t, const char *, char *, unsigned);
bool gic_v3_spi_state(uint32_t id, unsigned *enabled, unsigned *pending)
{
    if (!gicd_base || !enabled || !pending || id < GIC_INTID_SPI_MIN ||
        id >= GIC_INTID_SPURIOUS_MIN || id > gic_intid_most) return false;
    *enabled = (gic_read32(gicd_base + GICD_ISENABLER(id / 32)) >> (id % 32)) & 1u;
    *pending = (gic_read32(gicd_base + 0x200 + 4 * (id / 32)) >> (id % 32)) & 1u;
    return true;
}
int gic_v3_spi_route_report(uint32_t id, const char *label, char *text, unsigned size)
{
    unsigned enabled, pending;
    if (!label || !text || !size || !gic_v3_spi_state(id, &enabled, &pending)) return -1;
    uint64_t route = *(volatile const uint64_t *)(gicd_base + GICD_IROUTER(id));
    return snprintf(text, size, "%s spi=%u route=%#llx en=%u pending=%u", label, id, route, enabled, pending);
}
''')
    return ([support, gic, camera] + sorted(p for p in ann.glob("*.c") if "annibale_bt_" not in p.name
                                    and p.name != "annibale_rpmh.c")
            + sorted(p for p in mhi.glob("*.c") if p.name != "mhi_boot.c"))


def compile_one(p):
    spec = "osfmk/DEVELOPMENT/gic_v3_irq.o.json" if p.stem == "gic_v3_irq" else "bsd/DEVELOPMENT/adreno.o.json"
    if p.name == "camera.c":
        spec = "bsd/DEVELOPMENT/camera.o.json"
    ent = json.loads((obj / spec).read_text().strip().rstrip(","))
    flags = ent["arguments"]
    flags[flags.index(ent["file"])] = str(p)
    target = out / (p.stem + ".o")
    flags[flags.index("-o") + 1] = str(target)
    for flag in ("-MF", "-MJ", "-MT", "-MQ", "-dependency-file", "-serialize-diagnostics"):
        while flag in flags:
            n = flags.index(flag)
            del flags[n:n+2]
    flags = [v for v in flags if v not in ("-MD", "-MMD", "-MP")]
    if p.name == "camera.c":
        flags += ["-I" + str(base / "xnu/bsd/dev/board")]
    flags += ["-I" + str(dev.parent), "-I" + str(ann), "-I" + str(mhi), "-ferror-limit=8",
              "-Dannibale_image_file=hakios_image_file", "-Dannibale_spmi_lock=hakios_spmi_lock",
              "-Dannibale_spmi_unlock=hakios_spmi_unlock"]
    proc = sp.run(flags, cwd=ent["directory"], stdout=sp.PIPE, stderr=sp.STDOUT, text=True)
    return target, proc.returncode, proc.stdout


def symbols(paths, defined=True):
    cmd = ["llvm-nm", "-gj", "--defined-only" if defined else "--undefined-only", *paths]
    return {s for s in sp.check_output(cmd, text=True).splitlines() if s.startswith("_") and not s.endswith(":")}


def build():
    print(out, flush=True)
    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(compile_one, prepare()))
    text = "".join(f"{p.name} {rc}\n{msg}" for p, rc, msg in results)
    (report / "combo-compile.log").write_text(text)
    if any(rc for _, rc, _ in results):
        print("\n".join(s for s in text.splitlines() if "error:" in s)[:2300])
        sys.exit(1)
    radio = json.loads((report / "radio-objects.json").read_text())
    assert radio["linked"] and not radio["activated"]
    target_name = "xnu-pagani-radio.unstripped"
    radio_path = next(p.parent for p in scratch.glob("radio-build-*/" + target_name) if digest(p) == radio["sha256"])
    old = (radio_path / "radio.filelist").read_text().splitlines()
    replaced = ("gic_v3_irq.o", "camera.o", "pagani_radio_support.o")
    keep = [s for s in old if Path(s).name not in replaced]
    assert len(keep) == len(old) - len(replaced)
    # Replace the old standalone graphics objects with the exact object
    # set for the cable-reporting kernel, including input and telemetry.
    current=json.loads((report/"power/integrated.json").read_text())
    assert current["translation_units"]==30 and not current["gpu_power_up"]
    device_objects=next(p.parent for p in scratch.glob("sm8750-*/xnu-pagani-a830.unstripped")
                        if digest(p)==current["sha256"])
    previous=[p for p in keep if Path(p).parent.name.startswith("sm8750-")]
    assert len(previous)==23
    keep=[p for p in keep if p not in previous]
    added=sorted(device_objects.glob("*.o"))
    assert len(added)==30
    keep.extend(map(str,added))
    assert digest(report / "peach.a") == inventory["archive_sha256"]
    stack = out / "ath12k"
    stack.mkdir()
    sp.run(["llvm-ar", "x", report / "peach.a"], cwd=stack, check=True)
    wifi = [stack / name for name in inventory["objects"]]
    assert len(wifi) == 40
    new = [p for p, _, _ in results] + wifi
    # Keep LinuxKPI's private libc, FreeBSD, station and QMI ABIs isolated
    # from the built-in ath11k stack. Rename both ends of each reference.
    supplied = symbols([radio_path / target_name])
    shared = symbols([p for p in new if p.name not in replaced]) & supplied
    collisions = {s for s in shared if not s.startswith(("_gic_v3_", "_gic_", "_sysctl__kern_annibale", "_mhi_pcie_say"))}
    mapping = out / "symbols.txt"
    mapping.write_text("".join(f"{s} _pagani_peach{s}\n" for s in sorted(collisions)))
    native = out / "native.txt"
    native.write_text("".join(f"{s} _pagani_peach{s}\n" for s in sorted(collisions)
                              if s.startswith(("_lx_", "_qmi_"))))
    for p in new:
        if p.name not in replaced:
            names = mapping if p in wifi else native
            sp.run(["llvm-objcopy", "--redefine-syms=" + str(names), p], check=True)
    assert "_pagani_peach_printf" not in symbols([p for p in new if p not in wifi], False)
    assert {"_mhi_bhie_table", "_annibale_camera_smmu_bank_retained", "_annibale_apps_smmu_lock"}.issubset(
        symbols([out / "mhi_pcie_fw.o"], False)), "MHI transport was optimized out"
    missing = sorted(symbols(new, False) - symbols(new) - supplied)
    print("Driver objects", len(new), "renamed", len(collisions), "unresolved", missing[:30], flush=True)
    listing = out / "combo.filelist"
    listing.write_text("".join(str(p) + "\n" for p in keep + new))
    cmd = shlex.split((obj / ".LDFLAGS").read_text().rstrip("\0\n"))
    assert cmd[0] == "xnu-clang++" and cmd[-1] == "-lcc_kext"
    cmd[0] = str(base / "deps/host/bin/xnu-clang++")
    target = out / "xnu-pagani-combo.unstripped"
    cmd = cmd[:-1] + ["-filelist", str(listing), "lastkerneldataconst.o", "lastkernelconstructor.o",
                      "nonlto.o", "version.o", "-o", str(target), cmd[-1]]
    cmd += shlex.split((obj / "mach.development.bcm2837.link/mach.development.bcm2837.linkarchives").read_text())
    r = sp.run(cmd, cwd=obj, env=dict(os.environ, XNU_CLANG_DIR="/usr/lib/llvm-21/bin"),
               stdout=sp.PIPE, stderr=sp.STDOUT, text=True)
    (report / "combo-link.log").write_text(r.stdout)
    print(r.stdout[:1800])
    r.check_returncode()
    final = symbols([target])
    assert not symbols([target], False)
    for name in ("_pagani_touch_init","_pagani_gauge_init","_pagani_survey_init","_pagani_power_sample",
                 "_pagani_peach_lx_start", "_pagani_peach_lx_os_station", "_pagani_peach_qmi_send_request",
                 "_annibale_sta_attach", "_annibale_bt_start", "_AnnibaleBTStart", "_adreno8_init",
                 "_mhi_pcie_firmware", "_lx_start", "_lx_os_station", "_qmi_send_request"):
        assert name in final, name
    assert "_AnnibaleDiskStart" not in final
    shutil.copy2(target, report / target.name)
    record = dict(sha256=digest(target), archive=inventory["archive_sha256"], objects=len(new),
                  board_objects=len(added),base_kernel=current["kernel_sha256"],shared_ufs_vote=False,
                  isolated_symbols=sorted(collisions), linked=True, activated=False, unresolved=[],
                  note="Host link test only. PCIe and radio power-on disabled. No boot image produced.")
    (report / "combo.json").write_text(json.dumps(record, indent=2) + "\n")


if __name__ == "__main__":
    build()
