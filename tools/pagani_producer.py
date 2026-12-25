"""Locate the producer of CoreAnimation's first blur input on the Home test."""
from pathlib import Path
import sys


def configure(src):
    p=src/'annibalemetal_commandbuffer_submit.inc'
    s=p.read_text()
    def change(a,b):
        nonlocal s
        assert s.count(a)==1,a
        s=s.replace(a,b)
    change('if (sec>=pkx_last+48) {','if (sec>=pkx_last+48 && sec<100) {')
    change('if (!(pkx_names & (1u<<kind))) {','if (0 && !(pkx_names & (1u<<kind))) {')
    a='static void rw_surface_commit_mark(id texture, unsigned commit);'
    change(a,a+r'''
static id pkx_storage(id obj)
{
    for (unsigned depth=0;obj && depth<5;depth++) {
        id parent=[obj parentTexture];
        if (!parent) break;
        obj=parent;
    }
    return obj;
}
static unsigned pkx_span(id tex)
{
    if (!tex || !mesa.texture_thumbnail) return 999999;
    uint8_t pixels[32*5*4]={0};
    if (mesa.texture_thumbnail([tex mesaTexture],32,5,pixels)) return 999999;
    unsigned lo=255,hi=0,alpha=0;
    for (unsigned i=0;i<32*5;i++) {
        unsigned l=(pixels[4*i]+2u*pixels[4*i+1]+pixels[4*i+2])>>2;
        if (l<lo) lo=l;
        if (l>hi) hi=l;
        alpha+=pixels[4*i+3];
    }
    return (hi-lo)*1000+alpha/160;
}
static void pkx_dependency(unsigned i, AnnibaleMetalWork *w,unsigned role,id src,id dst)
{
    int fd=open("/dev/console",O_WRONLY|O_NOCTTY);
    if (fd<0) return;
    const char *kind=w->render ? [[w->render fragmentFunctionName] UTF8String] :
        w->pipeline ? [[w->pipeline annibaleKernelName] UTF8String] : "blit";
    char name[20]={0};
    for (unsigned j=0;kind && j<sizeof(name)-1 && kind[j];++j) {
        char c=kind[j];
        if (!(c=='_' || (c>='0' && c<='9') || (c>='a' && c<='z') || (c>='A' && c<='Z'))) break;
        name[j]=c;
    }
    char msg[118];
    int n=snprintf(msg,sizeof(msg),"PKX-FX dep %u %s/%u r=%x c=%u %ux%u=%u %ux%u=%u\n",
        i,name,(unsigned)w->copyKind,role,w->colorCount,
        (unsigned)[src width],(unsigned)[src height],pkx_span(src),
        (unsigned)[dst width],(unsigned)[dst height],pkx_span(dst));
    if (n>0 && n<(int)sizeof(msg)) write(fd,msg,n);
    close(fd);
}
''')
    a='    rw_thumb_commit(_work, commit_count);'
    change(a,r'''    static unsigned pkx_traced;
    id pkx_target=nil;
    unsigned pkx_at=0,pkx_traces=0;
    if (pkx_trace && !pkx_traced) {
        uint64_t sec=rw_ticks_us(mach_absolute_time())/1000000;
        if (sec>=101 && sec<137) {
            for (AnnibaleMetalWork *probe in _work) {
                ++pkx_at;
                if (!probe->render || probe->textureCount<=3 || !probe->textures[3]) continue;
                id t=probe->textures[3];
                if ([t width]!=912 || [t height]!=212 ||
                    ![[probe->render fragmentFunctionName] hasPrefix:@"downsample"]) continue;
                pkx_target=pkx_storage(t);
                pkx_traced=1;
                break;
            }
        }
    }
'''+a)
    # Inspect the command after it executed, including blit work items which
    # skip the render arm. Keep the last few preceding operations and any
    # explicit dependency. Only min/max and mean alpha leave the process.
    a='work_index++;'
    change(a,a+r'''
        unsigned pkx_role=0;
        id pkx_src=nil,pkx_dst=nil;
        if (pkx_target && work_index<=pkx_at) {
            for (unsigned i=0;i<work->colorCount;i++) {
                if (pkx_storage(work->color[i])==pkx_target) pkx_role|=1u<<i;
                if (pkx_storage(work->resolve[i])==pkx_target) pkx_role|=256;
            }
            for (unsigned i=0;i<work->textureCount;i++) {
                if (pkx_storage(work->textures[i])==pkx_target) pkx_role|=512;
                if (!pkx_src) pkx_src=work->textures[i];
            }
            pkx_dst=work->colorCount ? work->color[0] : nil;
            if (work->copyKind==RW_COPY_TEXTURE) pkx_dst=work->textures[1];
            if (work_index+5>=pkx_at) pkx_role|=1024;
            if (work_index==pkx_at) { pkx_src=work->textures[3]; pkx_role|=2048; }
            else if (pkx_role && (pkx_role&255)) pkx_dst=pkx_target;
        }
#define PKX_DEP() do { if (pkx_role && (pkx_traces<8 || work_index==pkx_at)) { \
        ++pkx_traces; pkx_dependency(work_index,work,pkx_role,pkx_src,pkx_dst); } } while (0)''')
    for a in ('pkx_copies+=mach_absolute_time()-work_began;',
              'uint64_t pkx_check=mach_absolute_time();','rw_work_time(RW_WORK_COMPUTE, work_began);'):
        if a.startswith('rw_work_time') and a not in s:
            a='if (rc == 0 && has_ib && rw_sync_draws() && mesa.finish != NULL) {'
        change(a,'PKX_DEP();\n            '+a)
    change('rw_timing_commit(commit_count, encode_us, refresh_us, flush_us);',
           '\n#undef PKX_DEP\n    rw_timing_commit(commit_count, encode_us, refresh_us, flush_us);')
    p.write_text(s)


if __name__=='__main__':
    configure(Path(sys.argv[1]))
