/* End of the existing native AA594 presenter, after the GPU write fence.
 * Neither the panel's mapping nor its scanout address is changed here.
 * The alternate loop is only for an aligned, non-overlapping BGRA frame.
 * Keep the kernel's integer-only pair stores and don't prefetch the panel. */
#pragma once
#include <stdint.h>
#include <stddef.h>

enum { PKX_TRANSFER_BYTES = 4864*2640, PKX_TRANSFER_WARM = 96,
       PKX_TRANSFER_PAIRS = 512, PKX_TRANSFER_BUCKETS = 85 };
static_assert(PKX_TRANSFER_BYTES%128==0 && PKX_TRANSFER_BYTES>512,"full blocks");

static inline bool pkx_transfer_allowed(uintptr_t dst,uintptr_t src,size_t n,
                                         unsigned dim,bool fence_ok,bool idle)
{
    if (n!=PKX_TRANSFER_BYTES || dim<256 || !fence_ok || !idle ||
        !src || !dst || ((src|dst)&63u) ||
        src>UINTPTR_MAX-n || dst>UINTPTR_MAX-n) return false;
    return src+n<=dst || dst+n<=src;
}

#if defined(__aarch64__) || defined(__arm64__)
/* Caller validates BOTH ranges for the complete frame. Each 128-byte
 * iteration reads and writes exactly eight 16-byte pairs. Even the last
 * prefetch is within the original source. No SIMD state or cache flush. */
static inline void pkx_transfer_stream(uint8_t *dst,const uint8_t *src)
{
    const uint8_t *prefetch_end=src+PKX_TRANSFER_BYTES-512;
    const uint8_t *end=src+PKX_TRANSFER_BYTES;
    __asm__ volatile(
        "1:\n\t"
        "cmp %[s],%[limit]\n\t"
        "b.hs 2f\n\t"
        "prfm pldl1strm,[%[s],#512]\n\t"
        "prfm pldl1strm,[%[s],#576]\n\t"
        "2:\n\t"
        "ldp x8,x9,[%[s]]\n\t"
        "ldp x10,x11,[%[s],#16]\n\t"
        "ldp x12,x13,[%[s],#32]\n\t"
        "ldp x14,x15,[%[s],#48]\n\t"
        "stnp x8,x9,[%[d]]\n\t"
        "stnp x10,x11,[%[d],#16]\n\t"
        "stnp x12,x13,[%[d],#32]\n\t"
        "stnp x14,x15,[%[d],#48]\n\t"
        "ldp x8,x9,[%[s],#64]\n\t"
        "ldp x10,x11,[%[s],#80]\n\t"
        "ldp x12,x13,[%[s],#96]\n\t"
        "ldp x14,x15,[%[s],#112]\n\t"
        "stnp x8,x9,[%[d],#64]\n\t"
        "stnp x10,x11,[%[d],#80]\n\t"
        "stnp x12,x13,[%[d],#96]\n\t"
        "stnp x14,x15,[%[d],#112]\n\t"
        "add %[s],%[s],#128\n\t"
        "add %[d],%[d],#128\n\t"
        "cmp %[s],%[end]\n\t"
        "b.lo 1b"
        : [s]"+&r"(src),[d]"+&r"(dst)
        : [limit]"r"(prefetch_end),[end]"r"(end)
        : "x8","x9","x10","x11","x12","x13","x14","x15","cc","memory");
}
#endif

/* Only the probe build compares paths. Interleave A B B A, omit warm-up
 * and ineligible frames. Stop using the candidate on any overlap or slow
 * transfer, and always return to the original path when the probe ends. */
