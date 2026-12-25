"""Motion intervals from the temporary dual-frames build, independent of pstore."""
from collections import Counter, namedtuple
from itertools import groupby
from pathlib import Path
from statistics import fmean
import struct


Frame=namedtuple('Frame', '''
    gesture flags prev entry start wait_start ready shown done
    lock_us fence_us cache_us submit_start submitted vote_mhz
    prior fence ticks span_ticks transfers vsync late poll_us copy_end queue_plus_one''')
ROW=struct.Struct('<25I')
LIMIT=6144
DRAG,DETAIL,WINDOW,BUSY_START,BUSY_END,TRANSFER,WRITE,CHANGED,CACHE,STALE,OLD_PREV=(
    1,2,4,8,16,32,64,128,256,512,1024)


def parse(data):
    if not data or len(data)>LIMIT*ROW.size or len(data)%ROW.size:
        raise ValueError('invalid motion file size')
    result=[]
    for record in ROW.iter_unpack(data):
        r=Frame(*record)
        if not (r.gesture and r.fence and r.prior and r.flags<2048 and
                0<r.prev<r.done<=360000000 and r.prev<=r.start and
                0<r.entry<=r.start<=r.wait_start<=r.ready<=r.shown<=r.copy_end<=r.done and
                0<r.submit_start<=r.submitted<=r.ready and
                r.lock_us+r.fence_us+r.cache_us<=r.ready-r.wait_start and
                r.ticks<=192000000 and r.queue_plus_one<=192000000):
            raise ValueError(f'invalid timing in row {len(result)}')
        if result and (r.prev<result[-1].done or r.gesture<result[-1].gesture):
            raise ValueError('overlapping samples or gesture reversal')
        if ((r.transfers and not r.flags&TRANSFER) or
            (r.flags&TRANSFER and not r.flags&WINDOW) or
            ((r.cache_us or r.fence_us or r.lock_us) and not r.flags&DETAIL) or
            (r.queue_plus_one and not r.ticks) or
            (r.span_ticks and not (0<r.ticks<=r.span_ticks and 1<=r.fence-r.prior<=32))):
            raise ValueError('invalid measurement coverage')
        result.append(r)
    return result


def phases(r):
    # The compositor may enter present() before the preceding copy finishes.
    # Attribute only the non-overlapping tail to the current frame interval.
    split=max(r.entry,r.prev)
    return (split-r.prev,r.start-split,r.wait_start-r.start,r.ready-r.wait_start,
            r.shown-r.ready,r.copy_end-r.shown,r.done-r.copy_end)


def _window_time(prev,r):
    """Estimate which stage covered the first intervening DSI copy opportunity.

    The two observed window admissions bracket the missing one. Only use
    adjacent samples with agreeing counters and cadence. The admission band
    is at most 64/2750 of a cycle. Reject close calls within +/-350 us,
    allowing for both phase uncertainty and timestamp placement.
    """
    if not r.flags&TRANSFER or r.transfers<2:
        return None
    if (prev is None or prev.done!=r.prev or prev.fence!=r.prior or
        prev.gesture!=r.gesture or not prev.flags&WINDOW or
        (prev.flags|r.flags)&(STALE|CHANGED|BUSY_START|BUSY_END) or r.flags&OLD_PREV):
        return 'unpaired_or_unstable'
    span=r.shown-prev.shown
    if r.transfers>32 or abs(span-8307*r.transfers)>500:
        return 'counter_mismatch'
    return prev.shown+span/r.transfers


def first_window(prev,r):
    due=_window_time(prev,r)
    if not isinstance(due,float):
        return due
    if due-350<r.prev:
        return 'previous_copy'
    if r.ready<=due-350:
        return 'already_ready'
    if r.ready<due+350:
        return 'near_ready_boundary'
    if r.entry>=due+350:
        return 'before_present'
    if r.entry>due-350:
        return 'near_present_boundary'
    if r.start>=due+350:
        return 'before_show'
    if r.wait_start>=due+350 and r.start<=due-350:
        return 'setup'
    if r.wait_start>due-350 or not r.flags&DETAIL:
        return 'other_preparation'
    locked=r.wait_start+r.lock_us
    completed=locked+r.fence_us
    if locked>=due+350:
        return 'initial_lock'
    if locked<=due-350 and completed>=due+350:
        return 'completion_wait'
    if completed<=due-350:
        return 'after_completion'
    return 'near_wait_boundary'


