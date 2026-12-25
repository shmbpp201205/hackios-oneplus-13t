"""Read numeric events independently of the post-reset EFI log."""
import struct
import json
from pathlib import Path

ROW=struct.Struct('<8I')
CLIENTS=('SpringBoard','Preferences','PosterBoard','CollectionsPoster','MercuryPosterExtension')
WALL_CLIENTS=(*CLIENTS,'AegirPoster','WeatherPoster')
MODULES=tuple(json.loads(s.rstrip(',')) for s in
              Path(__file__).with_name('pagani_pulse_modules.inc').read_text().splitlines())
TEMPO_MODULES=MODULES+tuple(json.loads(s.rstrip(',')) for s in
              Path(__file__).with_name('pagani_tempo_modules.inc').read_text().splitlines())
TYPES=(
    ('ART load',2),('ART active',3),('ART pulse',2),('ART cost',6),
    ('GAL beat',5),('GAL slow',5),('ART early',1),('ART warm',6),
    ('WALL format',2),('WALL used',2),('ART launch',5),('GAL done',4),
    ('GAL stop',6),('WALL sid',6),('WALL lane',6),('GAL wait',6),('WALL pipe',4),('GAL site',6),
    ('MTL span',6),('MTL work',6),('MTL pool',6),('MTL build',6),
    ('MTL read',6),('MTL state',6),('MTL seed',6),('MTL late',6),
    ('WALL png',5))


def events(data, *, signal=False,pulse=False,tempo=False,glide=False,dawn=False):
    glide=glide or dawn
    tempo=tempo or glide
    limit=448 if tempo else 320 if signal or pulse else 192
    pulse=pulse or tempo
    if not 0<len(data)<=limit*ROW.size or len(data)%ROW.size:
        raise ValueError('invalid event file')
    result=[]
    for record in ROW.iter_unpack(data):
        kind,*fields,stamp=record
        if not 1<=kind<=len(TYPES) or not 0<stamp<360000:
            raise ValueError('invalid event header')
        key,n=TYPES[kind-1]
        if any(fields[n:]): raise ValueError('event padding')
        fields=fields[:n]
        if kind==8:
            text='%d %d/%d bytes=%d start=%d ms=%d'%tuple(fields)
        elif kind in (9,10):
            if fields[0]>=len(WALL_CLIENTS if pulse else CLIENTS) or fields[1]>3:
                raise ValueError('invalid snapshot client')
            text=f'{WALL_CLIENTS[fields[0]]} v={fields[1]}'
        elif kind==13:
            who,pid,sig,namespace,lo,hi=fields
            if not 1<=who<=6 or not pid or sig>127: raise ValueError('invalid process exit')
            client=WALL_CLIENTS[who]
            text=f'{client} {pid} {sig} {namespace} {hi<<32|lo:#x}'
        elif kind==15:
            pid,ms,entered,submitted,calls,wait=fields
            if not pid or not 0<ms<=360000 or not entered or wait>>30:
                raise ValueError('invalid Metal sample')
            text=' '.join(map(str,[pid,ms,entered,submitted,calls,wait&1023,wait>>10&1023,wait>>20]))
        else:
            if kind in (12,16,18) and not fields[0]:
                if not dawn or not fields[1] or not 45000<=fields[2]<=90000:
                    raise ValueError('unexpected SpringBoard probe')
            if kind==14 and not fields[0]: raise ValueError('invalid surface client')
            if kind==16:
                app,pid,start,hint,flags,ago=fields
                if not (app<=4 and pid and 0<start<=285000 and hint<255 and flags<128 and ago<=360000):
                    raise ValueError('invalid wait detail')
            if kind==17 and not fields[0]: raise ValueError('invalid pipeline client')
            if kind==18:
                app,pid,start,*words=fields
                ids=struct.pack('<3I',*words).rstrip(b'\0')
                modules=TEMPO_MODULES if tempo else MODULES
                if not (pulse and app<=4 and pid and 0<start<=285000 and ids
                        and all(1<=i<=len(modules) for i in ids)):
                    raise ValueError('invalid module sample')
            if kind==27:
                pid,variant,start,end,ok=fields
                if not (dawn and pid and variant<=3 and 0<start<=90000 and ok<=1 and
                        ((not end and not ok) or start<=end<=285000)):
                    raise ValueError('invalid startup snapshot')
            elif kind>=19:
                if kind>=23 and not glide: raise ValueError('unexpected glide event')
                token,end,a,b,_,_=fields
                if not (tempo and token>>2 and (token&3) in (1,2) and 0<end<=285000):
                    raise ValueError('invalid Metal window')
                if kind==21 and b>a: raise ValueError('invalid Metal reuse count')
            if kind==11:
                pid,start,elapsed,ready,run=fields
                if not pid or not 0<start<360000 or not 0<elapsed<=300000000 or max(ready,run)>300000000:
                    raise ValueError('invalid launch clocks')
            if kind==12:
                app,pid,start,end=fields
                if app>=len(CLIENTS) or not pid or not 0<start<=end-750 or end>285000:
                    raise ValueError('invalid callback timing')
            text=' '.join(map(str,fields))
        result.append((stamp,'PKX-'+key+' '+text))
    return result


