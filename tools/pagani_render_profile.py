"""Small counters in the 24B119 Metal adapter. Only the known render processes."""
from pathlib import Path
import sys


def inject(src):
    def edit(name,old,new):
        path=src/("annibalemetal_"+name+".inc")
        original=path.read_text()
        if original.count(old)!=1: raise ValueError((name,old[:70]))
        path.write_text(original.replace(old,new))

    edit("device","    if (!valid) { [self release]; return nil; }",r'''    if (!strcmp(getprogname(),"MercuryPosterExtension") ||
        !strcmp(getprogname(),"CollectionsPoster") || !strcmp(getprogname(),"WidgetRenderer")) {
        int fdw=open("/dev/console",O_WRONLY|O_NOCTTY);
        if (fdw>=0) {
            char text[95];
            int n=snprintf(text,sizeof(text),"PKX-WALL metal %.24s hw=%u pid=%d\n",getprogname(),(unsigned)valid,getpid());
            if (n>0 && n<(int)sizeof(text)) write(fdw,text,n);
            close(fdw);
        }
    }
    if (!valid) { [self release]; return nil; }''')
    # Times below are nested. A lock and a binding operation are not a GPU fence.
    # All updates take place inside the original per-process commit mutex.
    edit("commandbuffer","#define RW_DRAW_SLOW_US 50000ULL",r'''#define RW_DRAW_SLOW_US 50000ULL
static uint64_t pkx_rd_draw,pkx_rd_bind,pkx_rd_max;
static unsigned pkx_rd_n;''')
    edit("commandbuffer","uint64_t rd_draw_us = rw_ticks_us(rd_t2 - rd_t1);",r'''uint64_t rd_draw_us = rw_ticks_us(rd_t2 - rd_t1);
    pkx_rd_draw += rd_t2-rd_t1;
    pkx_rd_bind += rd_t1-rd_t0;
    if (rd_t2-rd_t1>pkx_rd_max) pkx_rd_max=rd_t2-rd_t1;
    pkx_rd_n++;''')
    edit("commandbuffer_submit","    unsigned pkx_effect=0;",r'''    unsigned pkx_effect=0;
    bool pkx_poster=pkx_prog && (!strcmp(pkx_prog,"MercuryPosterExtension") ||
                                  !strcmp(pkx_prog,"CollectionsPoster"));
    unsigned pkx_outputs=0,pkx_largest=0,pkx_ph=0;
    pkx_rd_draw=pkx_rd_bind=pkx_rd_max=pkx_rd_n=0;''')
    edit("commandbuffer_submit","if (pkx_trace && work->vertexCount && work->colorCount &&",r'''if (pkx_poster && work->vertexCount && work->colorCount && work->color[0]) {
                unsigned w=(unsigned)[work->color[0] width];
                if (w>pkx_largest) { pkx_largest=w; pkx_ph=(unsigned)[work->color[0] height]; }
                pkx_outputs++;
            }
            if (pkx_trace && work->vertexCount && work->colorCount &&''')
    edit("commandbuffer_submit","    rw_timing_commit(commit_count, encode_us, refresh_us, flush_us);",r'''    if (pkx_poster && pkx_outputs && !_error) {
        static unsigned reports;
        if (reports<2 || (reports==2 && pkx_largest>=1000)) {
            ++reports;
            int fdw=open("/dev/console",O_WRONLY|O_NOCTTY);
            if (fdw>=0) {
                char msg[126];
                int n=snprintf(msg,sizeof(msg),"PKX-WALL draw pid=%d c=%u n=%u wh=%u,%u us=%u\n",
                             getpid(),this_commit,pkx_outputs,pkx_largest,pkx_ph,(unsigned)encode_us);
                if (n>0 && n<(int)sizeof(msg)) write(fdw,msg,n);
                close(fdw);
            }
        }
    }
    rw_timing_commit(commit_count, encode_us, refresh_us, flush_us);''')
    edit("commandbuffer_submit","        pkx_work+=pkx_draws;",r'''        pkx_work+=pkx_draws;
        static uint64_t draws,binds,maxdraw;
        static unsigned works,prof_seq;
        works+=pkx_rd_n; draws+=pkx_rd_draw; binds+=pkx_rd_bind;
        if (pkx_rd_max>maxdraw) maxdraw=pkx_rd_max;''')
    edit("commandbuffer_submit","            pkx_encode_us=pkx_flush_us=pkx_frames=pkx_work=pkx_long=0;",r'''            if (sec>=100 && prof_seq<2) {
                int fdw=open("/dev/console",O_WRONLY|O_NOCTTY);
                if (fdw>=0) {
                    char msg[144];
                    int n=snprintf(msg,sizeof(msg),"PKX-WALL cost t=%u n=%u d=%u a=%u b=%u max=%u\n",sec,
                                   pkx_frames,works,(unsigned)(rw_ticks_us(draws)/pkx_frames),
                                   (unsigned)(rw_ticks_us(binds)/pkx_frames),(unsigned)rw_ticks_us(maxdraw));
                    if (n>0 && n<(int)sizeof(msg)) write(fdw,msg,n);
                    close(fdw);
                }
                prof_seq++;
            }
            works=0; draws=binds=maxdraw=0;
            pkx_encode_us=pkx_flush_us=pkx_frames=pkx_work=pkx_long=0;''')
    edit("commandbuffer",'!strcmp(getprogname(),"SpringBoard"))) {',
         '!strcmp(getprogname(),"SpringBoard") || !strcmp(getprogname(),"MercuryPosterExtension"))) {')


if __name__=="__main__":
    inject(Path(sys.argv[1]))
