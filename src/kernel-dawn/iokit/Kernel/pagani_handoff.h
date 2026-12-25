/* For the two observed empty swaps, only a known boot image in ordinary
 * backbuffer RAM may remain visible. Never retain a user surface. */
#pragma once
#ifdef PKX_RELAY
/* The four-core run showed five consecutive native swaps before removal.
 * Still require an uninterrupted prefix of native swaps and the exact logo. */
#define PKX_LOGO_DIRECT_LIMIT 8u
#else
#define PKX_LOGO_DIRECT_LIMIT 4u
#endif
static inline int pkx_boot_window(unsigned swaps,unsigned direct,unsigned held,
    uint64_t now_us,uint64_t press_us,int previous_direct)
{
    return !press_us && now_us>0 && now_us<35000000 && held<2 &&
        direct>0 && direct<=PKX_LOGO_DIRECT_LIMIT && swaps==direct+held &&
        (held==0 ? previous_direct : !previous_direct);
}
static inline int pkx_boot_match(unsigned lit,uint64_t hash)
{
    return lit==362 && hash==0xd0609a1d57919c28ULL;
}
static inline int pkx_boot_pixels(const uint8_t *p,unsigned width,unsigned height,unsigned pitch)
{
    if (!p || width!=1216 || height!=2640 || pitch!=4864) return 0;
    uint64_t hash=0xcbf29ce484222325ULL;
    unsigned lit=0;
    /* Same RGB sample grid as pagani_observe() in the supervised EFI. */
    for (unsigned y=4;y<2640;y+=9) for (unsigned x=4;x<1216;x+=9) {
        const uint8_t *q=p+y*4864+x*4;
        uint32_t rgb=q[0]|((uint32_t)q[1]<<8)|((uint32_t)q[2]<<16);
        if (rgb && ++lit>362) return 0;
        hash=(hash^rgb)*0x100000001b3ULL;
    }
    return pkx_boot_match(lit,hash);
}
