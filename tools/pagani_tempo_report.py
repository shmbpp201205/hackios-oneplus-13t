"""Compare user-observed time ranges using only saved, per-boot counters."""
from collections import Counter,defaultdict
from itertools import pairwise,groupby
from pathlib import Path
from statistics import median
import sys
import pagani_frames_report as motion
import pagani_latency_report as latency
from pagani_stride_report import events,launch_report


def metal_windows(decoded,lo,hi):
    """Sum only adjacent complete samples within each process and time range.

    pkx_mtl_sample resets on a change of floor(uptime / 10 s), also when
    quiet. Without the preceding timestamp we cannot infer a start time.
    """
    series=defaultdict(dict)
    for _,line in decoded:
        if not line.startswith('PKX-MTL '): continue
        _,kind,token,end,*v=line.split()
        record=series[int(token)].setdefault(int(end),{})
        if kind in record: raise ValueError('duplicate Metal event')
        record[kind]=tuple(map(int,v))
    required={'span','work','pool'}
    for token,records in sorted(series.items()):
        name={1:'backboardd',2:'iconservicesagent'}[token&3]
        windows=[]
        for a,b in pairwise(sorted(records)):
            if not (lo<=a<b<=hi and b//10000==a//10000+1): continue
            if not all(required<=records[t].keys() for t in (a,b)): continue
            if any(0xffffffff in row for row in records[b].values()): continue
            windows.append((a,b))
        if not windows: continue
        def totals(key):
            return [sum(col) for col in zip(*(records[b][key] for a,b in windows if key in records[b]))]
        commits,encode,refresh,flush=totals('span')
        front,fence,create,draw=totals('work')
        share=f'{100*(refresh+draw)/encode:.2f}%' if encode else 'n/a'
        yield f'  Metal {name} {token>>2} complete ms {windows}, commits {commits}'
        yield (f'    encode {encode} us incl. entry {front}, refresh {refresh}, draw {draw}, '
               f'refresh + draw / encode {share}')
        yield f'    flush {flush} us, completion wait {fence} us, direct create {create} us (can overlap)'
        yield f'    uploads, reused, selected compute, full compute {totals("pool")}'
        builds=totals('build')
        if builds:
            yield f'    recorded render, compute, stitched builds, stitched hits {builds}'
        for kind,label in [('read','duplicate KiB avoided, single split KiB, short reads, input KiB'),
                           ('state','blend calls, avoided, vertex calls, avoided'),
                           ('seed','fused copies, KiB, initial stamps, first hits'),
                           ('late','commits over 8333 us, their refresh us, draw us, commit mutex us')]:
            kept=sum(kind in records[b] for _,b in windows)
            if kept:
                yield f'    {label} {totals(kind)} ({kept}/{len(windows)} records)'


def frame_groups(active,idx):
    """Keep the original predecessor across the 25 ms grouping boundary."""
    for label,slow in [('>=25ms',True),('<25ms',False)]:
        group=[r for r in active if (r.done-r.prev>=25000)==slow]
        if not group: continue
        before=median(motion.phases(r)[0] for r in group)
        waits=[r.fence_us for r in group if r.flags&motion.DETAIL]
        first=Counter(motion.first_window(idx.get(r.prev),r) for r in group)
        late=sum(motion.submission_window(idx.get(r.prev),r)=='not_entered' for r in group)
        yield (f'  {label} n {len(group)}, median pre-present tail {before} us, '
               f'completion wait {median(waits) if waits else "n/a"} us (n {len(waits)}), '
               f'first miss before present {first["before_present"]}, '
               f'during completion {first["completion_wait"]}, before target submit {late} (can overlap)')


def interval(rows,frames,lo,hi):
    if not rows[0][0]<=lo<hi<=rows[-1][0]:
        raise ValueError('outside the recorded boot')
    x,y=[min(rows,key=lambda r:abs(r[0]-t)) for t in (lo,hi)]
    d=[b-a for a,b in zip(x,y)]
    total=sum(d[3:7])
    if total<=0 or x==y or max(abs(x[0]-lo),abs(y[0]-hi))>500:
        raise ValueError('insufficient nearby counters')
    yield f'{x[0]}..{y[0]} ms busy {100*(1-d[5]/total):.2f}% direct {d[15]}'
    for name,i in [('Preferences',37),('iconservicesagent',41)]:
        yield f'  {name} read/pagein calls, system us, Data us, >=8ms {d[i:i+4]}'
    for name,i in [('SpringBoard',45),('Preferences',49),('backboardd',53),
                   ('iconservicesagent',57),('posters',61)]:
        yield f'  {name} submits, submit incl. queue us, queue us, timed fence us {d[i:i+4]}'
    # Filter whole recorded intervals. Keep counters and movement durations
    # separate, since the counters also cover pauses between gestures.
    active=[r for r in frames if r.prev>=lo*1000 and r.done<=hi*1000]
    if not active:
        yield '  no motion records'
        return
    idx={r.done:r for r in frames}
    s=motion.metrics(active)
    yield '  motion '+str({k:s[k] for k in ('n','us','new','fps','p95','over_25','gpu','queue','span','dsi')})
    # Compare like phases across trials even if the mix of swipes and
    # release animations in the selected time ranges is different.
    for phase,flag in [('drag',motion.DRAG),('release',0)]:
        selected=[r for r in active if (r.flags&motion.DRAG)==flag]
        if selected:
            part=motion.metrics(selected)
            yield f'    {phase} '+str({k:part[k] for k in ('n','us','new','fps','p95','over_25')})
    valid=[r for r in active if r.flags&motion.TRANSFER]
    if valid:
        yield '  DSI %.2f Hz'%(sum(r.transfers for r in valid)*1e6/sum(r.done-r.prev for r in valid))
    for probe in (motion.first_window,motion.submission_window):
        counts=Counter(probe(idx.get(r.prev),r) for r in active)
        counts.pop(None,None)
        yield f'  {probe.__name__} {dict(counts)}'
    yield from frame_groups(active,idx)
    for n in range(1,5):
        group=[r for r in active if r.prev in idx and
               (r.fence-idx[r.prev].fence)&0xffffffff==n and
               not r.flags&(motion.STALE|motion.CHANGED|motion.OLD_PREV) and r.ticks and r.span_ticks]
        if group:
            g=motion.metrics(group)
            yield f"  fence delta {n} n {g['n']} fps {g['fps']} final us {g['gpu'][1]} span us {g['span'][1]}"


def startup(rows):
    # The first CSV row posts one ping. A later zero pending field without
    # a measured delay is ambiguous. Never infer an acknowledgement from it.
    start=rows[0][0]
    pending=start
    for r in rows[1:]:
        if r[7] and not r[8] and start+r[7]<=r[0]:
            yield f'  first SpringBoard ping {start} ms, acknowledged {start+r[7]} ms, delay {r[7]} ms'
            break
        if r[7] or r[0]-r[8]!=start:
            yield f'  first SpringBoard ping {start} ms, timing uncertain after {pending} ms'
            break
        pending=r[0]
    else:
        yield f'  first SpringBoard ping {start} ms, unacknowledged through {pending} ms ({pending-start} ms)'
    for hint,group in groupby(rows,key=lambda r:r[94]):
        batch=list(group)
        if hint!=255 and len(batch)>=8:
            yield (f'  SpringBoard main hint {hint} in {len(batch)} consecutive samples '
                   f'{batch[0][0]}..{batch[-1][0]} ms')


def report(path,ranges):
    if path.name not in ('dual-pulse','dual-tempo','dual-glide','dual-dawn'): raise ValueError('expected pulse, tempo, glide or dawn')
    stage=path.name[5:]
    data=events((path/(stage+'events.bin')).read_bytes(),pulse=stage=='pulse',tempo=stage=='tempo',
                glide=stage=='glide',dawn=stage=='dawn')
    rows=[r for r in latency.parse((path/'samples.csv').read_bytes()) if r[1] and r[2]]
    source=path/'motion.bin'
    frames=motion.parse(source.read_bytes()) if source.exists() else []
    if not rows or len(rows[0])!=95: raise ValueError('missing trial counters')
    yield f'{stage} valid rows {len(rows)} events {len(data)} motion {len(frames)}'
    if not frames: yield '  no motion file, frame rate unavailable'
    yield from startup(rows)
    for lo,hi in ranges:
        yield from interval(rows,frames,lo,hi)
        if stage in ('tempo','glide','dawn'): yield from metal_windows(data,lo,hi)
    yield from launch_report(data)


if __name__=='__main__':
    args=list(map(int,sys.argv[2:]))
    if not args or len(args)%2: raise SystemExit('expected folder and pairs of start_ms end_ms')
    print(*report(Path(sys.argv[1]),zip(args[::2],args[1::2])),sep='\n')
