"""Build only HakiOS OpenDuet's PKX110 RAM return test. No phone access."""
from pathlib import Path
import hashlib
import json
import plistlib
import shutil
import struct
import subprocess
import tempfile
import zlib

from pagani_pack import work, project, duet, image, boot


def tree_check(dtb, payload_limit=64 << 20):
    if payload_limit not in (64 << 20, 80 << 20):
        raise ValueError("Unsupported PKX110 RAM window")
    # Compile the exact DT walker on the host and check the live Android DTB.
    src = (duet.SOURCE / "OpenDuet.c").read_text()
    def section(start, stop):
        i = src.index(start)
        return src[i:src.index(stop, i)]
    code = r"""
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#define HAKIOS_PAGANI_ONLY
#define PAGANI_ZONE 0x40000ULL
#define PAGE 4096ULL
struct { uint64_t uart_base; } duet_config;
static void fail(const char *why, uint64_t v) { fprintf(stderr,"%s %llx\n",why,(unsigned long long)v); exit(2); }
""" + section("static int bytes_same(", "/* --- the UART") + section(
        "#define FDT_BEGIN_NODE", "static int pagani_wdt_on(") + "\n#endif\n" + section(
        "static int hyp_watchdog;", "static int touches_ram(") + r"""
int main(int argc, char **argv) {
    FILE *f = fopen(argv[1], "rb");
    static uint8_t data[4*1024*1024];
    if (!f || fread(data,1,sizeof(data),f) != be32(data+4)) return 2;
    read_tree(data);
    printf("model=%d psci-smc=%d wdt=%d ufs=%llx rr=%d console=%d ram=%u reserved=%u\n",
      pagani_model, pagani_smc,hyp_watchdog,(unsigned long long)ufs_hc,pagani_rr_size,pagani_rr_console,ram_count,reserved_count);
    if (!pagani_model || !pagani_smc || psci_hvc || !hyp_watchdog || ufs_hc!=0x1d84000 ||
        !pagani_rr_size || !pagani_rr_console || !pagani_rr_pmsg || !pagani_splash_ok ||
        !ram_count || !reserved_count || duet_config.uart_base) return 3;
    for (unsigned i=0; i<ram_count; i++) usable[usable_count++] = ram[i];
    for (unsigned i=0; i<reserved_count; i++) subtract(reserved[i].base,reserved[i].end);
    for (unsigned i=0; i<usable_count; i++)
        if (usable[i].base <= 0xe8000000ULL && usable[i].end > 0xe8000000ULL)
            printf("DT payload RAM range [%#llx, %#llx)\n", (unsigned long long)usable[i].base,
                (unsigned long long)usable[i].end);
    if (is_usable(0x9b09a000ULL,0x9b09c000ULL)) return 5;
    if (!is_usable(0x880000000ULL,0x880240000ULL) ||
        !is_usable(0xe8000000ULL,0xe8000000ULL+PKX_PAYLOAD_SIZE)) return 4;
    return 0;
}
"""
    with tempfile.TemporaryDirectory() as d:
        exe = Path(d)/"dt"
        subprocess.run(["cc", "-std=c11", "-O1", "-fsanitize=undefined,address",
                        f"-DPKX_PAYLOAD_SIZE={payload_limit}ULL", "-x", "c", "-", "-o", exe],
                       input=code, text=True, check=True)
        subprocess.run([exe, dtb], check=True)


def main():
    dest = project / "private/ios27-24B119/build/return-test"
    dest.mkdir(exist_ok=True)
    tree_check(dest/"live.dtb")
    tree_check(project/"private/pkx110.dtb")
    efi = work/"probe/EFI"
    path = "OC/UEFI/OpenDuet-pagani-return.bin"
    template = work/"test/EFI/OC"
    config = plistlib.loads((template/"config.plist").read_bytes())
    config["UEFI"]["Driver"] = path
    (efi/"OC/UEFI").mkdir(exist_ok=True, parents=True)
    (efi/"OC/config.plist").write_bytes(plistlib.dumps(config))
    tree = template/"UEFI/device-tree.dtb"
    shutil.copy2(tree, efi/"OC/UEFI/device-tree.dtb")
    duet.FLAGS.extend(("-DHAKIOS_PAGANI_ONLY","-DHAKIOS_PAGANI_RETURN_TEST"))
    duet.build(efi/path)
    binary = (efi/path).read_bytes()
    if b"HAKIOS-PAGANI RETURN-TEST WDT-ON PSCI-SMC" not in binary or any(
            s in binary for s in (b"UFS controller", b"USB controller", b"loader.efi at", b"MMU on, page tables")):
        raise ValueError("Unexpected return test code")
    out = boot.image_of(efi, b"", dest/"pagani-return-only.img")
    raw = out.read_bytes()
    if image.header_version(raw) != 1 or len(raw) != 96*1024**2 or raw[-64:-60] != b"AVBf":
        raise ValueError("Unexpected image format")
    n = struct.unpack_from("<I",raw,8)[0]
    decomp = zlib.decompressobj(31)
    kernel = decomp.decompress(raw[2048:2048+n])
    if not decomp.eof or decomp.unused_data != tree.read_bytes() or len(kernel) != len(binary):
        raise ValueError("Unexpected image contents")
    fields = duet.CONFIG.unpack_from(kernel,duet.CONFIG_AT)
    expected = (b"ODCF",1,0,0xe8000000,0x4000000,0xfc800000,1216,2640,1216,32,0,0)
    if fields[:-1] != expected or kernel != duet.configure(binary,(0xfc800000,1216,2640,1216),0,epoch=fields[-1]):
        raise ValueError("OpenDuet config mismatch")
    record = dict(file=out.name,sha256=hashlib.sha256(raw).hexdigest(),bytes=len(raw),
                  kernel_bytes=len(kernel),payload_bytes=0,display=False,ufs=False,usb=False)
    print(record)
    (dest/"manifest.json").write_text(json.dumps(record,indent=2)+"\n")


if __name__ == "__main__":
    main()
