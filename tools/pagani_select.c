/* No writes to hardware. Sample only the inherited active-low Plus input. */
#include <stdint.h>
static uint32_t word(const unsigned char *p) {
    return (uint32_t)p[0]<<24 | (uint32_t)p[1]<<16 | (uint32_t)p[2]<<8 | p[3];
}
static int pagani(const unsigned char *dt) {
    if (!dt || word(dt)!=0xd00dfeed) return 0;
    uint32_t size=word(dt+4), at=word(dt+8), strings=word(dt+12);
    if (size<64 || size>0x800000 || at<40 || at>size-8 || strings>=size ||
        word(dt+at)!=1 || dt[at+4]) return 0;
    at+=8;
    const char model[]="Qualcomm Technologies, Inc. Sun MTP,pagani";
    for (unsigned i=0;i<256 && at<=size-12;i++) {
        uint32_t op=word(dt+at);
        if (op==4) { at+=4; continue; }
        if (op!=3) break;
        uint32_t n=word(dt+at+4), k=word(dt+at+8);
        at+=12;
        if (n>size-at || k>=size-strings) return 0;
        if (n==sizeof(model) && size-strings-k>=6) {
            unsigned j=0;
            while(j<6 && dt[strings+k+j]=="model"[j]) ++j;
            if (j==6) {
                for(j=0;j<n;j++) if (dt[at+j]!=model[j]) return 0;
                return 1;
            }
        }
        at+=(n+3)&~3u;
    }
    return 0;
}
#ifdef HOST
extern uint32_t sample(unsigned);
extern void delay(void);
#else
static uint32_t sample(unsigned n) { return ((volatile const uint32_t *)0xf161000ULL)[n]; }
static void delay(void) {
    uint64_t start,now;
    __asm__ volatile("mrs %0,cntvct_el0":"=r"(start));
    do { __asm__ volatile("mrs %0,cntvct_el0":"=r"(now)); } while(now-start<192000);
}
#endif
int pick(const unsigned char *dt) {
    if (!pagani(dt)) return 0;
#ifndef HOST
    uint64_t hz;
    __asm__ volatile("mrs %0,cntfrq_el0":"=r"(hz));
    if (hz!=19200000) return 0;
#endif
    uint32_t cfg=sample(0);
    if (cfg&0x23c) return 0;
    /* Count 250 ms held, then require 60 ms released. A stuck low line or
     * a bouncing key cannot keep the phone away from Android on reboot. */
    unsigned low=0, high=0;
    for(unsigned t=0;t<400;t++) {
        if (sample(0)!=cfg) return 0;
        uint32_t raw=sample(1);
        if (raw==UINT32_MAX) return 0;
        if (low<25) {
            low=(raw&1)?0:low+1;
            if (t>=119 && low<25) return 0;
        } else {
            high=(raw&1)?high+1:0;
            if (high==6) return 1;
        }
        delay();
    }
    return 0;
}
