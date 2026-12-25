"""PKX110 runtime corrections for the K90 kernel used by the OnePlus port."""
import shutil


def configure(root,tree,edit):
    dev=tree/"bsd/dev/adreno8"
    src=dev/"adreno8_smmu.c"
    shutil.copyfile(root/"tools/pagani_address.h",dev/"pagani_address.h")
    a="bool\nadreno8_smmu_tlb_invalidate_range(struct adreno8_gpu_space *space, uint64_t va, uint64_t size)"
    edit(src,a,'''_Static_assert(SMMU_GRANULE == 4096u && SMMU_VA_LIMIT == (1ULL<<39), "review GPU range");
#include "pagani_address.h"
'''+a)
    edit(src,'\tuint64_t start = va & ~SMMU_GRANULE_MASK;\n'
             '\tuint64_t end = (va + size + SMMU_GRANULE - 1) & ~SMMU_GRANULE_MASK;',
             '\tuint64_t start, end;\n\tif (!pkx_gpu_page_range(va,size,&start,&end)) return false;')
    # As in Dodge, keep the readiness poll (which may consume an HFI message)
    # under the driver's existing lock. No retries or changes to permissions.
    edit(tree/'iokit/Kernel/AnnibaleGPU.cpp','''\tbool stopped = !annibale_gpu_ready();

\tif (gGPULock != NULL) {
\t\tIOLockLock(gGPULock);
\t\tstopped = stopped || gGPUReported;
\t\tIOLockUnlock(gGPULock);
\t}
\treturn stopped;''','''\tif (gGPULock == NULL) return true;
\tIOLockLock(gGPULock);
\tbool stopped = gGPUReported || !annibale_gpu_ready();
\tIOLockUnlock(gGPULock);
\treturn stopped;''')
    # Preserve exactly the short-circuit order of the original checks.
    # Record only the first failure and its class, never an address.
    edit(dev/'adreno8_gpu.c','''\tif (gpu_state == GPU_FAILED || !oob_acked || !oob_held ||
\t    !(adreno8_direct_ring ? adreno8_ordinary_ready() : adreno8_hwsched_ready()) ||
\t    !adreno8_gpu_memory_ready() || adreno8_gpu_faulted())
\t\treturn false;
\treturn GMU_PWR_GX_UP(gpu_gmu_read(GMU_PWR_CLK_STATUS));''',r'''    const char *reason=NULL;
    if (gpu_state==GPU_FAILED) return false;
    if (!oob_acked || !oob_held) reason="OOB";
    else if (!(adreno8_direct_ring ? adreno8_ordinary_ready() : adreno8_hwsched_ready())) reason="scheduler";
    else if (!adreno8_gpu_memory_ready()) reason="storage";
    else if (adreno8_gpu_faulted()) reason="translation";
    else if (!GMU_PWR_GX_UP(gpu_gmu_read(GMU_PWR_CLK_STATUS))) reason="GX clock";
    if (!reason) return true;
    printf("pagani: A830 gate failed at %s\n",reason);
    return false;''')
    a='printf("adreno8: %u: %s SMMU fault'
    edit(src,a,r'''printf("pagani: A830 translation faulted cb=%u fsr=%#x\n",space->context,fsr);
    '''+a)