def submission_window(prev,r):
    """Locate the final target's kernel submit call relative to the first missed window."""
    due=_window_time(prev,r)
    if not isinstance(due,float):
        return due
    if not r.flags&WRITE or r.fence==r.prior:
        return 'unknown_target'
    if r.submit_start>=due+350:
        return 'not_entered'
    if r.submitted<=due-350:
        return 'submit_stamp_before'
    if r.submit_start<=due-350 and r.submitted>=due+350:
        return 'in_submit'
    return 'near_boundary'


def longest_run(rows):
    """Longest same-gesture sequence of fresh copies, one DSI transfer per interval."""
    # Use the original sample order. Filtering out misses before grouping
    # can make two short runs look like sustained high refresh.
    best=[]
    current=[]
    for r in rows:
        if (not r.flags&TRANSFER or r.transfers!=1 or r.fence==r.prior or
            r.flags&(STALE|CHANGED|OLD_PREV|BUSY_START|BUSY_END) or
            abs(r.done-r.prev-8307)>1300):
            current=[]
            continue
        if current:
            prev=current[-1]
            if (prev.gesture!=r.gesture or prev.done!=r.prev or prev.fence!=r.prior or
                (prev.flags^r.flags)&DRAG or abs(r.shown-prev.shown-8307)>500):
                current=[]
        current.append(r)
        if len(current)>len(best):
            best=current
    return best


