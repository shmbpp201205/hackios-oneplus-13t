/* OnePlus 13T, 1216 x 2640, stock four-icon Home layout, 24B119.
 * Only active during controlled Home swipes in the disposable guest.
 * Keep aggregate measurements, never UI images, outside the presenter. */
#pragma once
#include <stdint.h>
struct pkx_dock {
    unsigned n,gestures,motion,changed,black,white,flat,flash,repeat;
    unsigned min_mean,max_mean,max_jump,min_range,peak_range,started,prev_fence;
    uint64_t press,last;
    uint8_t background[180],page[256];
};

static inline unsigned pkx_delta8(unsigned a,unsigned b) { return a>b?a-b:b-a; }
static inline void pkx_dock_sample(pkx_dock *z,const uint8_t *p,uint64_t now,
                                   uint64_t down,unsigned fence)
{
    if (!p || !down || !fence || now<down || now-down>=1000000 || now<=z->last ||
        down<z->press || (down!=z->press && z->gestures>=24)) return;
    if (fence==z->prev_fence) { ++z->repeat; return; }
    bool fresh=z->press!=down;
    if (fresh) {
        ++z->gestures;
        z->press=down;
        z->started=0;
    }
    z->prev_fence=fence;
    z->last=now;
    /* Horizontal strips below the rim, above/below the icons, and three
     * strips between icons. Pixel values come from the native GPU target. */
    const unsigned y[4]={2288,2306,2544,2560},x[3]={337,607,875};
    unsigned sum=0,lo=255,hi=0,delta=0;
    for (unsigned i=0;i<180;i++) {
        unsigned xx=(i<120)?200+(i%30)*28:x[(i-120)/20];
        unsigned yy=(i<120)?y[i/30]:2352+(i%20)*8;
        unsigned v=pkx_y8(p+yy*4864+xx*4);
        if (v<lo) lo=v;
        if (v>hi) hi=v;
        sum+=v;
        delta+=pkx_delta8(v,z->background[i]);
        z->background[i]=(uint8_t)v;
    }
    unsigned mean=(sum+90)/180,step=(delta+90)/180;
    if (!z->n || mean<z->min_mean) z->min_mean=mean;
    if (mean>z->max_mean) z->max_mean=mean;
    if (!z->n || hi-lo<z->min_range) z->min_range=hi-lo;
    if (hi-lo>z->peak_range) z->peak_range=hi-lo;
    if (z->n && step>z->max_jump) z->max_jump=step;
    z->black+=mean<=12;
    z->white+=mean>=243;
    z->flat+=hi-lo<=2;
    z->flash+=z->n && step>40;
    ++z->n;
    /* The Dock is fixed. Verify that a page actually moved above it. */
    unsigned diff=0;
    for (unsigned i=0;i<256;i++) {
        unsigned xx=78+(i%16)*71,yy=322+(i/16)*107;
        unsigned v=pkx_y8(p+yy*4864+xx*4);
        diff+=pkx_delta8(v,z->page[i])>=16;
        z->page[i]=(uint8_t)v;
    }
    if (!fresh && diff>=8) {
        ++z->changed;
        if (++z->started==4) ++z->motion;
    }
}
