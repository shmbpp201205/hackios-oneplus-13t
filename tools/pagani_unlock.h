/* First automatic swipe only; no injected input and no assumptions about a
 * bright screen. Tags are static UIView content from the guarded RAM observer.
 * Only native, completed backboardd output is admissible. */
#pragma once
#include <stdint.h>
#include <stddef.h>
#define PKX_UNLOCK_LOCK 0x6d93a57cu
#define PKX_UNLOCK_HOME 0xb4e71ac9u
struct pkx_unlock {
    uint64_t seen,down,up,locked,home,first,last;
    unsigned fence,mode,frames,n,us,peak,late,severe,delay,complete,stop;
    unsigned bins[128];
};
static inline unsigned pkx_unlock_marker(const uint8_t *pixels,size_t bytes)
{
    if (!pixels || bytes!=4864u*2640u) return 0;
    uint32_t code=0;
    for (unsigned i=0;i<32;++i) {
        unsigned bit=2;
        for (unsigned j=0;j<2;++j) {
            const uint8_t *p=pixels+4864u*(213+6*j)+4u*(38+6*i);
            unsigned white=p[0]>=236 && p[1]>=236 && p[2]>=236;
            unsigned black=p[0]<=19 && p[1]<=19 && p[2]<=19;
            if ((!white && !black) || (j && bit!=white)) return 0;
            bit=white;
        }
        code|=bit<<i;
    }
    return code==PKX_UNLOCK_LOCK ? 1u : code==PKX_UNLOCK_HOME ? 2u : 0u;
}
static inline unsigned pkx_unlock_p95(const struct pkx_unlock *s)
{
    if (!s->n) return 0;
    unsigned need=s->n-s->n/20;
    for (unsigned i=0;i<127;++i) {
        if (s->bins[i]>=need) return (i+1)*1000;
        need-=s->bins[i];
    }
    return s->peak;
}
static inline void pkx_unlock_sample(struct pkx_unlock *s,uint64_t now,
    uint64_t down,uint64_t up,unsigned events,unsigned cancelled,
    unsigned fence,unsigned mode,int eligible)
{
    if (s->stop || s->complete || now<70000000 || now>=96000000) return;
    if (cancelled) { s->stop=5; return; }
    if (now<s->seen) { s->stop=2; return; }
    s->seen=now;
    if (!eligible || !fence || mode>2) {
        if (down) s->stop=6;
        else s->mode=0;
        return;
    }
    unsigned fresh=fence!=s->fence;
    if (!down) {
        if (fresh) {
            s->fence=fence;
            s->mode=mode;
            if (mode==1) s->locked=now;
        }
        return;
    }
    if (down>now || up>now) return; /* concurrent event after this timestamp */
    if (!s->down) {
        s->down=down;
        if (s->mode!=1 || !s->locked || s->locked>=down ||
            down-s->locked>15000000) { s->stop=1; return; }
    }
    if (s->down!=down || events>31 || (up && (up<down || events!=31))) {
        s->stop=8; return;
    }
    if (now-down>5400000) { s->stop=4; return; }
    if (up) s->up=up;
    if (fresh) {
        if (s->last && now<=s->last) { s->stop=2; return; }
        if (!s->first) {
            s->first=now;
            s->delay=(unsigned)(now-down);
        } else {
            unsigned dt=(unsigned)(now-s->last);
            ++s->n;
            s->us+=dt;
            if (dt>s->peak) s->peak=dt;
            s->late+=dt>=25000;
            s->severe+=dt>=50000;
            unsigned bin=(dt-1)/1000;
            ++s->bins[bin>=127 ? 127 : bin];
        }
        s->last=now;
        ++s->frames;
        s->fence=fence;
        s->mode=mode;
    } else if (mode!=s->mode) {
        s->stop=6; return; /* A completed fence cannot acquire different pixels. */
    }
    if (s->up && mode==2 && s->frames>=3 && s->last>=s->up) {
        if (!s->home) s->home=now;
        /* Repeated presentation may confirm that Home remains visible.
         * It never contributes a new frame or a cadence interval. */
        if (now>s->home && now-s->home>=16668 && now-s->home<=250000)
            s->complete=1;
    } else {
        s->home=0;
    }
}
