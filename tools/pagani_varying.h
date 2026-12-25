/* Connect AIR user semantics before NIR lowers IO. See the K90 e7ff60d7
 * air_interface.inc and air_metal_render_create.inc for the sparse-output
 * example. Keep a positional input with no producer in its original slot
 * unless a named input must use that slot. No remap on ambiguous names. */
#pragma once
#include <stdint.h>
#include <string.h>

static inline int pkx_semantic_equal(const char *a,const char *b)
{
    if (!a || !b || !*a || !*b) return 0;
    size_t x=strlen(a),y=strlen(b);
    if (x>6 && !memcmp(a,"user(",5) && a[x-1]==')') { a+=5; x-=6; }
    if (y>6 && !memcmp(b,"user(",5) && b[y-1]==')') { b+=5; y-=6; }
    return x==y && !memcmp(a,b,x);
}

/* Return -1 for an invalid table, 0 for identity, or a positive count.
 * All table accesses are bounded even if shader metadata is incomplete.
 * The caller applies a successful plan simultaneously, including swaps. */
static inline int pkx_varying_map(const struct air_varying *v,unsigned nv,
                                  const struct air_varying *f,unsigned nf,
                                  unsigned first,unsigned char map[32])
{
    if (!v || !f || !nv || !nf || nv>32 || nf>32 || first>32) return -1;
    uint32_t ins=0,outs=0,matched=0,occupied=0;
    for (unsigned i=0;i<32;i++) map[i]=(unsigned char)i;
    for (unsigned i=0;i<nv;i++) {
        unsigned k=v[i].slot-first;
        if (k>=32 || (outs&(1u<<k))) return -1;
        outs|=1u<<k;
    }
    for (unsigned j=0;j<nf;j++) {
        unsigned from=f[j].slot-first;
        if (from>=32 || (ins&(1u<<from))) return -1;
        ins|=1u<<from;
        for (unsigned i=0;i<nv;i++) {
            if (!pkx_semantic_equal(f[j].name,v[i].name)) continue;
            unsigned to=v[i].slot-first;
            if (matched&(1u<<from) || occupied&(1u<<to) ||
                !f[j].components || f[j].components>v[i].components) return -1;
            map[from]=(unsigned char)to;
            matched|=1u<<from;
            occupied|=1u<<to;
        }
    }
    uint32_t missing=ins&~matched;
    uint32_t collision=missing&occupied;
    occupied|=missing;
    for (unsigned j=0;j<32;j++) {
        if (!(collision&(1u<<j))) continue;
        uint32_t available=~(occupied|outs);
        if (!available) return -1;
        unsigned dest=0;
        while (!(available&(1u<<dest))) ++dest;
        map[j]=(unsigned char)dest;
        occupied|=1u<<dest;
    }
    int changed=0;
    for (unsigned i=0;i<32;i++) if (map[i]!=i) ++changed;
    return changed;
}
