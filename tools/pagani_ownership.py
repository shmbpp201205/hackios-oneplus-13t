"""Use the caller's refreshed stamp only for single-owner texture copies.

No GPU coherence is assumed. A new direct buffer use or a second texture
permanently restores the ordinary synchronized map and byte comparison.
"""
from pathlib import Path
from pagani_mirror import patch
import sys


def air(path):
    header=Path(__file__).with_suffix('.h').read_text().replace('#pragma once','')
    private=path.with_name('air_metal_resource_private.h')
    patch(private,[('   bool mirror_hashed;', '   bool mirror_hashed;\n   unsigned char pkx_owner;')])
    marker='struct pkx_surface_record {'
    patch(path,[
        (marker,header+r'''
void rwa_pkx_buffer_use(struct rwa_buffer *,unsigned);
void
rwa_pkx_buffer_use(struct rwa_buffer *b,unsigned fresh)
{
   if (!b) return;
   RWA_LOCKED;
   pkx_owner_observe(&b->pkx_owner,fresh && b->mirror && b->mirror_hashed);
}
'''+marker),
        ('   backing->source = source;',
         '   backing->source = source;\n   pkx_owner_attach(&source->pkx_owner);'),
        ('      if (stats) {\n         if (r->state.private_copy)',
         '''      if (stats && pkx_owner_sole(pin->src->pkx_owner,pin->b->source==pin->src,ok))
         r->state.private_copy=true;
      else pkx_mirror_expose(&r->state);
      if (stats) {
         if (r->state.private_copy)''')])


def metal(directory):
    a='void (*pkx_private_copy)(struct rwa_texture *,unsigned);'
    b='*(void **)&mesa.pkx_private_copy=dlsym(mesa.handle,"rwa_pkx_private_copy");'
    patch(directory/'annibalemetal_mesa.inc',[
        (a,a+'\n    void (*pkx_buffer_use)(struct rwa_buffer *,unsigned);'),
        (b,b+'\n    *(void **)&mesa.pkx_buffer_use=dlsym(mesa.handle,"rwa_pkx_buffer_use");')])
    # The public -buffer getter by itself gives no access to map. Mark the
    # backing shared before the pointer, a direct command or an argument
    # buffer can escape, including if that happened before the first view.
    patch(directory/'annibalemetal_texture.inc',[
        ('''- (id)buffer
{
    if (_buffer && _iosurface && mesa.pkx_private_copy)
        mesa.pkx_private_copy(_texture,0);
    return _buffer;
}''','- (id)buffer                       { return _buffer; }'),
        ('''        if (mesa.pkx_private_copy && !strcmp(getprogname(),"backboardd"))
            mesa.pkx_private_copy([texture mesaTexture],1);''','')])
    # `own` refers to a true shared-memory import. Only the fallback buffer
    # has separate backing worth tracking. No access to the caller's memory
    # except through the existing vm_read_overwrite path.
    expose='if (_callerBytes && mesa.pkx_buffer_use) mesa.pkx_buffer_use(_mesa,0);'
    a='_callerBytes = (void *)bytes;'
    b='- (struct rwa_buffer *)mesaBuffer\n{'
    patch(directory/'annibalemetal_buffer_pipeline.inc',[
        (a,a+'''
    if (!own && _mesa && _callerBytes && mesa.pkx_buffer_use && !strcmp(getprogname(),"backboardd"))
        mesa.pkx_buffer_use(_mesa,1);'''),
        (b,b+'\n    '+expose),
        ('- (void *)contents          { return _contents; }','- (void *)contents { '+expose+' return _contents; }'),
        ('- (void)didModifyRange:(NSRange)range    { (void)range; }',
         '- (void)didModifyRange:(NSRange)range { (void)range; '+expose+' }')])


if __name__=='__main__':
    {'air':air,'metal':metal}[sys.argv[1]](Path(sys.argv[2]))
