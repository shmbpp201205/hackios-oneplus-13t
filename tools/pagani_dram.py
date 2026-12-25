"""Pair a wider contiguous EFI RAM grant with the actual 4K bootstrap mapper."""
import hashlib
import shutil


def l2_pages(start,length):
    """One level-2 table per 1 GiB touched, including either partial end."""
    if length<=0 or start<0 or start+length>1<<64:
        raise ValueError("Invalid physical or virtual interval")
    return ((start+length-1)>>30)+1-(start>>30)


def validate(base,grant,virtual=0xfffffff004000000,tables=40):
    if base<0 or (base|grant)&((32<<20)-1) or grant>13<<30 or base+grant>1<<36:
        raise ValueError("Unsupported page alignment, capacity or SMMU address")
    if grant<1<<30:
        raise ValueError("Not a phone-sized allocation")
    # Round up. start.s removes the unused head and truncates the end.
    actual=2+l2_pages(base,grant)+l2_pages(virtual,grant)
    worst=2+2*l2_pages((1<<30)-1,grant)
    if max(actual,worst)>tables:
        raise ValueError("Insufficient bootstrap table arena")
    return actual,worst


def configure(base,tree,edit):
    xnu=base/"xnu"
    original=xnu/"osfmk/arm64/arm_vm_init.c"
    header=xnu/"osfmk/arm/pmap/pmap.h"
    for path,digest in ((original,"9e17da181e72144d27df4ce256988226bfef0e41c0744fc9ef6466f0844c2a32"),
                        (header,"ea589cc0957547b1dc7aed470afb8b3a6d313d7fc803ec84ddad136cb707ea19")):
        if hashlib.sha256(path.read_bytes()).hexdigest()!=digest:
            raise ValueError("Review kernel virtual-memory sources before enabling large RAM")
    if validate(0x8c0000000,0x33e000000)!=(29,30):
        raise ValueError("Unexpected 13T early mapping")
    dst=tree/"arm_vm_init.c"
    shutil.copyfile(original,dst)
    a="SECURITY_READ_ONLY_LATE(uint8_t) bootstrap_pagetables[BOOTSTRAP_TABLE_SIZE]"
    edit(dst,a,'''/* The older port uses 20 hardware pages. arm_vm_init.c owns
 * the only arena on this non-monitor target. Do not change any other
 * product or the user-visible 16 KiB VM page size. */
#if XNU_MONITOR || defined(ARM_LARGE_MEMORY) || !defined(ARM64_BOARD_CONFIG_BCM2837)
#error Unreviewed PKX110 bootstrap configuration
#endif
_Static_assert(ARM_PGSHIFT==12 && ARM_TT_L1_SHIFT==30 && ARM_TT_L2_SHIFT==21 &&
               BOOTSTRAP_TABLE_SIZE==20*4096, "Unexpected bootstrap table geometry");
#undef BOOTSTRAP_TABLE_SIZE
#define BOOTSTRAP_TABLE_SIZE (40 * ARM_PGBYTES)
'''+a)
    # Upstream compares a count of pages to a byte length. Retain its
    # development check and normalize the units for the enlarged arena.
    edit(dst,"if (pages_used > BOOTSTRAP_TABLE_SIZE) {",
             "if (pages_used > BOOTSTRAP_TABLE_SIZE / ARM_PGBYTES) {")

    # At 13 GiB the aperture and the compressor each need about 5.25 GiB
    # more VA than at 7.75 GiB. The unmodified 24 GiB reservation does
    # not fit in the 48 GiB above the image. Keep the physical zone
    # ceiling, allocator guards, compressor size and dynamics intact.
    zalloc=xnu/"osfmk/kern/zalloc.c"
    if hashlib.sha256(zalloc.read_bytes()).hexdigest()!="044573c5d1df1eb5bfa9083e76e78391728537f3611cea391c5bd059e20ea692":
        raise ValueError("Unknown zone allocation layout")
    zone=tree/"zalloc.c"
    shutil.copyfile(zalloc,zone)
    edit(zone,"#define ZONE_MAP_VA_SIZE        (24ULL << 30)",
         """#define ZONE_MAP_VA_SIZE        (12ULL << 30)
_Static_assert(ZONE_MAP_VA_SIZE > ZONE_MAP_MAX, "Zone VA cannot cover physical limit");""")
