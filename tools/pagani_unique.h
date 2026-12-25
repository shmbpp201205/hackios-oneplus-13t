/* A commit can bind the same resource hundreds of times. This is a
 * private index into the existing 256-element arrays, not an ownership
 * or lifetime cache. Drop it before returning from each submission. */
#pragma once
#include <stdbool.h>
#include <stdint.h>
struct pkx_index_set {
    uint16_t index[512];
};

/* Keeping typed arrays avoids aliasing a T** through void**. An
 * unrepresentable binding forces the ordinary full synchronisation. */
#define PKX_DEFINE_UNIQUE(suffix,element) \
static inline bool pkx_unique_##suffix(struct pkx_index_set *set,struct element **array, \
                                       unsigned *n,struct element *item) \
{ \
    if (!item || *n>256) return false; \
    uintptr_t h=(uintptr_t)item; \
    unsigned pos=(unsigned)(((h>>4)^(h>>15)^(h>>25))&511u); \
    for (unsigned i=0; i<512; ++i, pos=(pos+1u)&511u) { \
        unsigned ix=set->index[pos]; \
        if (!ix) { \
            if (*n==256) return false; \
            array[*n]=item; \
            set->index[pos]=(uint16_t)(++*n); \
            return true; \
        } \
        if (ix>*n) return false; \
        if (array[ix-1]==item) return true; \
    } \
    return false; \
}
struct rwa_texture;
struct rwa_buffer;
PKX_DEFINE_UNIQUE(texture,rwa_texture)
PKX_DEFINE_UNIQUE(buffer,rwa_buffer)
#undef PKX_DEFINE_UNIQUE
