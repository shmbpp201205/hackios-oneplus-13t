"""Offline checks for the isolated dual-glide trial and its saved logs."""
import json
from pathlib import Path
import subprocess
import tempfile

from pagani_driver_manifest import FILES,load
from pagani_flow import glide_driver
from pagani_graphics_report import preview_flow,resource_reads
from pagani_pulse_test import packed
from pagani_stride_report import ROW,events,launch_report
from pagani_stride_test import project,should_fail
from pagani_tempo_report import interval,motion,report
from pagani_tempo_test import native,transport,window_test


def reports(tmp):
    marker='PAGANI-TRIAL pkx-glide-128\n'
    sample='PKX-WALL flow 382 203876 70 65 4 1 2 3 40 25\n'
    row,=preview_flow(marker+sample)
    assert row['selected']==40 and row['full']==25
    assert not preview_flow(marker+'PAGANI-TRIAL pkx-tempo-128\n'+sample)
    warm='PKX-ART warm 1 75/75 bytes=8766845 start=34102 ms=235\n'
    assert resource_reads(marker+warm)['icons']['completed_ranges']==75

    # Glide still collects tempo records. Never fall back to a previous
    # trial's file when the current trial has no records.
    folder=tmp/'dual-glide'
    folder.mkdir()
    (folder/'tempoevents.bin').write_bytes(b'invalid')
    (folder/'glideevents.bin').write_bytes(b''.join(
        ROW.pack(kind,145,end,*values,end) for end in (30010,40020)
        for kind,values in [(19,(4,1200,800,230)),(20,(7,270,0,100)),(21,(0,0,3,1)),
                            (23,(10,90,8,100)),(24,(11,9,8,3)),(25,(5,32,2,1)),(26,(1,100,40,9))]))
    rows=[[ms,1,1,ms]+[0]*91 for ms in (30010,40020)]
    (folder/'samples.csv').write_text(''.join(','.join(map(str,r))+'\n' for r in rows))
    frame=motion.Frame(*([0]*len(motion.Frame._fields)))._replace(
        gesture=1,prev=31000000,entry=31000001,start=31000002,wait_start=31000003,
        ready=31000100,shown=31008000,copy_end=31008305,done=31008307,prior=1,fence=2,
        submit_start=30999900,submitted=31000000,transfers=1,flags=motion.WINDOW|motion.TRANSFER)
    (folder/'motion.bin').write_bytes(motion.ROW.pack(*frame))
    text='\n'.join(report(folder,[(30010,40020)]))
    assert 'glide valid rows 2 events 14 motion 1' in text
    assert "release {'n': 1, 'us': 8307, 'new': 1" in text and '    drag ' not in text
    drag=frame._replace(prev=30970000,flags=frame.flags|motion.DRAG)
    phases='\n'.join(interval(rows,[drag],30010,40020))
    assert "drag {'n': 1, 'us': 38307, 'new': 1" in phases and '    release ' not in phases
    assert 'backboardd 36 complete ms [(30010, 40020)], commits 4' in text
    assert '75.00%' in text
    for line in ('[10, 90, 8, 100]','[11, 9, 8, 3]','[5, 32, 2, 1]','[1, 100, 40, 9]'):
        assert line+' (1/1 records)' in text
    print('PASS glide log isolation, prefetch, frame and Metal window reporting')


def glide_transport(tmp):
    # transport() has already emitted the normal numeric console probe.
    exe=tmp/'probe-glide'
    subprocess.run(['clang','-Wall','-Wextra','-Werror','-fsanitize=address,undefined',
                    '-DPKX_TEMPO=1','-DPKX_GLIDE=1','-I',project/'tools',tmp/'probe.c',
                    '-o',exe],check=True)
    lines=[f'PKX-MTL {kind} 145 130614 7 5 3 2' for kind in ('read','state','seed','late')]
    bad=[lines[0].replace('145','147'),lines[1]+' 0',lines[2].replace('130614','285001'),
         lines[3].replace('7 5','-1 5')]
    raw=subprocess.check_output([exe],input=('\n'.join(lines+bad)+'\n').encode())
    assert [r[0] for r in ROW.iter_unpack(raw)]==[23,24,25,26]
    decoded=events(raw,glide=True)
    assert [line for _,line in decoded]==lines
    assert len(list(launch_report(decoded)))==4
    should_fail(lambda b:events(b,tempo=True),raw)
    assert not subprocess.check_output([tmp/'probe-tempo'],input=('\n'.join(lines)+'\n').encode())
    assert len(events(raw*112,glide=True))==448
    should_fail(lambda b:events(b,glide=True),raw*113)
    print('PASS Glide four new event types, rejection by Tempo, invalid values and record limit')


def driver_test(lib,files,baseline):
    previous=json.loads(baseline.read_bytes())
    old,prior=load(previous['receipt'],lib.parent.parent)
    assert prior==previous['files']
    glide_driver(lib,files,prior)
    for key in FILES:
        # Require both changed binaries and an unchanged plist.
        bad=files.copy()
        bad[key]=prior[key] if key!=FILES[1] else 'not the baseline plist'
        should_fail(lambda changed:glide_driver(lib,changed,prior),bad)
    should_fail(lambda path:glide_driver(path,files,prior),old)
    print('PASS changed Metal and AIR, signed library export, unchanged plist, rejected stale libraries')


if __name__=='__main__':
    window_test()
    for suite in ('pagani_glide_read_test.py','pagani_glide_draw_test.py'):
        subprocess.run(['python3','-B',project/'tools'/suite],check=True)
    with tempfile.TemporaryDirectory() as temp:
        d=Path(temp)
        reports(d)
        rec=project/'private/ios27-24B119/build/full-128/dual-glide/flow-driver.json'
        lib,files=load(json.loads(rec.read_bytes())['receipt'],Path('/tmp/ios27-24B119/graphics-k90'))
        driver_test(lib,files,rec.parent.parent/'dual-tempo/flow-driver.json')
        native(d,lib.parent/'src')
        transport(d)
        glide_transport(d)
        kernel=(rec.parents[2]/'driver-check/gx-adaptive-glide/xnu-pagani-a830.kernel').read_bytes()
        for mark in (b'MTL read ',b'MTL state ',b'MTL seed ',b'MTL late '):
            assert mark in kernel
        plugin=(lib/FILES[-1]).read_bytes()
        assert b'rwa_pkx_glide_seed' in plugin and b'rwa_pkx_glide\0' in plugin
        packed(d,'glide')
