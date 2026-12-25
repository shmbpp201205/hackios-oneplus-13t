/* Standalone freestanding AArch64 test. QEMU virt RAM only. */
#include "pagani_transfer.h"
static volatile uint8_t src[PKX_TRANSFER_BYTES+256] __attribute__((aligned(128)));
static volatile uint8_t dst[PKX_TRANSFER_BYTES+256] __attribute__((aligned(128)));
extern "C" __attribute__((noreturn)) void run()
{
    unsigned err=0;
    for (unsigned pass=0;pass<4;pass++) {
        unsigned u=(pass&1)?64:128, v=(pass&2)?64:128;
        for (unsigned i=0;i<sizeof(src);i++) {
            src[i]=(uint8_t)(i*37u+(i>>13)+pass*73u);
            dst[i]=0xDA;
        }
        pkx_transfer_stream((uint8_t*)&dst[v],(const uint8_t*)&src[u]);
        for (unsigned i=0;i<sizeof(src);i++) {
            bool active=i>=v && i-v<PKX_TRANSFER_BYTES;
            uint8_t expected=active ? src[i-v+u] : 0xDA;
            err|=(unsigned)(dst[i]^expected);
            err|=(unsigned)(src[i]^(uint8_t)(i*37u+(i>>13)+pass*73u));
        }
    }
    /* ARM semihosting SYS_EXIT_EXTENDED. The emulator receives status only. */
    uint64_t result[2]={0x20026,err?1u:0u};
    __asm__ volatile("mov x0,#0x20\n\tmov x1,%0\n\thlt #0xf000"
                     :: "r"(result):"x0","x1","memory");
    for (;;) __asm__ volatile("wfi");
}
__asm__(".section .text.start,\"ax\"\n.global _start\n_start:\n"
        "mov x0,#0x46000000\nmov sp,x0\nbl run\n");
