/* Decompose the slowest eligible interval. The queue age can overlap a
 * previous frame. Do not add it a second time to the serial phases. */
#pragma once
#include "pagani_frame_timing.h"
struct pkx_peak {
    unsigned elapsed,queue,setup,gpu,window,copy;
};
static inline void pkx_sample_peak(pkx_peak *p,pkx_pacing *pace,uint64_t window,
    uint64_t stamp,uint64_t down,uint64_t move,uint64_t up,
    uint64_t setup,uint64_t gpu,uint64_t copy,uint64_t queue)
{
    unsigned before=pace->drag.count;
    pkx_present_sample(pace,stamp,down,move,up,setup,gpu,copy,queue);
    if (pace->drag.count>before && p->elapsed<pace->drag.worst) {
        *p={pace->drag.worst,(unsigned)queue,(unsigned)setup,(unsigned)gpu,
            (unsigned)window,(unsigned)copy};
    }
}