def launch_report(decoded):
    for _,line in decoded:
        if line.startswith('PKX-WALL png '):
            pid,variant,start,end,ok=map(int,line.split()[2:])
            thread='main' if variant&2 else 'worker'
            method='sized' if variant&1 else 'default'
            state=f'returned at {end} ms, elapsed {end-start} ms, nonnil {ok}' if end else 'entered'
            yield f'SpringBoard {pid} {thread} {method} snapshot format at {start} ms, {state}'
        if line.startswith('PKX-GAL site '):
            app,pid,start,*words=map(int,line.split()[2:])
            ids=struct.pack('<3I',*words).rstrip(b'\0')
            modules=' / '.join(TEMPO_MODULES[i-1] for i in ids)
            yield f'{CLIENTS[app]} {pid} posted {start} ms, sampled modules (inner first) {modules}'
        if line.startswith('PKX-MTL '):
            _,kind,*values=line.split()
            token,end,a,b,c,d=map(int,values)
            name={1:'backboardd',2:'iconservicesagent'}[token&3]
            label=f'{name} {token>>2} Metal through {end} ms'
            if kind=='span':
                yield (f'{label}, commits {a}, encode incl. refresh {b} us, '
                       f'refresh {c} us, flush incl. writeback {d} us')
            elif kind=='work':
                yield (f'{label}, entry to marking {a} us, fence {b} us, '
                       f'pipeline create {c} us, render_draw {d} us')
            elif kind=='pool':
                yield (f'{label}, inline uploads {a}, reused {b}, '
                       f'compute commits selected {c}, full {d}')
            elif kind=='build':
                yield (f'{label}, create calls render {a}, compute {b}, '
                       f'stitched {c}, stitched cache hits {d}')
            elif kind=='read':
                yield (f'{label}, duplicate KiB avoided {a}, single split KiB {b}, '
                       f'one-shot reads {c}, batch input KiB {d}')
            elif kind=='state':
                yield (f'{label}, blend calls {a}, elided {b}, vertex calls {c}, elided {d}')
            elif kind=='seed':
                yield (f'{label}, fused copies {a}, KiB {b}, initial stamps {c}, first hits {d}')
            elif kind=='late':
                yield (f'{label}, commits over 8333 us {a}, of those refresh {b} us, '
                       f'draw {c} us, commit mutex wait {d} us')
        if line.startswith('PKX-ART launch '):
            pid,start,elapsed,ready,run=map(int,line.split()[2:])
            if run<=ready<=elapsed:
                yield (f'Preferences {pid} from {start} ms, elapsed {elapsed} us, '
                       f'running {run} us, runnable off CPU {ready-run} us, '
                       f'not runnable {elapsed-ready} us')
            else:
                yield f'Preferences {pid} inconsistent clock snapshot, no breakdown'
        if line.startswith('PKX-GAL done '):
            app,pid,start,end=map(int,line.split()[2:])
            yield f'{CLIENTS[app]} {pid} callback {start}-{end} ms, delay {end-start} ms'
        if line.startswith('PKX-WALL lane '):
            pid,ms,entered,submitted,calls,event,lock,cpu=map(int,line.split()[2:])
            yield (f'Metal {pid} at {ms} ms, entered {entered}, submitted {submitted}, '
                   f'event calls {calls}, waiting on event/submit lock/completion {event}/{lock}/{cpu}')
        if line.startswith('PKX-WALL sid '):
            pid,peak,spill,waits,expired,longest=map(int,line.split()[2:])
            yield (f'IOSurface {pid} peak exact entries per commit {peak}, bucket spills {spill}, '
                   f'CPU waits {waits}, timed wait errors {expired}, longest {longest} us')
        if line.startswith('PKX-GAL wait '):
            app,pid,start,hint,flags,ago=map(int,line.split()[2:])
            modes=('waiting','suspended','runnable','task stopped','sync receive','receive timeout','send')
            state=', '.join(s for bit,s in enumerate(modes) if flags&(1<<bit))
            yield f'{CLIENTS[app]} {pid} posted {start} ms, hint {hint}, {state}, last switch out {ago} ms ago'
        if line.startswith('PKX-WALL pipe '):
            pid,sent,done,inline=map(int,line.split()[2:])
            yield f'Metal {pid} callback pipelines queued {sent}, built or returned error {done}, inline {inline}'


def callback_report(decoded):
    """Group delayed main-queue probes by process and post time, including restarts.

    Only a matching acknowledgement measures the full delay. An exit is a
    separate observation, and a missing acknowledgement may reflect log limits.
    """
    pending={}
    acks={}
    exits={}
    for stamp,line in decoded:
        if line.startswith('PKX-GAL wait '):
            app,pid,start,hint,flags,ago=map(int,line.split()[2:])
            if stamp<start:
                continue
            state=f'hint {hint}'
            if flags&1:
                if hint==2:
                    state='sync port receive' if flags&16 else 'port receive'
                elif hint==10:
                    state='user lock'
            if flags&10:
                state+=' (suspended or stopped)'
            pending.setdefault((CLIENTS[app],pid,start),[]).append((stamp,state))
        elif line.startswith('PKX-GAL done '):
            app,pid,start,end=map(int,line.split()[2:])
            acks[CLIENTS[app],pid,start]=end
        elif line.startswith('PKX-GAL stop '):
            name,pid,sig,ns,code=line.split()[2:]
            exits.setdefault((name,int(pid)),[]).append((stamp,sig,ns,code))
    for key,probes in pending.items():
        name,pid,start=key
        last=max(t for t,_ in probes)
        summary=f'{name} {pid} posted {start} ms, {len(probes)} probes through +{last-start} ms'
        states=dict.fromkeys(state for _,state in probes)
        summary+=', observed '+', '.join(states)
        if key in acks:
            yield f'{summary}, acknowledged at +{acks[key]-start} ms'
            continue
        summary+=', acknowledgement absent'
        exit_info=next((e for e in exits.get((name,pid),[]) if e[0]>=last),None)
        if exit_info:
            at,sig,ns,code=exit_info
            summary+=f', exit at {at} ms, signal {sig} namespace {ns} code {code}'
        yield summary
