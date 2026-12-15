/* Single-layer fast path. No display register, IOMMU or memory-layout change. */
#ifndef PKX_NATIVE_SCREEN_H
#define PKX_NATIVE_SCREEN_H
static inline bool
pkx_native_rect(const int32_t rect[4])
{
    /* The framebuffer ABI gives the whole image when either extent is absent. */
    return rect[2]<=0 || rect[3]<=0 ||
           (!rect[0] && !rect[1] && rect[2]==1216 && rect[3]==2640);
}
static inline bool
pkx_native_layout(uint32_t width, uint32_t height, uint32_t panel_w, uint32_t panel_h,
                  uint32_t pitch, uint32_t surface_w, uint32_t surface_h, uint32_t row,
                  uint32_t bpe, uint32_t planes, uint32_t format, uint64_t offset,
                  uint64_t bytes, const int32_t src[4], const int32_t dst[4])
{
    return width==1216 && height==2640 && width==panel_w && height==panel_h &&
        pitch==4864 && surface_w==width && surface_h==height && row==pitch &&
        bpe==4 && !planes && format==0x42475241u && !(offset&63u) &&
        offset<=bytes && bytes-offset>=(uint64_t)row*height &&
        pkx_native_rect(src) && pkx_native_rect(dst);
}
#endif
