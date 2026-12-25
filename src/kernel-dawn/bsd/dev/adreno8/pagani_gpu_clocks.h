/* SM8750, crystal source only. Retain other voters and release in reverse
 * order. Hardware exposes read-only live state above the enable bit. */
#ifndef PAGANI_GPU_CLOCKS_H
#define PAGANI_GPU_CLOCKS_H
struct pkx_branch { uint32_t offset, before; };
struct pkx_votes {
    struct pkx_branch list[12];
    unsigned count;
};
static const uint32_t pkx_branches[]={
    0x90e4,0x90d4,0x90bc,0x9060,0x9070,0x910c,0x9010,0x9110,
    0x7000,0x90f4,0x93e8,0x90e8
};
_Static_assert(sizeof(pkx_branches)/sizeof(pkx_branches[0])==12,"branch count");
static bool pkx_clock_before(struct pkx_votes *v)
{
    if (v->count) return false;
    for (unsigned i=0;i<12;i++) {
        uint32_t x=pkx_cc_read(pkx_branches[i]);
        if (x==UINT32_MAX) return false;
        v->list[i]=(struct pkx_branch){pkx_branches[i],x};
    }
    v->count=12;
    return true;
}
static bool pkx_clock_restore(struct pkx_votes *v)
{
    while (v->count) {
        struct pkx_branch *b=&v->list[v->count-1];
        uint32_t now=pkx_cc_read(b->offset);
        if (now==UINT32_MAX) return false;
        if ((b->before^now)&1u) {
            if (b->before&1u) return false;
            pkx_cc_write(b->offset,now&~1u);
            if (pkx_cc_read(b->offset)&1u) return false;
        }
        --v->count;
    }
    return true;
}
#endif
