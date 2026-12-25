/* Locate the raw moving boundary and each filtered half-contrast crossing.
 * A fixed gradient might pass a spatial blur test. It cannot track a moving
 * edge. Aggregate only the displacement and error relative to the raw edge. */
#pragma once
struct pkx_follow {
    unsigned n,invalid,xmin,xmax,ymin[3],ymax[3],emin[3],emax[3],absolute[3];
};

static inline unsigned pkx_crossing(const uint8_t *row,unsigned a,unsigned b)
{
    if (a>255 || b>255 || b<a+16) return 0;
    unsigned high=0,cross=0;
    for (unsigned x=705;x<968;x++) {
        if (pkx_y8(row+x*4)*2>=a+b) {
            if (!high) cross=x;
            if (++high==3) return cross;
        } else high=0;
    }
    return 0;
}
static inline void pkx_follow_check(pkx_follow *z,unsigned x,const unsigned y[3])
{
    if (x<788 || x>884 || z->n>=4096) { ++z->invalid; return; }
    for (unsigned i=0;i<3;i++) if (y[i]<706 || y[i]>965) { ++z->invalid; return; }
    if (!z->n || x<z->xmin) z->xmin=x;
    if (x>z->xmax) z->xmax=x;
    for (unsigned i=0;i<3;i++) {
        unsigned e=256+y[i]-x;
        if (!z->n || y[i]<z->ymin[i]) z->ymin[i]=y[i];
        if (y[i]>z->ymax[i]) z->ymax[i]=y[i];
        if (!z->n || e<z->emin[i]) z->emin[i]=e;
        if (e>z->emax[i]) z->emax[i]=e;
        z->absolute[i]+=x>y[i]?x-y[i]:y[i]-x;
    }
    ++z->n;
}
