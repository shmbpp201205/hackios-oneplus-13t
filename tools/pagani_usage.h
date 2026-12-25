/* 24B119 MTLTextureUsageNoConcurrentAccess and BlockWritesOnly are
 * optimization promises. Keep the public access bits and all barriers.
 * The caller-visible descriptor must retain the original usage. */
#pragma once
static inline unsigned pkx_storage_usage(unsigned usage)
{
    const unsigned hints=0x10000u|0x20000u;
    const unsigned access=1u|2u|4u; /* shader read/write, render target */
    const unsigned known=access|16u; /* also pixel format views */
    if (!(usage&access) || (usage&~(known|hints))) return usage;
    return usage&~hints;
}
