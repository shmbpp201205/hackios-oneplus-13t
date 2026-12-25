"""Offline checks against the packed temporary root and the local full 24B119 volume."""
from pathlib import Path
import hashlib
import json
import plistlib
import re
import subprocess
from pagani_gallery import ANIMATED, GENERIC, NEAREST, PANEL_CLASS, STOCK, SHADERS, journal
from pagani_graphics_report import resource_reads
from pagani_latency_report import parse


def check(stage='gallery'):
    assert stage in ('gallery','early','stride','handoff','relay','frames','flow','signal','pulse','tempo','glide','dawn')
    root = Path(__file__).resolve().parents[1]
    folder = root/'private/ios27-24B119/build/full-128'/('dual-'+stage)
    ram, system = folder/'root-phone.apfs', folder.parent/'system.apfs'
    tool = Path('/tmp/ios27-24B119/bin/apfs-tool')
    lab = json.loads((folder/'lab.json').read_bytes())
    for path, digest in [(ram,lab['entries']['ramdisk']), (folder/'dual-lab-300s.img',lab['sha256'])]:
        assert hashlib.sha256(path.read_bytes()).hexdigest()==digest
    def read(image, path, cmd='cat'):
        return subprocess.check_output([tool, cmd, image, str(path)])
    def names(image, directory):
        return [s.split(None,5)[-1] for s in read(image,directory,'ls').decode().splitlines()]
    phone = (folder/'phone.c').read_text()
    assert '/hakios/shaders/' not in phone
    shader_paths = re.findall(r'stat\("(/System/[^"]+\.metallib)",&st\).*?st.st_size!=(\d+)',phone)
    assert len(shader_paths)==15
    for path, size in shader_paths:
        assert len(read(system,path))==int(size)
    for rel in SHADERS:
        assert read(system,'/'+rel,'ls')
    for path in ['Frameworks/CoreImage.framework/ci_uberwrapper.metallib',
                 'Frameworks/MetalPerformanceShaders.framework/Frameworks/MPSMatrix.framework/default.metallib',
                 'PrivateFrameworks/RenderBox.framework/archive.metallib']:
        assert b'inode' in read(system,'/System/Library/'+path,'stat')
    for bundle, expected in GENERIC.items():
        assert len(names(ram, '/wall/Collections/'+bundle+'/Wallpapers'))==expected
    local_images=0
    for bundle, (ident, layers) in ANIMATED.items():
        rel = Path(bundle)/'Wallpapers'
        base = '/wall/Collections'/rel
        source = '/Library/Wallpaper/Collections'/rel
        variants = names(ram,base)
        assert set(names(system,source)).issubset(variants)
        variant, = [v for v in variants if PANEL_CLASS in v]
        desc = plistlib.loads(read(ram,base/variant/'Wallpaper.plist'))
        assert desc['identifier']==ident and desc['logicalScreenClass']==PANEL_CLASS
        spec = desc['assets']['lockAndHome']['default']
        cas = [k for k in spec.values() if isinstance(k,str) and k.endswith('.ca')]
        assert len(cas)==layers
        for ca in cas:
            target = base/variant/ca
            original = Path(variant.replace(PANEL_CLASS,NEAREST))/ca.replace(PANEL_CLASS,NEAREST)
            if stage in ('signal','pulse','tempo','glide','dawn'):
                assert 'assets' in names(ram,target)
                stock=source/original/'assets'
                pictures=names(system,stock)
                assert pictures and set(pictures)==set(names(ram,target/'assets'))
                for picture in pictures:
                    data=read(system,stock/picture)
                    assert data and data==read(ram,target/'assets'/picture)
                    local_images+=1
            else:
                assert f'assets -> {STOCK/rel/original/"assets"}' in names(ram,target)
            assert read(system,source/original/'assets','ls')
            for key in ['main.caml','index.xml','assetManifest.caml']:
                assert read(ram,target/key)==read(system,source/original/key)
    if stage in ('signal','pulse','tempo','glide','dawn'):
        assert local_images==24
        print('PASS 24 original images within 5 panel animation directories')
    for name in ['home','poster']:
        lib = read(ram,f'/lib/libpagani-{name}.dylib')
        assert b'kern.pkx_main_hint' in lib and b'PKX-GAL beat' in lib
        assert (b'PKX-GAL slow' in lib) == (stage in ('early','stride','handoff','relay','frames','flow','signal','pulse','tempo','glide','dawn'))
        if name=='home':
            assert b'kern.pkx_gallery' in lib and f'pkx-{stage}-v1.csv'.encode() in lib
            assert f'pkx-{stage}io-v1.bin'.encode() in lib
            if stage in ('early','stride','handoff','relay','frames','flow','signal','pulse','tempo','glide','dawn'):
                assert b'early %u' in lib
                from pagani_prefetch import APPS
                for app in APPS:
                    assert f'/Applications/{app}.app/InfoPlist.loctable'.encode() in lib
    rule, = [s for s in read(ram,'/etc/inject.conf').splitlines() if s.startswith(b'/hakios/lib/libpagani-poster.dylib ')]
    assert (b'Preferences' in rule.split()) == (stage in ('early','stride','handoff','relay','frames','flow','signal','pulse','tempo','glide','dawn'))
    print('PASS packed APFS, 15 stock shaders, 5 unchanged animation layers, stock assets, guest probes')


def records():
    marker = 'PAGANI-TRIAL pkx-gallery-128\n'
    test = marker+'PKX-ART warm 0 1/4 bytes=2750680 start=28568 ms=3040\n'
    icons = 'PKX-ART warm 1 25/42 bytes=1800000 start=44000 ms=3012\n'
    assert resource_reads(test+icons)['icons']['bytes_read']==1800000
    assert not resource_reads(test+icons+icons)
    assert not resource_reads(test+icons.replace('1800000','20000000'))
    def row(t,n,v):
        return (','.join(map(str,[t,1,1]+[v]*(n-3)))+'\n').encode()
    for n in (29,45,69):
        assert len(parse(row(1,n,1)+row(2,n,2))[-1])==n
    for bad in [row(2,45,2),row(2,68,2),row(2,69,0),row(1,69,2)]:
        try:
            parse(row(1,69,1)+bad)
        except ValueError:
            continue
        raise AssertionError('accepted invalid sample')
    def validate(_,old,new):
        if old.startswith('unsigned remaining'):
            caps=list(map(int,re.findall(r'\d+',new)))
            assert len(caps)==35 and sum(caps)<=13500 and min(caps[30:])>=520
    journal(None,validate)
    print('PASS independent prefetch window, 69 counters/legacy CSV, journal limit')


if __name__=='__main__':
    records()
    check()
