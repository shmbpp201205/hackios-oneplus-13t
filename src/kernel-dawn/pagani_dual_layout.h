#pragma once
#define PKX_SYS_LBA 90631936ULL
#define PKX_SYS_BLOCKS 6291456ULL
#define PKX_DATA_LBA 96923392ULL
#define PKX_DATA_BLOCKS 27254784ULL
static inline int pkx_layout(const volatile struct loader_block *page)
{
    if (page->parts != 2 || page->write_first ||
        (page->write_part_plus_one && page->write_part_plus_one != 2)) return 0;
    for (unsigned i=0; i<2; ++i) {
        const char *name=i ? "darwin_var" : "darwin";
        for (unsigned j=0; ; ++j) {
            if (page->part[i].name[j] != name[j]) return 0;
            if (!name[j]) break;
        }
        if (page->part[i].flags || page->part[i].unit || page->part[i].lun ||
            page->part[i].block_size != 4096 ||
            page->part[i].start_lba != (i ? PKX_DATA_LBA : PKX_SYS_LBA) ||
            page->part[i].blocks != (i ? PKX_DATA_BLOCKS : PKX_SYS_BLOCKS)) return 0;
    }
    return 1;
}
static inline int pkx_data_write(const volatile struct loader_block *page, unsigned part,
                                 uint64_t offset, uint64_t len)
{
    const uint64_t end=PKX_DATA_BLOCKS*4096;
    return part==1 && len && !((offset|len)&4095) && offset<end && len<=end-offset &&
           page->write_part_plus_one==2 && pkx_layout(page);
}
