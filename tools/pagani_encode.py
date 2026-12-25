"""Measure the real time spent around hardware draws on the 13T."""
from pathlib import Path
import sys


def update(directory):
    def change(old,new):
        nonlocal text
        assert text.count(old)==1, old
        text=text.replace(old,new)
    p=directory/'annibalemetal_device_caps.inc'
    text=p.read_text()
    anchor='- (id)fail:(NSError **)error with:(NSString *)reason\n{'
    change(anchor,anchor+r'''
    if (!strcmp(getprogname(),"MercuryPosterExtension") || !strcmp(getprogname(),"CollectionsPoster")) {
        static unsigned times;
        if (__atomic_fetch_add(&times,1,__ATOMIC_RELAXED)<2) {
            int fd=open("/dev/console",O_WRONLY|O_NOCTTY);
            if(fd>=0) {
                char line[144];
                const char *why=[reason UTF8String];
                int n=snprintf(line,sizeof(line),"PKX-WALL refuse pid=%d %.90s\n",getpid(),why ?: "unknown");
                if (n>0 && n<(int)sizeof(line)) {
                    for(int i=0;i<n-1;i++) if (line[i]<' ') line[i]=' ';
                    write(fd,line,n);
                }
                close(fd);
            }
        }
    }''')
    p.write_text(text)
    p=directory/'annibalemetal_commandbuffer_submit.inc'
    text=p.read_text()
    # Every mark uses a texture retained by this command buffer. Only coalesce
    # repeats of the same object in the same commit, never across commits.
    start=text.index("\tfor (AnnibaleMetalWork *mark in _work) {")
    end=text.index("\tpthread_once(&rw_watch_once",start)
    marks=text[start:end]
    assert marks.count("rw_surface_commit_mark(")==5
    text=text[:start]+r'''    uint64_t pkx_enter=mach_absolute_time();
    id pkx_seen[128]={nil};
#define PKX_STAMP(obj,seq) do { \
    id o=(obj); if (!o) break; \
    uintptr_t h=(uintptr_t)o; unsigned j=(unsigned)(((h>>4)^(h>>12))&127); \
    if (pkx_seen[j]!=o) { pkx_seen[j]=o; rw_surface_commit_mark(o,seq); } \
} while(0)
'''+marks.replace("rw_surface_commit_mark(","PKX_STAMP(")+r'''#undef PKX_STAMP
    uint64_t pkx_stamped=mach_absolute_time();
'''+text[end:]
    change('\trw_thumb_commit(_work, commit_count);',r'''    uint64_t pkx_loop=mach_absolute_time(), pkx_trace_ticks=0,pkx_copies=0;
    rw_thumb_commit(_work, commit_count);''')
    change('rw_work_time(RW_WORK_COPY, work_began);',
           'pkx_copies+=mach_absolute_time()-work_began;\n\t\t\trw_work_time(RW_WORK_COPY, work_began);')
    change('bool matched = rw_take_matched_draw(work, commit_count, work_index);',
           'bool matched = rw_matched_sync() && rw_take_matched_draw(work, commit_count, work_index);')
    change('if (pkx_trace && work->vertexCount && work->colorCount &&',
           'uint64_t pkx_check=mach_absolute_time();\n            if (pkx_trace && work->vertexCount && work->colorCount &&')
    change('rw_audit_render_work(work, commit_count, work_index);',
           'pkx_trace_ticks+=mach_absolute_time()-pkx_check;\n            rw_audit_render_work(work, commit_count, work_index);')
    # Use the same cached mach timebase as the rest of the driver.
    change('''\t\t\t\tstruct mach_timebase_info tb;
\t\t\t\tuint64_t draw_us;

\t\t\t\tmach_timebase_info(&tb);
\t\t\t\tdraw_us = (mach_absolute_time() - work_began) * tb.numer / tb.denom / 1000;''',
           '\t\t\t\tuint64_t draw_us = rw_ticks_us(mach_absolute_time()-work_began);')
    change('encode_us = rw_ticks_us(mach_absolute_time() - started);',
           'uint64_t pkx_encoded=mach_absolute_time();\n    encode_us = rw_ticks_us(pkx_encoded - started);')
    change('static uint64_t draws,binds,maxdraw;',r'''static uint64_t draws,binds,maxdraw;
        static uint64_t lock,stamp,refresh,loop,checks,copies;
        lock+=pkx_enter-started;
        stamp+=pkx_stamped-pkx_enter;
        refresh+=pkx_loop-pkx_stamped;
        loop+=pkx_encoded-pkx_loop;
        checks+=pkx_trace_ticks;
        copies+=pkx_copies;''')
    change('if (sec>=100 && prof_seq<2)', 'if (sec>=100 && prof_seq<1)')
    change('''"PKX-WALL cost t=%u n=%u d=%u a=%u b=%u max=%u\\n",sec,
                                   pkx_frames,works,(unsigned)(rw_ticks_us(draws)/pkx_frames),
                                   (unsigned)(rw_ticks_us(binds)/pkx_frames),(unsigned)rw_ticks_us(maxdraw)''',r'''"PKX-WALL cost t=%u n=%u a=%u b=%u lock=%u mark=%u ref=%u loop=%u log=%u copy=%u\n",
                    sec,pkx_frames,(unsigned)(rw_ticks_us(draws)/pkx_frames),(unsigned)(rw_ticks_us(binds)/pkx_frames),
                    (unsigned)(rw_ticks_us(lock)/pkx_frames),(unsigned)(rw_ticks_us(stamp)/pkx_frames),
                    (unsigned)(rw_ticks_us(refresh)/pkx_frames),(unsigned)(rw_ticks_us(loop)/pkx_frames),
                    (unsigned)(rw_ticks_us(checks)/pkx_frames),(unsigned)(rw_ticks_us(copies)/pkx_frames)''')
    change('works=0; draws=binds=maxdraw=0;', 'works=0; draws=binds=maxdraw=0;\n            lock=stamp=refresh=loop=checks=copies=0;')
    change('static unsigned works,prof_seq;', 'static unsigned prof_seq;')
    change('works+=pkx_rd_n; draws+=pkx_rd_draw;', 'draws+=pkx_rd_draw;')
    change('works=0; draws=binds=maxdraw=0;', 'draws=binds=maxdraw=0;')
    p.write_text(text)


if __name__=='__main__':
    update(Path(sys.argv[1]))
