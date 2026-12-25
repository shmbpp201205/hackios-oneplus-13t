"""Attribute first-open pauses without recording any Metal library data."""
from pathlib import Path
import sys
from pagani_mirror import patch


def instrument(src):
    header=Path(__file__).with_suffix(".h").read_text().replace("#pragma once","")
    # The bundle is per process. Only backboardd emits a summary. Do not
    # add I/O or synchronization to the function or pipeline lookup paths.
    code=header+r'''
static struct pkx_scope pkx_scope_stats;
static uint64_t pkx_scope_begin(void)
{
    const char *p=getprogname();
    return p && !strcmp(p,"backboardd") ? mach_absolute_time() : 0;
}
static void pkx_scope_done(unsigned kind,uint64_t begin)
{
    if (!begin) return;
    uint64_t end=mach_absolute_time();
    struct mach_timebase_info tb={0};
    if (mach_timebase_info(&tb) || !tb.denom || !tb.numer ||
        begin>end || end>UINT64_MAX/tb.numer) return;
    pkx_scope_add(&pkx_scope_stats,kind,begin*tb.numer/tb.denom/1000,
                  end*tb.numer/tb.denom/1000);
}
static void pkx_scope_report(void)
{
    int fd=open("/dev/console",O_WRONLY|O_NOCTTY);
    if (fd<0) return;
    for (unsigned i=0;i<3;i++) {
        struct pkx_scope_stat a=pkx_scope_get(&pkx_scope_stats,i,0);
        struct pkx_scope_stat b=pkx_scope_get(&pkx_scope_stats,i,1);
        struct pkx_scope_stat c=pkx_scope_get(&pkx_scope_stats,i,2);
        char line[156];
        int n=snprintf(line,sizeof line,
            "PKX-FX cpu i=%u s=%llu,%llu,%llu p=%llu,%llu,%llu f=%llu,%llu,%llu\n",i,
            a.count,a.total,a.peak,b.count,b.total,b.peak,c.count,c.total,c.peak);
        if (n>0 && n<(int)sizeof line) write(fd,line,(size_t)n);
    }
    close(fd);
}
'''
    first="static id\nrw_library_specialize(id library,"
    stitch=src/"annibalemetal_stitch.inc"
    # Keep the exact native call, error return and proxy/cache behavior.
    call='''\t\tfunction = descriptor != nil
\t\t    ? rw_library_function_with_descriptor(library, _cmd, descriptor, &why)
\t\t    : rw_library_function_with_constants(library, _cmd, name, values, &why);'''
    patch(stitch,[(first,code+first),
                  (call,"\t\tuint64_t pkx_call=pkx_scope_begin();\n"+call+
                   "\n\t\tpkx_scope_done(0,pkx_call);")])
    device=src/"annibalemetal_device.inc"
    start="\t\trender = mesa.render_create_linked != NULL"
    end="\t\tif (render != NULL) {\n\t\t\trw_pipe_keep(_mesa, key, render, &info);"
    patch(device,[(start,"\t\tuint64_t pkx_call=pkx_scope_begin();\n"+start),
                  (end,"\t\tpkx_scope_done(1,pkx_call);\n"+end)])
    file=src/"annibalemetal_commandbuffer_submit.inc"
    mark="        if (sec>=270 && sec<297) {"
    # The final control center image can be static from 283.6s to reset.
    # Drain statistics on the first frame after the last measurement
    # window. Never wait for another frame at 285s on a stationary screen.
    patch(file,[(mark,'''        if (sec>=270 && sec<284) pkx_scope_done(2,started);
        if (sec>=283 && sec<297) {
            static unsigned emitted;
            if (!__atomic_exchange_n(&emitted,1,__ATOMIC_RELAXED)) pkx_scope_report();
        }
'''+mark)])


if __name__=="__main__":
    instrument(Path(sys.argv[1]))
