/* Pure timing rules for the AA594 command panel. No MMIO on the host. */
#pragma once
#include <stdint.h>
struct pkx_scan {
    uint64_t us;
    uint32_t ticks, transfers, te;
};

static inline pkx_scan pkx_elapsed(pkx_scan a, pkx_scan b)
{
    pkx_scan d = {b.us > a.us ? b.us-a.us : 0, b.ticks-a.ticks,
                  b.transfers-a.transfers, (b.te-a.te)&65535u};
    return d;
}

static inline bool pkx_120_rate(uint64_t us, uint32_t n)
{
    return us >= 300000 && us <= 400000000 &&
           115*us <= (uint64_t)n*1000000 && (uint64_t)n*1000000 <= 125*us;
}

static inline bool pkx_120_probe(pkx_scan d, uint32_t samples, uint32_t busy,
                                 uint32_t rising, bool external, bool continuous)
{
    /* INTF cadence alone is insufficient. Require external TE and MDP
     * progress, and observe both idle and active DSI0 intervals. */
    return continuous && external && d.us <= 750000 && samples >= 100 &&
        busy && busy < samples && rising >= 8 && rising <= d.ticks+1 &&
        pkx_120_rate(d.us,d.ticks) && pkx_120_rate(d.us,d.transfers) &&
        pkx_120_rate(d.us,d.te);
}

/* Some SM8750 command-mode handoffs count lines without counting TE frames
 * in the high half. A new cycle has to drop by many scanlines. Do not
 * promote a stalled / noisy line counter based on INTF_FRAME_COUNT. */
static inline bool pkx_line_wrap(uint32_t previous,uint32_t now) {
    /* The stock PKX110 handoff has a line origin at vactive. The first
     * two dense samples covered 2640..5387 on this 1216x2640 panel. */
    return previous>=2640 && previous<=5400 && now>=2640 && now<=5400 &&
           previous>now+1024;
}
static inline bool pkx_120_command(pkx_scan d, uint32_t samples, uint32_t busy,
                                   uint32_t rising, unsigned wraps, bool ext, bool active) {
    if (d.te && !pkx_120_rate(d.us,d.te)) return false;
    if (wraps>d.ticks+1 || wraps+2<d.ticks || rising+4<d.transfers) return false;
    d.te=wraps;
    return pkx_120_probe(d,samples,busy,rising,ext,active);
}

/* Require two independent accepted windows AND a complete cross-window
 * measurement. One window can straddle a scanline reset at both endpoints.
 * Never let a retry conceal a switch of mode, halted MDP or missing TE. */
static inline bool pkx_120_confirmed(pkx_scan d, unsigned good, unsigned n, unsigned busy,
                                    unsigned rising, unsigned wraps, bool ext, bool stable) {
    if (good!=2 || d.us<800000 || d.us>1500000 || !stable || !ext || n<200 ||
        busy==0 || busy>=n || !pkx_120_rate(d.us,d.ticks) || !pkx_120_rate(d.us,d.transfers))
        return false;
    if (d.te && !pkx_120_rate(d.us,d.te)) return false;
    return pkx_120_rate(d.us,wraps) && pkx_120_rate(d.us,rising) &&
           d.ticks<=d.transfers+2 && d.transfers<=d.ticks+2 &&
           wraps+3>=d.ticks && wraps<=d.ticks+3;
}
