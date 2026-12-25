"""Identify the QuartzCore render stages producing two calibration sizes.

Use backtrace on the encoder's own thread once per size at creation and
completion. Keep only offsets inside the 24B119 QuartzCore text segment.
Do not record load addresses, symbol names, surfaces or process memory.
"""
from pathlib import Path
import sys
from pagani_mirror import patch


def metal(src):
    a='#include "annibalemetal_commandbuffer.inc"'
    patch(src/'annibalemetal.m',[(a,r'''#include <execinfo.h>
static uint64_t rw_ticks_us(uint64_t);
static void pkx_encoder_origin(id tex,unsigned end)
{
    if (!tex || strcmp(getprogname(),"backboardd")) return;
    NSUInteger w=[tex width], h=[tex height];
    unsigned which=(w==912 && h==212)?1:(w==1060 && h==360)?2:0;
    if (!which || rw_ticks_us(mach_absolute_time())<100000000) return;
    static unsigned noted;
    unsigned bit=which<<(end*2);
    if (__atomic_fetch_or(&noted,bit,__ATOMIC_RELAXED)&bit) return;
    void *frames[16];
    int count=backtrace(frames,16);
    char line[109];
    int n=snprintf(line,sizeof(line),"PKX-FX path r=%u e=%u ca=",which,end);
    unsigned accepted=0;
    for (int i=1;i<count && accepted<8;i++) {
        Dl_info info;
        if (!dladdr(frames[i],&info) || !info.dli_fname || !info.dli_fbase) continue;
        const char *file=strrchr(info.dli_fname,'/');
        if (!file || strcmp(file+1,"QuartzCore")) continue;
        uintptr_t offset=(uintptr_t)frames[i]-(uintptr_t)info.dli_fbase;
        if (offset<4 || offset>=0x47da68 || (offset&3u)) continue;
        if (n<0 || (size_t)n>=sizeof(line)-11) return;
        n+=snprintf(line+n,sizeof(line)-n,"%s%x",accepted++?",":"",(unsigned)offset-4);
    }
    if (n<0 || (size_t)n>=sizeof(line)-1) return;
    line[n++]='\n';
    int fd=open("/dev/console",O_WRONLY|O_NOCTTY);
    if (fd>=0) { write(fd,line,(size_t)n); close(fd); }
}
'''+a)])
    a='return [[[AnnibaleMetalRenderEncoder alloc] initWithAnnibaleCommandBuffer:self'
    patch(src/'annibalemetal_commandbuffer.inc',[
        (a,'pkx_encoder_origin([[[descriptor colorAttachments] objectAtIndexedSubscript:0] texture],0);\n\t'+a)])
    a='sampled|=roi;'
    patch(src/'annibalemetal_renderencoder_spi.inc',[
        (a,a+'\n            pkx_encoder_origin(_color[0],1);')])


if __name__=="__main__":
    metal(Path(sys.argv[1]))
