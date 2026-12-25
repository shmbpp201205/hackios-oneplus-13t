/* Only true for the strong IOSurface reference in rw_surface_through_copy.
 * A plain MTLBuffer deallocator says nothing about the memory's lifetime. */
#pragma once
#include <stddef.h>
#include <stdint.h>
#include <stdbool.h>
static inline bool pkx_surface_extent(const void *base,size_t bytes,
                                      const void *mirror,size_t length)
{
    return base && base==mirror && bytes && length==bytes &&
           bytes<=UINT32_MAX && bytes<=UINTPTR_MAX-(uintptr_t)base;
}
static inline bool pkx_retained_match(bool held,bool sole,bool hashed,bool pending,
                                      uint64_t before,uint64_t now)
{
    return held && sole && hashed && !pending && before==now;
}
