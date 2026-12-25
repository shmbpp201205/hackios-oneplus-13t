#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdbool.h>
#define SMMU_GRANULE 4096u
#define SMMU_GRANULE_MASK (SMMU_GRANULE-1)
#define SMMU_VA_LIMIT (1ULL<<39)
#include "pagani_address.h"

int main(void)
{
    uint64_t first=1,end=2;
    assert(!pkx_gpu_page_range(1,0,&first,&end));
    assert(!pkx_gpu_page_range(SMMU_VA_LIMIT,1,&first,&end));
    assert(!pkx_gpu_page_range(1,UINT64_MAX,&first,&end));
    assert(!pkx_gpu_page_range(SMMU_VA_LIMIT-1,2,&first,&end));
    assert(first==1 && end==2);
    for (unsigned high=0; high<128; ++high) {
        const uint64_t origin=(uint64_t)high<<32;
        for (unsigned pages=1; pages<=65; ++pages) {
            const uint64_t span=pages*4096;
            assert(pkx_gpu_page_range(origin+13,span-17,&first,&end));
            assert(first==origin && end==origin+span);
            assert(pkx_gpu_page_range(origin+((1ULL<<32)-span),span,&first,&end));
            assert(first==origin+((1ULL<<32)-span) && end==origin+(1ULL<<32));
        }
    }
    assert(pkx_gpu_page_range(0xffffffffULL,2,&first,&end));
    assert(first==0xfffff000ULL && end==0x100001000ULL);
    puts("PASS high GPU page numbers, partial pages, 64-page threshold, crossing 4 GiB and invalid ranges");
}
