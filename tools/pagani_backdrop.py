"""Trace what CA hands the encoder for a calibration backdrop. No user pixels."""
from pathlib import Path
from pagani_mirror import patch
import sys


def metal(src):
    main=src/"annibalemetal.m"
    a='#include "annibalemetal_stitch.inc"'
    patch(main,[(a,'''static void pkx_event(unsigned,const char *);
static unsigned pkx_specialization,pkx_refusals,pkx_caps;
'''+a),('PKX_PASSES, PKX_EVENTS','PKX_PASSES, PKX_MISSING, PKX_OBSERVED, PKX_EVENTS'),
        ('static unsigned names[8];','static unsigned names[3];'),
        ('for (unsigned j=0;j<8;j++) {\n        unsigned old=0;',
         'for (unsigned j=0;j<3;j++) {\n        unsigned old=0;'),
        ('    int fd=open("/dev/console",O_WRONLY|O_NOCTTY);\n    if (fd>=0) {\n        if (n>0 && n<(int)sizeof(line)) write(fd,line,n);\n        close(fd);\n    }\n}\n#include "annibalemetal_device.inc"',r'''    int fd=open("/dev/console",O_WRONLY|O_NOCTTY);
    if (fd>=0) {
        if (n>0 && n<(int)sizeof(line)) write(fd,line,n);
        n=snprintf(line,sizeof(line),"PKX-FX caps=%x function=%u refuse=%u\n",
            __atomic_load_n(&pkx_caps,__ATOMIC_RELAXED),
            __atomic_load_n(&pkx_specialization,__ATOMIC_RELAXED),
            __atomic_load_n(&pkx_refusals,__ATOMIC_RELAXED));
        if (n>0 && n<(int)sizeof(line)) write(fd,line,n);
        close(fd);
    }
}
#include "annibalemetal_device.inc"''')])
    patch(src/'annibalemetal_stitch.inc',[
        ('if (function == nil && error != NULL)\n\t\t*error = why;',
         '''if (function == nil && !strcmp(getprogname(),"backboardd")) {
        __atomic_fetch_add(&pkx_specialization,1,__ATOMIC_RELAXED);
        pkx_event(11,[name UTF8String]);
    }
    if (function == nil && error != NULL)
        *error = why;''')])
    p=src/'annibalemetal_device.inc'
    t=p.read_text()
    start=t.index('- (id)newRenderPipelineStateWithDescriptor:')
    end=t.index('if (render == NULL)',start)
    raw=t[start:end]
    assert raw.count('return [self fail:error with:')==6
    p.write_text(t[:start]+raw.replace('return [self fail:error with:',
        'return __atomic_fetch_add(&pkx_refusals,1,__ATOMIC_RELAXED), [self fail:error with:')+t[end:])
    patch(src/'annibalemetal_commandbuffer_submit.inc',[
        ('if (sec>=95 && sec<230) pkx_note_events(sec);',r'''if (sec>=125 && sec<175) {
                id<MTLDevice> dev=[_queue device];
                unsigned bits=0;
                for (unsigned i=1;i<=8;i++) if ([dev supportsFamily:(MTLGPUFamily)(1000+i)]) bits|=1u<<i;
                __atomic_store_n(&pkx_caps,bits,__ATOMIC_RELAXED);
                pkx_note_events(sec);
            }''')])
    patch(src/'annibalemetal_renderencoder.inc',[
        ('BOOL _ended, _complained, _importedColorPassBegun;',
         'BOOL _ended, _complained, _importedColorPassBegun;\n    unsigned _pkxState, _pkxDraw;'),
        ('- (void)setRenderPipelineState:(id)state { _pipeline = state; }',
         '- (void)setRenderPipelineState:(id)state { _pipeline = state; _pkxState|=state?1:2; }'),
        ('if (_ended || count == 0 || instances == 0) return;',
         '++_pkxDraw;\n    if (_ended || count == 0 || instances == 0) return;')])
    patch(src/'annibalemetal_renderencoder_spi.inc',[
        ('        if (_clears) pkx_event(PKX_EMPTY,NULL);',r'''        if (_clears) pkx_event(PKX_EMPTY,NULL);
    }
    if (_color[0] && !strcmp(getprogname(),"backboardd")) {
        const unsigned width=(unsigned)[_color[0] width],height=(unsigned)[_color[0] height];
        unsigned roi=(width==912 && height==212)?1:(width==1060 && height==360)?2:0;
        static unsigned sampled;
        if (roi && !(sampled&roi) && rw_ticks_us(mach_absolute_time())>=100000000) {
            sampled|=roi;
            if (_pipeline) pkx_event(PKX_OBSERVED,[[_pipeline fragmentFunctionName] UTF8String]);
            unsigned mask=0,tw=0,th=0;
            for (unsigned j=0;j<_fragmentTextureCount && j<32;++j) {
                id t=_fragmentTextures[j];
                if(!t) continue;
                mask|=1u<<j;
                if ([t width]>tw) {tw=(unsigned)[t width];th=(unsigned)[t height];}
            }
            int fd=open("/dev/console",O_WRONLY|O_NOCTTY);
            if (fd>=0) {
                char line[164];
                int n=snprintf(line,sizeof(line),
                    "PKX-FX enc r=%u p=%u draw=%u b=%u,%u t=%x %ux%u vp=%d,%d,%d,%d sc=%u,%u,%u,%u clr=%u c=%u,%u,%u\n",
                    roi,_pkxState,_pkxDraw,_vertexBufferCount,_fragmentBufferCount,mask,tw,th,
                    (int)_viewportRect[0],(int)_viewportRect[1],(int)_viewportRect[2],(int)_viewportRect[3],
                    _scissorRect[0],_scissorRect[1],_scissorRect[2],_scissorRect[3],_clears,
                    _colorCount,(unsigned)[_color[0] pixelFormat],(unsigned)[_color[1] pixelFormat]);
                if (n>0 && n<(int)sizeof line) write(fd,line,n);
                close(fd);
            }
        }''')])


if __name__=='__main__':
    metal(Path(sys.argv[1]))
