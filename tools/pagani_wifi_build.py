"""Build Peach Wi-Fi objects in a disposable WSL tree. No phone or PCIe access."""
from pathlib import Path
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
report = root / "private/ios27-24B119/build/driver-check"
cache = Path("/tmp/ios27-24B119/radio/deps")
src = root / "research/remote/pagani-radio-src-6d82333"
reference = root / "upstream/hackios-oneplus-13"
sys.path.insert(0, str(reference / "tools"))
from patch_dodge_radio import patch_wifi, patch_dwell, patch_qmi, patch_station, change


def check_inputs():
    dt = (root / "private/pkx110.dts").read_text()
    rc = dt.split("\n\t\tpcie@1c00000 {", 1)[1].split("\n\t\t};", 1)[0]
    group = dt.split("\n\t\tcnss_audio_iommu_group0 {", 1)[1].split("\n\t\t};", 1)[0]
    part = dt.split("\n\t\tqcom,cnss-peach@b0000000 {", 1)[1].split("\n\t\t};", 1)[0]
    for section, token in (
        (rc, "linux,pci-domain = <0x00>"),
        (rc, "0x2000000 0x00 0x40300000 0x40300000 0x00 0x3d00000>"),
        (rc, "iommu-map = <0x00 0x7e 0x1400 0x01 0x100 0x7e 0x1401 0x01>"),
        (rc, "qcom,iommu-group = <0x47d>"),
        (group, "phandle = <0x47d>"),
        (group, "qcom,iommu-geometry = <0x18000000 0x98010000>"),
        (part, "supported-ids = <0x110e>"),
        (part, "qcom,wlan-rc-num = <0x00>"),
    ):
        if token not in section:
            raise ValueError("PKX110 board mismatch: " + token)
    inventory = json.loads((report / "firmware.json").read_text())
    blob = (report / "firmware/amss20.bin").read_bytes()
    if (inventory["wlan"] != "17cb:110e" or len(blob) != 6824000 or
            hashlib.sha256(blob).hexdigest() != "0e303f1fa7c7bc5941bb54cb49acab4111dd0e67236d83e6bfeaf47260435f92"):
        raise ValueError("unexpected Peach v2 firmware")


def build():
    check_inputs()
    out = Path(tempfile.mkdtemp(prefix="peach-", dir=cache.parent))
    print(out, flush=True)
    kernel = out / "k"
    shutil.copytree(src, kernel)
    script = kernel / "tools/mk-ath12k.sh"
    work = kernel / "xnu-deps/build/ath12k"
    work.mkdir(parents=True)
    for archive in ("linux-7.0.14.tar.xz", "freebsd-15.1-src.txz"):
        (work / archive).symlink_to((cache / archive).resolve(strict=True))
    # The upstream script verifies both releases. LLVM ld64.lld cannot
    # combine Mach-O with -r. Keep individual objects for a kernel link.
    code, tail = script.read_text().split("# --- one object\n")
    if not tail.startswith("KERNEL=") or code.count("rm -rf src unpacked") != 1:
        raise ValueError("unexpected build script")
    code = code.replace("# --- compile\n", '[ "$1" != headers ] || exit 0\n# --- compile\n')
    script.write_text(code + 'printf "%s\\n" $OBJECTS > out/objects.list\n')
    with (report / "wifi-compile.log").open("w") as log:
        def run(stage):
            subprocess.run(["bash", str(script), stage], cwd=kernel, check=True,
                           stdout=log, stderr=subprocess.STDOUT, env=dict(os.environ, MAX_JOBS="5"))
        run("headers")
        # The native Linux bus registration has no PCI subsystem in XNU.
        # lx_pci.c binds the Peach endpoint itself in lx_start(). Leave the
        # architecture allocators in core.c, omit module_init and module_exit.
        core = work / "src/ath12k/wifi7/core.c"
        text = core.read_text()
        a = text.index("static int ath12k_wifi7_init(void)")
        b = text.index("MODULE_DESCRIPTION", a)
        assert "module_init(ath12k_wifi7_init);" in text[a:b]
        assert "ath12k_wifi7_arch_deinit" in text[:a]
        core.write_text(text[:a] + text[b:])
        # __GLOBL emits raw ELF spellings on Mach-O. lx_base.c already
        # defines the C variables with the platform's leading underscore.
        for sym in ("__start_set_pcpu", "__stop_set_pcpu"):
            change(work / "freebsd/sys/sys/pcpu.h", "__GLOBL(" + sym + ");",
                   "/* Mach-O symbol supplied by lx_base.c */")
        patch_station(kernel, reference, change)
        patch_wifi(kernel)
        patch_dwell(kernel, change)
        patch_qmi(kernel)
        change(kernel / "wifi/lx/ath12k/lx_pci.c", '"OnePlus 13 Peach v2"', '"OnePlus 13T Peach v2"')
        run("build")
    objects = [work / f for f in (work / "out/objects.list").read_text().splitlines()]
    if len(objects) < 34 or len(set(objects)) != len(objects) or any(
            p.read_bytes()[:8] != bytes.fromhex("cffaedfe0c000001") for p in objects):
        raise RuntimeError("incomplete ARM64 object set")
    defined, used = set(), set()
    for line in subprocess.check_output(["llvm-nm", "-g", *objects], text=True).splitlines():
        words = line.split()
        if len(words) > 1:
            (used if words[-2] == "U" else defined).add(words[-1])
    requires = sorted(used - defined)
    assert not {"__start_set_pcpu", "__stop_set_pcpu", "_ath12k_wifi7_pci_init"}.intersection(requires)
    for symbol in ("_lx_prepare", "_lx_start", "_lx_ring_report", "_lx_stop", "_lx_transmit"):
        if symbol not in defined:
            raise RuntimeError("missing " + symbol)
    subprocess.run(["llvm-ar", "rcs", str(out / "peach.a"), *objects], check=True)
    shutil.copy2(out / "peach.a", report / "peach.a")
    record = dict(archive_sha256=hashlib.sha256((out / "peach.a").read_bytes()).hexdigest(),
                  tree=str(kernel), objects=[p.name for p in objects], imports=requires,
                  board="PKX110", pci_id="17cb:110e", linked=False, activated=False,
                  note="Cross-compiled only. PCIe BAR, DMA ownership, shared power and firmware loading not verified on the device.")
    (report / "wifi-objects.json").write_text(json.dumps(record, indent=2) + "\n")
    print(len(objects), "ARM64 Mach-O objects,", len(requires), "external references")


if __name__ == "__main__":
    build()
