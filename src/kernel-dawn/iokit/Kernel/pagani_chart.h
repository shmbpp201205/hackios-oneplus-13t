/* PKX110 native BGRA only. The eight coloured fiducials are at fixed
 * coordinates in the disposable UIKit test card. No screen image is kept. */
#ifndef PAGANI_CHART_H
#define PAGANI_CHART_H
struct pkx_band {
    unsigned stripe, low, high, width, center, reversals;
};
struct pkx_card {
    uint64_t first,last,prev_hash;
    unsigned id,fixtures,changes,fence,seen;
    pkx_times animation;
    pkx_band rows[4];
};
static inline unsigned pkx_y8(const uint8_t *px) {
    return (19*px[0]+183*px[1]+54*px[2]+128)>>8;
}
static inline unsigned pkx_marker(const uint8_t *px) {
    unsigned bits=0;
    for (unsigned k=0;k<3;k++) {
        if (px[k]>195) bits|=1<<k;
        else if (px[k]>65) return 0;
    }
    return bits;
}
static inline bool pkx_marked(const uint8_t *p) {
    const unsigned tags[4]={2,5,3,6};
    for (unsigned i=0;i<4;i++) {
        unsigned x=266+228*i;
        if (pkx_marker(p+4864*845+x*4)!=tags[i] ||
            pkx_marker(p+4864*1795+x*4)!=tags[3-i]) return false;
    }
    return true;
}
static inline pkx_band pkx_band_sample(const uint8_t *row) {
    pkx_band b={};
    unsigned mn=255,mx=0;
    for (unsigned x=213;x<546;x+=3) {
        unsigned v=pkx_y8(row+x*4);
        if (v<mn) mn=v;
        if (v>mx) mx=v;
    }
    b.stripe=mx-mn;
    for (unsigned i=0;i<16;i++) {
        b.low+=pkx_y8(row+(665+i)*4);
        b.high+=pkx_y8(row+(992+i)*4);
    }
    b.low=(b.low+8)/16;
    b.high=(b.high+8)/16;
    b.center=pkx_y8(row+836*4);
    if (b.high>b.low+12) {
        unsigned range=b.high-b.low;
        unsigned a=b.low+(range+5)/10, z=b.high-(range+5)/10;
        unsigned prev=b.low;
        for (unsigned x=697;x<=975;x++) {
            unsigned v=pkx_y8(row+4*x);
            if (v>a && v<z) b.width++;
            if (prev>v+4) b.reversals++;
            prev=v;
        }
    }
    return b;
}
static inline uint32_t pkx_pattern(const uint8_t *row) {
    uint32_t bits=0;
    for (unsigned i=0;i<32;i++)
        if (pkx_y8(row+4*(212+i*11))>128) bits|=1u<<i;
    return bits;
}
static inline bool pkx_card_sample(pkx_card *c,const uint8_t *p,uint64_t stamp,unsigned fence,
                                  unsigned wait,unsigned gpu,unsigned queued) {
    if (!p || !fence || !stamp || stamp<=c->last || !pkx_marked(p)) return false;
    const uint8_t *raw=p+4864*1003;
    uint32_t signature=pkx_pattern(raw);
    if (!signature || signature==~0u) return false;
    if (!c->first) c->first=stamp;
    if (stamp-c->first>9000000) return false;
    unsigned elapsed=(unsigned)(stamp-c->first);
    if (c->last && c->last>=c->first+1350000 && elapsed<=4950000) {
        pkx_add_interval(&c->animation,stamp-c->last,wait,gpu,0,queued);
        if (signature!=c->prev_hash) c->changes++;
    }
    c->last=stamp;
    c->prev_hash=signature;
    c->seen++;
    // Prefer a settled frame even if a static chart produces only one swap.
    if (!c->fixtures || (elapsed<4850000 && (elapsed<1200000 || c->fixtures<5))) {
        const unsigned y[4]={1003,1214,1426,1637};
        for (unsigned j=0;j<4;++j) c->rows[j]=pkx_band_sample(p+4864*y[j]);
        c->fixtures++;
        c->fence=fence;
    }
    return true;
}
#endif
