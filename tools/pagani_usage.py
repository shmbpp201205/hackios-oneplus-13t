"""Adapt optional 24B119 access promises at the AIR boundary.

Preserve what the MTLTexture reports, including for a buffer-backed view.
Do not turn an unknown flag into MTLTextureUsageUnknown (all access).
"""
from pathlib import Path
import sys
from pagani_mirror import patch


def metal(src):
    hdr=Path(__file__).with_suffix(".h").read_text().replace("#pragma once","")
    a='static unsigned pkx_specialization,pkx_refusals,pkx_caps;'
    patch(src/'annibalemetal.m',[(a,a+'\n'+hdr+r'''
_Static_assert(MTLTextureUsageShaderRead==1 && MTLTextureUsageShaderWrite==2 &&
               MTLTextureUsageRenderTarget==4 && MTLTextureUsagePixelFormatView==16,
               "unexpected texture usage ABI");
static unsigned pkx_hints[4],pkx_alloc_bad,pkx_bad_use,pkx_bad_pix;
static void pkx_alloc_note(const struct rwa_texture_shape *s,int ok)
{
    if (strcmp(getprogname(),"backboardd")) return;
    if (!ok) {
        __atomic_fetch_add(&pkx_alloc_bad,1,__ATOMIC_RELAXED);
        __atomic_store_n(&pkx_bad_use,s->usage,__ATOMIC_RELAXED);
        __atomic_store_n(&pkx_bad_pix,s->pixel_format,__ATOMIC_RELAXED);
    } else if (s->usage!=pkx_storage_usage(s->usage)) {
        unsigned id=(s->usage>>16)&3u;
        __atomic_fetch_add(&pkx_hints[id],1,__ATOMIC_RELAXED);
        if (s->width==912 && s->height==212)
            __atomic_fetch_add(&pkx_hints[0],1,__ATOMIC_RELAXED);
    }
}
'''),("caps=%x function=%u refuse=%u\\n", "caps=%x fn=%u deny=%u hint=%u,%u,%u roi=%u miss=%u,%x,%u\\n"),
        ('__atomic_load_n(&pkx_refusals,__ATOMIC_RELAXED));',
         '__atomic_load_n(&pkx_refusals,__ATOMIC_RELAXED),\n            '+
         ',\n            '.join('__atomic_load_n(&'+v+',__ATOMIC_RELAXED)' for v in
         ('pkx_hints[1]','pkx_hints[2]','pkx_hints[3]','pkx_hints[0]','pkx_alloc_bad',
          'pkx_bad_use','pkx_bad_pix'))+');')])
    a='struct rwa_texture *texture = mesa.texture_create(_mesa, &made, why, sizeof(why));'
    patch(src/'annibalemetal_device.inc',[
        (a, 'made.usage=pkx_storage_usage(shape.usage);\n\t'+a+
            '\n\tpkx_alloc_note(&shape,texture!=NULL);')])
    a='texture = mesa.texture_from_buffer([_owner mesaDevice], &shape, _mesa, offset,'
    b='texture = ann_texture_for_surface(_mesa, &took, p, (const struct ann_texture_shape *)&shape,'
    intro='struct rwa_texture_shape request=shape;\n\trequest.usage=pkx_storage_usage(shape.usage);\n\t'
    patch(src/'annibalemetal_texture.inc',[
        (a,intro+a.replace('&shape','&request')),
        ('(unsigned)bytesPerRow, why, sizeof(why));','(unsigned)bytesPerRow, why, sizeof(why));'
            '\n\tpkx_alloc_note(&shape,texture!=NULL);'),
        (b,intro+b.replace('&shape','&request')),
        ('if (texture == NULL && client_memory) {',
         'if (texture || !client_memory) pkx_alloc_note(&shape,texture!=NULL);\n\t'
         'if (texture == NULL && client_memory) {')])


if __name__=="__main__":
    metal(Path(sys.argv[1]))
