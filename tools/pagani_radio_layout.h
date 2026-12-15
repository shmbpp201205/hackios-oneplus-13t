/* PKX110 ColorOS 15.0.2.101. Only use on blobs verified against the local
 * firmware inventory. These routines neither activate the radios nor write
 * NVM. The first 512 KiB of Peach is sent separately from its BHIe table. */
#ifndef PAGANI_RADIO_LAYOUT_H
#define PAGANI_RADIO_LAYOUT_H
#include <stdint.h>
#include "mhi_boot.h"

enum { PKX_AMSS = 6824000, PKX_SEGMENT = 524288, PKX_SEGS = 14 };

static inline unsigned
pagani_peach_vectors(MhiBhieEntry *table, unsigned cap, const uint64_t *pages,
                     unsigned page_count, unsigned total)
{
    if (!table || !pages || total != PKX_AMSS || page_count != PKX_SEGS ||
        cap < PKX_SEGS-1) return 0;
    for (unsigned i = 0; i < page_count; ++i) {
        if (!pages[i] || (pages[i] & 4095) || pages[i] > UINT64_MAX-PKX_SEGMENT) return 0;
        for (unsigned j = 0; j < i; ++j)
            if (pages[j] < pages[i]+PKX_SEGMENT && pages[i] < pages[j]+PKX_SEGMENT) return 0;
    }
    return mhi_bhie_table(table, cap, pages+1, total-PKX_SEGMENT, PKX_SEGMENT);
}

static inline unsigned
pagani_ganges_nvm(const uint8_t *data, uint32_t size)
{
    if (!data || size < 4 || size > 65536 || data[0] != 2 ||
        ((uint32_t)data[1] | (uint32_t)data[2]<<8 | (uint32_t)data[3]<<16) != size-4)
        return 0;
    unsigned hci=0, sleep=0, tags=0;
    for (uint32_t at=4; at<size;) {
        if (size-at < 12) return 0;
        uint32_t id=data[at] | (uint32_t)data[at+1]<<8;
        uint32_t bytes=data[at+2] | (uint32_t)data[at+3]<<8;
        at+=12;
        if (bytes > size-at) return 0;
        if (id==17 && (bytes<2 || ++hci!=1)) return 0;
        if (id==27 && (bytes<2 || ++sleep!=1)) return 0;
        ++tags;
        at+=bytes;
    }
    return hci && sleep ? tags : 0;
}
#endif
