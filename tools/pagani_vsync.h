/* AA594: predict the next observed counter wrap, without changing the
 * display timings. Time arguments are all in Mach absolute ticks. */
#pragma once
#include "pagani_gap.h"
#include <stdint.h>

static inline uint64_t pkx_next_refresh(uint64_t before,uint64_t after,
                                       uint64_t previous,unsigned line,uint64_t period)
{
    /* Samples bracket a single line-counter read. A pause during that
     * read, a counter outside the learned domain, or a stale clock must
     * not move the callback deadline. Zero selects the original timer. */
    if (period<PKX_CYCLE || period>1000000000 || !before || after<before ||
        after-before>period/100 || after>UINT64_MAX-3*period ||
        line<PKX_FIRST || line>=PKX_FIRST+PKX_CYCLE || previous>after+period/2)
        return 0;
    uint64_t sample=before+(after-before)/2;
    uint64_t remaining=PKX_FIRST+PKX_CYCLE-line;
    uint64_t when=sample+(period*remaining+PKX_CYCLE/2)/PKX_CYCLE;
    /* Reserve half a millisecond to arm the timer. Do not report one
     * wrap twice, even on re-registration or an early callback. */
    if (when<after+period/16 || (previous && when<previous+period/2))
        when+=period;
    if (when<=after || when>after+2*period ||
        (previous && when<previous+period/2)) return 0;
    return when;
}