def metrics(rows):
    n=len(rows)
    gaps=sorted(r.done-r.prev for r in rows)
    if not n:
        raise ValueError('empty interval')
    # A stale frame consumes time even if it contributes nothing to throughput.
    fresh=[r for r in rows if not r.flags&(STALE|CHANGED)]
    hw=[r.ticks for r in fresh if r.ticks]
    queued=[r.queue_plus_one-1 for r in fresh if r.queue_plus_one]
    spans=[r.span_ticks for r in fresh if r.span_ticks and not r.flags&OLD_PREV]
    transport=[r.transfers for r in rows if r.flags&TRANSFER]
    waits=[r for r in rows if r.flags&DETAIL]
    def timing(ticks):
        return (len(ticks),round(fmean(ticks)/19.2,1) if ticks else None,
                sum(t>160000 for t in ticks))
    return dict(n=n,us=sum(gaps),new=len(fresh),fps=round(len(fresh)*1e6/sum(gaps),2),
                p50=gaps[(n-1)//2],p95=gaps[(95*n-1)//100],peak=gaps[-1],
                over_12_5=sum(t>=12500 for t in gaps),over_25=sum(t>=25000 for t in gaps),
                parts=[round(fmean(seq),1) for seq in zip(*(phases(r) for r in rows))],
                detail=len(waits),wait_us=([round(fmean(attr),1) for attr in zip(*(
                    (r.lock_us,r.fence_us,r.cache_us) for r in waits))] if waits else None),
                gpu=timing(hw),queue=timing(queued),span=timing(spans),
                stale=sum(bool(r.flags&STALE) for r in rows),
                changed=sum(bool(r.flags&CHANGED) for r in rows),
                write_flag=sum(bool(r.flags&WRITE) for r in fresh),
                poll_30ms=sum(r.poll_us>=30000 for r in rows),
                busy=sum(bool(r.flags&(BUSY_START|BUSY_END)) for r in rows),
                dsi=(len(transport),sum(transport),sum(t>=2 for t in transport)),
                notify=(sum(r.vsync for r in rows),sum(r.late for r in rows)),
                votes=dict(sorted(Counter(r.vote_mhz for r in rows).items())))


def report(rows,events=()):
    previous={r.done:r for r in rows}
    load=next((int(line.split()[-1])*1000 for _,line in events
               if line.startswith('PKX-ART load ')),None)
    poster=next((ms*1000 for ms,line in events
                 if load and ms*1000>load and line.startswith('PKX-WALL used PosterBoard ')),None)
    def window(r):
        if not load: return 'all'
        if r.done<load: return 'before Preferences load'
        if poster and r.prev>=poster: return 'after PosterBoard snapshot request'
        if r.prev<load or (poster and r.done>=poster): return 'boundary'
        return 'after Preferences load'
    yield f'{len(rows)}/{LIMIT} intervals. Labels indicate time windows, not the active app.'
    if len(rows)==LIMIT: yield 'Buffer full. Later interactions may be absent.'
    yield ('fps counts changed fences excluding detected reuse/source change over all sampled time. '
           'Percentiles describe completion intervals including reuse. No pixel equivalence test.')
    yield ('Microseconds. parts = before present call, remaining before show, setup, surface wait, '
           'sync window, copy path, tail. wait_us = initial lock, completion, cache.')
    yield ('GPU, hardware queue and full fence span = matched count, mean us, count >8.33 ms. '
           'These can overlap each other and wall time. Span can include other clients.')
    yield ('DSI = covered intervals, transfers, intervals with >=2 transfers. '
           'notify = all client send attempts, >1ms late. votes = post-copy MHz requests.')
    yield ('First intervening copy window is estimated only when >=2 transfers elapsed. '
           'Counts describe timing overlap, not a cause or measured panel pixels.')
    yield ('Target submit stamps bracket the kernel submission, not GPU execution. '
           'Runs require a single transfer and completion intervals of 8307 +/-1300 us.')
    for label,group in groupby(rows,window):
        batch=list(group)
        for phase,flag in [('drag',DRAG),('release',0)]:
            selected=[r for r in batch if r.flags&DRAG==flag]
            if not selected: continue
            yield f'{label} / {phase} {metrics(selected)}'
            stages=Counter(first_window(previous.get(r.prev),r) for r in selected)
            stages.pop(None,None)
            if stages: yield f'  first intervening window {dict(stages)}'
            submits=Counter(submission_window(previous.get(r.prev),r) for r in selected)
            submits.pop(None,None)
            if submits: yield f'  target submission at that window {dict(submits)}'
            run=longest_run(selected)
            if run:
                m=metrics(run)
                yield (f"  longest single-transfer run #{run[0].gesture} "
                       f"{run[0].prev/1e6:.3f}-{run[-1].done/1e6:.3f}s "
                       f"new={len(run)} fps={m['fps']}")
            slow=[r for r in selected if r.done-r.prev>=12500]
            if slow: yield f'  intervals >=12.5ms {metrics(slow)}'
            for gesture,items in groupby(selected,lambda r:r.gesture):
                frames=list(items)
                m=metrics(frames)
                yield (f"  #{gesture} {frames[0].prev/1e6:.3f}-{frames[-1].done/1e6:.3f}s "
                       f"new={m['new']}/{m['n']} fps={m['fps']} p95={m['p95']} "
                       f"parts={m['parts']} gpu={m['gpu']} queue={m['queue']} dsi={m['dsi']}")


if __name__=='__main__':
    import sys
    from pagani_stride_report import events
    path=Path(sys.argv[1])
    markers=path.with_name((path.parent.name[5:] if path.parent.name in ('dual-signal','dual-flow','dual-pulse','dual-tempo','dual-glide','dual-dawn') else 'frames')+'events.bin')
    decoded=events(markers.read_bytes(),signal=path.parent.name=='dual-signal',
                   pulse=path.parent.name=='dual-pulse',tempo=path.parent.name=='dual-tempo',
                   glide=path.parent.name=='dual-glide',dawn=path.parent.name=='dual-dawn') if markers.exists() else ()
    print(*report(parse(path.read_bytes()),decoded),sep='\n')
