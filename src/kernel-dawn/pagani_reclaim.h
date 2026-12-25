/* Start ordinary XNU pageout ahead of a graphics allocation burst. No
 * reserve, allocation throttle, compressor or jetsam policy changes. */
#pragma once
struct pkx_watermarks {
    unsigned low,goal;
};
static inline struct pkx_watermarks
pkx_reclaim_targets(unsigned unit,unsigned initial,unsigned low,unsigned goal)
{
    struct pkx_watermarks keep={low,goal};
    if (unit!=16384 || low>=goal || !low || initial<32u*5120u) return keep;
    const unsigned start=64u*1024u*1024u/unit;
    const unsigned target=80u*1024u*1024u/unit;
    if (start<=low || target<=goal) return keep;
    return (struct pkx_watermarks){start,target};
}
