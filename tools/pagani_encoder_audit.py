"""Account for empty backdrop passes before commands reach the GPU.

Diagnostic build only. Keep failures and unknown selectors visible even when
the client continues without setting a pipeline. Never log shader binaries,
buffers, pointers or labels. No readbacks, resource binding or draw changes.
"""
from pathlib import Path
import sys


def instrument(src):
    def edit(filename, old, new):
        p=src/('annibalemetal'+('_'+filename+'.inc' if filename else '.m'))
        s=p.read_text()
        if s.count(old)!=1:
            raise ValueError((filename,old))
        p.write_text(s.replace(old,new))

    a='#include "annibalemetal_device.inc"'
    edit('',a,r'''
enum {
    PKX_FAIL_RENDER, PKX_FAIL_COMPUTE, PKX_NIL_DRAW, PKX_NIL_DISPATCH,
    PKX_TILE, PKX_INDIRECT, PKX_BLIT, PKX_EMPTY, PKX_DRAWN, PKX_COPY,
    PKX_PASSES, PKX_EVENTS
};
static unsigned pkx_events[PKX_EVENTS],pkx_profile;
static void pkx_event(unsigned which, const char *function)
{
    if (strcmp(getprogname(),"backboardd")) return;
    __atomic_fetch_add(pkx_events+which,1,__ATOMIC_RELAXED);
    if (!function || !*function) return;
    static unsigned names[8];
    char key[40]={0};
    unsigned h=which+1;
    for (unsigned j=0;j<sizeof(key)-1 && function[j];++j) {
        char v=function[j];
        if (!(v=='_' || (v>='0' && v<='9') || (v>='a' && v<='z') ||
              (v>='A' && v<='Z') || v==':')) break;
        key[j]=v; h=h*31u+(unsigned)v;
    }
    if (!key[0] || !h) return;
    for (unsigned j=0;j<8;j++) {
        unsigned old=0;
        if (!__atomic_compare_exchange_n(&names[j],&old,h,false,__ATOMIC_RELAXED,__ATOMIC_RELAXED)) {
            if (old==h) break;
            continue;
        }
        int fd=open("/dev/console",O_WRONLY|O_NOCTTY);
        if (fd>=0) {
            char line[80];
            int n=snprintf(line,sizeof(line),"PKX-FX api %u %s\n",which,key);
            if (n>0 && n<(int)sizeof(line)) write(fd,line,n);
            close(fd);
        }
        break;
    }
}
static void pkx_note_events(unsigned sec)
{
    unsigned e[PKX_EVENTS];
    for (unsigned i=0;i<PKX_EVENTS;i++) e[i]=__atomic_load_n(pkx_events+i,__ATOMIC_RELAXED);
    char line[160];
    int n=snprintf(line,sizeof(line),
        "PKX-FX api t=%u p=%u bad=%u,%u nil=%u,%u tile=%u ind=%u blit=%u card=%u,%u copy=%u passes=%u\n",
        sec,__atomic_load_n(&pkx_profile,__ATOMIC_RELAXED),
        e[0],e[1],e[2],e[3],e[4],e[5],e[6],e[7],e[8],e[9],e[10]);
    int fd=open("/dev/console",O_WRONLY|O_NOCTTY);
    if (fd>=0) {
        if (n>0 && n<(int)sizeof(line)) write(fd,line,n);
        close(fd);
    }
}
'''+a)
    edit('device','\treturn profile;','\t__atomic_store_n(&pkx_profile,(unsigned)profile,__ATOMIC_RELAXED);\n\treturn profile;')
    a='if (render == NULL) {\n\t\t/* Both modules'
    edit('device',a,'if (render == NULL) {\n        pkx_event(PKX_FAIL_RENDER,fragment_name ?: vertex_name);\n\t\t/* Both modules')
    a='static unsigned compute_refused_logged;'
    edit('device_caps',a,a+'\n        pkx_event(PKX_FAIL_COMPUTE,[[function name] UTF8String]);')
    a='if (_pipeline == nil || _complained) {'
    edit('compute_argencoder',a,a+'\n        pkx_event(PKX_NIL_DISPATCH,NULL);')
    a='if (_pipeline == nil || (_colorCount == 0 && _depth == nil)) {'
    edit('renderencoder',a,a+'\n        pkx_event(PKX_NIL_DRAW,NULL);')
    a='rw_print("an indirect draw is not implemented'
    edit('renderencoder',a,'pkx_event(PKX_INDIRECT,NULL);\n    '+a)
    a='RW_ONCE("an indirect dispatch is not implemented'
    edit('compute_argencoder',a,'pkx_event(PKX_INDIRECT,NULL);\n    '+a)
    a='RW_ONCE("tile shading and imageblocks are not implemented;'
    edit('renderencoder_spi',a,'pkx_event(PKX_TILE,NULL);\n    '+a)
    a='rw_print("blit selector %s is not implemented'
    edit('blit',a,'pkx_event(PKX_BLIT,sel_getName(invocation.selector));\n    '+a)
    a='[self recordPassClearBeforeEnding:YES];'
    edit('renderencoder_spi',a,'''if (_color[0] && [_color[0] width]==912 && [_color[0] height]==212) {
        pkx_event(PKX_PASSES,NULL);
        if (_clears) pkx_event(PKX_EMPTY,NULL);
    }
    '''+a)
    a='[self recordPassClearBeforeEnding:NO];'
    edit('renderencoder',a,'''if (_color[0] && [_color[0] width]==912 && [_color[0] height]==212)
        pkx_event(PKX_DRAWN,[[_pipeline fragmentFunctionName] UTF8String]);
    '''+a)
    a='unsigned kind=0;'
    edit('commandbuffer_submit',a,a+'''
                if (nm && !strncmp(nm,"inplace_copy_",13)) pkx_event(PKX_COPY,NULL);''')
    edit('commandbuffer_submit','if (!(pkx_names & (1u<<kind))) {','if (0 && !(pkx_names & (1u<<kind))) {')
    # Keep separate cumulative snapshots before, between, and after the two
    # animation probes within the fixed console budget.
    a='pkx_last=sec;'
    edit('commandbuffer_submit',a,a+'\n            if (sec>=95 && sec<230) pkx_note_events(sec);')
    a='pkx_passes[7]);\n                if (n>0 && n<(int)sizeof(line)) write(fd,line,(size_t)n);'
    edit('commandbuffer_submit',a,a.replace('if (n>','if (sec>=125 && sec<175 && n>'))


if __name__=='__main__':
    instrument(Path(sys.argv[1]))
