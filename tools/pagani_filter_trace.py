"""Window-server render diagnostics. No reload, readback, stall or pixel change."""
from pathlib import Path
import sys


def inject(src):
    p=src/"annibalemetal_commandbuffer_submit.inc"
    text=p.read_text()

    def once(a,b):
        nonlocal text
        assert text.count(a)==1,a
        text=text.replace(a,b)

    # A few counters live under the same process-wide lock as the work loop.
    # Never convert dynamic user-supplied shader names to log messages.
    once("unsigned pkx_glass=0, pkx_direct_glass=0, pkx_texture=0;",r'''unsigned pkx_glass=0, pkx_direct_glass=0, pkx_texture=0;
    static unsigned pkx_names, pkx_last, pkx_passes[8],pkx_frames,pkx_work,pkx_long;
    static uint64_t pkx_encode_us,pkx_flush_us;
    unsigned pkx_effect=0;''')
    once("                pkx_glass |= glass;",r'''                pkx_glass |= glass;
                const char *nm=fn ? [fn UTF8String] : NULL;
                unsigned kind=0;
                if (nm && nm[0]) {
                    if (glass==1) kind=1;
                    else if (glass==2) kind=2;
                    else if (!strncmp(nm,"narrow_blur_",12)) kind=3;
                    else if (!strncmp(nm,"variable_blur_",14)) kind=4;
                    else if (!strncmp(nm,"downsample",10)) kind=5;
                    else if (!strncmp(nm,"upsample",8)) kind=6;
                }
                if (kind) {
                    pkx_effect|=1u<<kind;
                    pkx_passes[kind]++;
                    if (!(pkx_names & (1u<<kind))) {
                        pkx_names|=1u<<kind;
                        id t=nil;
                        unsigned mask=0;
                        for (unsigned i=0;i<work->textureCount && i<32;++i) {
                            if (!work->textures[i]) continue;
                            mask|=1u<<i;
                            if (!t) t=work->textures[i];
                        }
                        id c=work->color[0];
                        int fd=open("/dev/console",O_WRONLY|O_NOCTTY);
                        if (fd>=0) {
                            char line[161];
                            int n=snprintf(line,sizeof(line),"PKX-FX k=%u %.34s m=%x t=%ux%u/%u/%u o=%ux%u/%u/%u\n",
                                kind,nm,mask,(unsigned)[t width],(unsigned)[t height],
                                (unsigned)[t pixelFormat],(unsigned)[t mipmapLevelCount],
                                (unsigned)[c width],(unsigned)[c height],(unsigned)[c pixelFormat],
                                (unsigned)[c parentRelativeLevel]);
                            if (n>0 && n<(int)sizeof(line)) write(fd,line,(size_t)n);
                            close(fd);
                        }
                    }
                }''')
    once("/* One dispatch is one piece:",r'''if (pkx_trace) {
            SEL ks=sel_registerName("annibaleKernelName");
            NSString *kernel=[work->pipeline respondsToSelector:ks] ?
                ((id(*)(id,SEL))objc_msgSend)(work->pipeline,ks) : nil;
            const char *nm=kernel ? [kernel UTF8String] : NULL;
            if (nm && (strstr(nm,"blur") || strstr(nm,"downsample") || strstr(nm,"backdrop"))) {
                pkx_effect |= 128;
                pkx_passes[7]++;
            }
        }
        /* One dispatch is one piece:''')
    once("            pkx_sample |= pkx_index<=2;",r'''            pkx_sample |= pkx_index<=2;
            if (pkx_effect && pkx_sid) {
                static unsigned noted;
                unsigned new_bits=pkx_effect & ~noted;
                noted|=pkx_effect;
                if (new_bits) pkx_sample=true;
            }''')
    once("rw_timing_commit(commit_count, encode_us, refresh_us, flush_us);",r'''if (pkx_trace && pkx_draws && pkx_sid && !_error) {
        unsigned sec=(unsigned)(rw_ticks_us(mach_absolute_time())/1000000);
        pkx_frames++;
        pkx_work+=pkx_draws;
        pkx_encode_us+=encode_us;
        pkx_flush_us+=flush_us;
        if (encode_us+flush_us>16667) pkx_long++;
        if (sec>=pkx_last+48) {
            pkx_last=sec;
            int fd=open("/dev/console",O_WRONLY|O_NOCTTY);
            if (fd>=0) {
                char line[172];
                int n=snprintf(line,sizeof(line),
                    "PKX-FX t=%u n=%u d=%u e=%u f=%u l=%u p=%u,%u,%u,%u,%u,%u,%u\n",
                    sec,pkx_frames,pkx_work,(unsigned)(pkx_encode_us/pkx_frames),
                    (unsigned)(pkx_flush_us/pkx_frames),pkx_long,pkx_passes[1],pkx_passes[2],
                    pkx_passes[3],pkx_passes[4],pkx_passes[5],pkx_passes[6],pkx_passes[7]);
                if (n>0 && n<(int)sizeof(line)) write(fd,line,(size_t)n);
                close(fd);
            }
            pkx_encode_us=pkx_flush_us=pkx_frames=pkx_work=pkx_long=0;
            memset(pkx_passes,0,sizeof(pkx_passes));
        }
    }
    rw_timing_commit(commit_count, encode_us, refresh_us, flush_us);''')
    p.write_text(text)


if __name__=="__main__":
    inject(Path(sys.argv[1]))
