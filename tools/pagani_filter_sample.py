"""Single-frame filter diagnosis. Never retain images or sample arbitrary apps."""
from pathlib import Path
import sys


def configure(src):
    p=src/'annibalemetal_commandbuffer_submit.inc'
    text=p.read_text()
    def change(a,b):
        nonlocal text
        assert text.count(a)==1,a
        text=text.replace(a,b)
    # Wait on at most one command buffer in the calibration window. This
    # instrument changes batching and is never part of a performance build.
    change('if (sec>=pkx_last+48) {','if (sec>=pkx_last+48 && sec<162) {')
    change('if (!(pkx_names & (1u<<kind))) {','if (0 && !(pkx_names & (1u<<kind))) {')
    a='pkx_passes[kind]++;'
    change(a,a+r'''
                    static unsigned test_commit,test_count;
                    const unsigned sec=(unsigned)(rw_ticks_us(mach_absolute_time())/1000000);
                    id<MTLTexture> t=work->textureCount>3 ? work->textures[3] : nil;
                    if (!test_commit && sec>=100 && sec<=142 && kind==5 && t &&
                        t.width>=680 && t.width<=1100 && t.height>=120 && t.height<=370)
                        test_commit=this_commit;
                    if (test_commit==this_commit && test_count<9 && mesa.texture_thumbnail) {
                        id<MTLTexture> dst=work->color[0];
                        id<MTLTexture> list[2]={t,dst};
                        unsigned range[2]={999,999},alpha[2]={999,999};
                        for (unsigned plane=0;plane<2;plane++) {
                            id tex=list[plane];
                            if (!tex || ([tex pixelFormat]!=80 && [tex pixelFormat]!=81 &&
                                [tex pixelFormat]!=70 && [tex pixelFormat]!=71)) continue;
                            uint8_t px[48*4*4]={0};
                            if (mesa.texture_thumbnail([tex mesaTexture],48,4,px)) continue;
                            unsigned lo=255,hi=0,sum=0;
                            for (unsigned i=0;i<48*4;i++) {
                                unsigned l=(px[4*i]+2u*px[4*i+1]+px[4*i+2])>>2;
                                if (l<lo) lo=l;
                                if (l>hi) hi=l;
                                sum+=px[4*i+3];
                            }
                            range[plane]=hi-lo;
                            alpha[plane]=sum/(48*4);
                        }
                        ++test_count;
                        int fd=open("/dev/console",O_WRONLY|O_NOCTTY);
                        if (fd>=0) {
                            char line[102];
                            int n=snprintf(line,sizeof(line),
                                "PKX-FX map k=%u %ux%u/%u=%u,%u %ux%u/%u=%u,%u\n",kind,
                                (unsigned)t.width,(unsigned)t.height,(unsigned)t.pixelFormat,range[0],alpha[0],
                                (unsigned)dst.width,(unsigned)dst.height,(unsigned)dst.pixelFormat,range[1],alpha[1]);
                            if (n>0 && n<(int)sizeof(line)) write(fd,line,n);
                            close(fd);
                        }
                    }''')
    p.write_text(text)


if __name__=='__main__':
    configure(Path(sys.argv[1]))
