/* Shared pure predicates, used by the pulse host tests and display driver. */
#pragma once
#include <stdint.h>

static inline bool pkx_pulse_active(uint64_t now, uint64_t press,
                                     uint64_t motion, uint64_t release)
{
    return (press && now>=press && now-press<180000) ||
           (motion && now>=motion && now-motion<130000) ||
           (release && now>=release && now-release<240000);
}

static inline bool pkx_pulse_limit(unsigned group, unsigned depth, int slot,
                                   uint32_t previous, uint32_t last_icon, bool active)
{
    /* Only serialize two consecutive icon submissions on the shared timeline.
     * Other clients retain their normal depth, even while input is active. */
    return active && group==12 && depth==2 && (slot==0 || slot==-1) &&
           previous && previous==last_icon;
}

static inline bool pkx_pulse_newer(uint32_t current, uint32_t old_fence,
                                    uint32_t shown, uint32_t last_fence,
                                    uint32_t next, uint32_t next_old, uint32_t next_fence)
{
    return current && shown && next && next!=current && next!=shown &&
           old_fence && old_fence<=last_fence && next_old && next_old<=last_fence &&
           next_fence>last_fence && next_fence-last_fence<256;
}
