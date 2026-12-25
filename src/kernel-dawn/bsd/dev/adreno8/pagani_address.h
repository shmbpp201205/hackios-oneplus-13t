/* The A830 uses 4 KiB translation granules inside a 39-bit virtual space.
 * Keep the end exclusive, including a last mapping ending at VA_LIMIT.
 * Adapted from EriDeLee/hackios-oneplus-13 patch_dodge_kernel.py. */
#pragma once
static inline bool
pkx_gpu_page_range(uint64_t address, uint64_t bytes, uint64_t *first, uint64_t *limit)
{
    if (!bytes || address>=SMMU_VA_LIMIT || bytes>SMMU_VA_LIMIT-address)
        return false;
    const uint64_t mask=(uint64_t)SMMU_GRANULE_MASK;
    *first=address & ~mask;
    *limit=(address+bytes+mask) & ~mask;
    return true;
}
