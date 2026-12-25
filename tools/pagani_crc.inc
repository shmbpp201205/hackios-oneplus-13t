ufs_crc32(const uint8_t *p, uint64_t n)
{
    uint32_t c=~0u;
    while (n>=8) {
        uint64_t w;
        __builtin_memcpy(&w,p,8);
        __asm__(".arch_extension crc\ncrc32x %w0,%w0,%1" : "+r"(c) : "r"(w));
        n-=8; p+=8;
    }
    while (n) {
        unsigned w=*p++;
        __asm__(".arch_extension crc\ncrc32b %w0,%w0,%w1" : "+r"(c) : "r"(w));
        --n;
    }
    return ~c;
}