struct pkx_transfer_bin {
    uint64_t us;
    unsigned n,peak,slow,cross,hist[PKX_TRANSFER_BUCKETS];
};
struct pkx_transfer {
    pkx_transfer_bin bin[2];
    unsigned warm,excluded,stopped;
};
static inline unsigned pkx_transfer_plan(const pkx_transfer *t,bool eligible)
{
    unsigned k=t->bin[0].n+t->bin[1].n;
    if (!eligible || t->stopped || t->warm<PKX_TRANSFER_WARM ||
        k>=2u*PKX_TRANSFER_PAIRS) return 0;
    return (k%4==1 || k%4==2) ? 2 : 1;
}
static inline void pkx_transfer_finish(pkx_transfer *t,unsigned plan,bool eligible,
                                        uint64_t begin,uint64_t end,bool crossed)
{
    if (!eligible) { ++t->excluded; return; }
    if (t->warm<PKX_TRANSFER_WARM) { ++t->warm; return; }
    if (!plan || plan>2 || t->stopped) return;
    if (end<=begin || end-begin>300000000) { t->stopped=1; return; }
    pkx_transfer_bin &bin=t->bin[plan-1];
    unsigned us=(unsigned)(end-begin);
    bin.us+=us;
    ++bin.n;
    if (us>bin.peak) bin.peak=us;
    unsigned index=(us-1)/25;
    ++bin.hist[index<PKX_TRANSFER_BUCKETS ? index : (unsigned)PKX_TRANSFER_BUCKETS-1];
    bin.cross+=(unsigned)crossed;
    bin.slow+=(unsigned)(us>=1600);
    if (plan==2 && (crossed || us>=2100)) t->stopped=2;
    if (!t->stopped && t->bin[0].n==t->bin[1].n && t->bin[0].n>=32 &&
            t->bin[1].us*100>t->bin[0].us*115) t->stopped=3;
}
static inline unsigned pkx_transfer_p95(const pkx_transfer_bin &b)
{
    unsigned remain=(b.n*95+99)/100;
    if (!remain) return 0;
    for (unsigned i=0;i<PKX_TRANSFER_BUCKETS;i++) {
        if (remain<=b.hist[i]) return i+1==PKX_TRANSFER_BUCKETS ? b.peak : (i+1)*25;
        remain-=b.hist[i];
    }
    return 0;
}

/* Production preview: use the measured result on this boot only. A change
 * in scanout eligibility always uses the original presenter. Once a late
 * transfer has been observed, there is no re-arm during this boot. */
struct pkx_transfer_run {
    uint64_t us;
    unsigned decision,n,peak,slow,stop;
};
static inline unsigned pkx_transfer_choose(const pkx_transfer *t)
{
    const pkx_transfer_bin &a=t->bin[0], &b=t->bin[1];
    if (t->stopped) return 1;
    if (a.n!=PKX_TRANSFER_PAIRS || b.n!=PKX_TRANSFER_PAIRS) return 0;
    if (!a.us || !b.us || a.cross || b.cross || b.peak>=1800 ||
        b.slow>a.slow || b.us*100>a.us*98 || b.peak>a.peak ||
        !pkx_transfer_p95(a) || !pkx_transfer_p95(b) ||
        pkx_transfer_p95(b)>pkx_transfer_p95(a)) return 1;
    return 2;
}
static inline unsigned pkx_transfer_pick(const pkx_transfer *t,
                                        pkx_transfer_run *run,bool eligible)
{
    if (!eligible || run->stop) return 0;
    if (!run->decision) run->decision=pkx_transfer_choose(t);
    if (run->decision) return run->decision==2?3u:0u;
    return pkx_transfer_plan(t,true);
}
static inline void pkx_transfer_done(pkx_transfer *t,pkx_transfer_run *run,
    unsigned method,bool eligible,uint64_t begin,uint64_t end,bool crossed)
{
    if (method!=3) {
        pkx_transfer_finish(t,method,eligible,begin,end,crossed);
        return;
    }
    if (end<=begin || end-begin>300000000) { run->stop=1; return; }
    unsigned us=(unsigned)(end-begin);
    run->us+=us;
    ++run->n;
    if (us>run->peak) run->peak=us;
    run->slow+=(unsigned)(us>=1600);
    if (crossed || us>=1800) run->stop=2;
}
