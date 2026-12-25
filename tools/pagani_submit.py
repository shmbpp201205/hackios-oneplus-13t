"""Bounded Metal measurements for the 24B119 animation windows.

Count unique resources in the existing serial commit, keeping every
ownership check. Direct-mapped hit caches can alternate two keys at the
same index until 256 slots fill, forcing a full texture refresh.
"""
from pathlib import Path
from pagani_mirror import patch
import sys


def instrument(src, unique=False):
    file=src/"annibalemetal_commandbuffer_submit.inc"
    body=file.read_text()
    begin=body.index("            struct timespec ts;",body.index("pkx_index=__atomic_add_fetch"))
    end=body.index("        if (pkx_sample &&",begin)
    assert "pkx_seen_glass" in body[begin:end] and "pkx_index<=2" in body[begin:end]
    # Callers and the kernel use the same monotonic clock. Record at most
    # six draws in the fixed journal, including one during the last pull.
    patch(file,[
        ("static unsigned pkx_next,pkx_seen_glass;","static unsigned pkx_next;"),
        (body[begin:end],r'''            static const unsigned capture[4]={113000,146000,189000,270400};
            uint64_t ms=rw_ticks_us(mach_absolute_time())/1000;
            pkx_sample=pkx_index<=2;
            if (pkx_next<4 && ms>=capture[pkx_next]) {
                ++pkx_next;
                pkx_sample=true;
            }
        }
'''),
        ("    static uint64_t pkx_stats[22];",'''    static uint64_t pkx_stats[22];
    const uint64_t pkx_full_at_entry=pkx_stats[1];
    const uint64_t pkx_size_at_entry=pkx_stats[14];'''),
        ("        pkx_frames++;",r'''        pkx_frames++;
        if (sec>=270 && sec<297) {
            static uint64_t count,draws,encode,loop_us,refresh_cost,submit,bytes,full,top,pre;
            static unsigned overflow,locks,sent;
            if (!sent && sec<283) {
                ++count;
                draws+=pkx_draws;
                encode+=encode_us;
                loop_us+=rw_ticks_us(pkx_encoded-pkx_loop);
                refresh_cost+=refresh_us;
                submit+=flush_us;
                full+=pkx_stats[1]-pkx_full_at_entry;
                bytes+=pkx_stats[14]-pkx_size_at_entry;
                overflow+=pkx_nt>=256 || pkx_nb>=256;
                if (rw_ticks_us(pkx_enter-started)>2000) locks++;
                if (encode_us+flush_us>top) {
                    top=encode_us+flush_us;
                    pre=refresh_us;
                }
            } else if (!sent && count) {
                sent=1;
                char line[148];
                int n=snprintf(line,sizeof(line),
                    "PKX-FX cc n=%u d=%u e=%u r=%u l=%u f=%u kb=%u all=%u big=%u lk=%u max=%u sync=%u\n",
                    (unsigned)count,(unsigned)(draws/count),(unsigned)(encode/count),(unsigned)(refresh_cost/count),
                    (unsigned)(loop_us/count),(unsigned)(submit/count),(unsigned)(bytes/1024/count),
                    (unsigned)full,overflow,locks,(unsigned)top,(unsigned)pre);
                if (n>0 && n<(int)sizeof(line)) {
                    int fdw=open("/dev/console",O_WRONLY|O_NOCTTY);
                    if (fdw>=0) { (void)write(fdw,line,n); close(fdw); }
                }
            }
        }'''),
        # Keep all event/error hooks. Suppress just the periodic API dump
        # when it has no errors so the late sample has reserved capacity.
        ("                pkx_note_events(sec);",'''                unsigned errors=0;
                for (unsigned p=0;p<4;p++) errors|=__atomic_load_n(pkx_events+p,__ATOMIC_RELAXED);
                if (errors) pkx_note_events(sec);''')])
    if unique:
        from pagani_unique import apply
        apply(file)


if __name__=="__main__":
    instrument(Path(sys.argv[1]),"--unique" in sys.argv)
