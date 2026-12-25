"""WSL: inspect only language and boot metadata on the unmounted PKX110 Data volume."""
from pathlib import Path
import tempfile,subprocess,plistlib,sys
from pagani_device import required_serial
root=Path(__file__).resolve().parents[1]; ap=root/'upstream/hakios-xnu-kernel/tools/apfs'
serial=required_serial()
size=111635595264
cache={}
def fetch(offset,n):
    if offset<0 or not 0<n<=4194304 or offset+n>size:raise ValueError(offset)
    start=offset//65536;end=(offset+n+65535)//65536
    for i in range(start,end):
        if i in cache:continue
        if len(cache)>4096:raise ValueError('unexpected volume scan')
        blob=subprocess.check_output(['adb.exe','-s',serial,'exec-out','su','-c',f'dd if=/dev/block/by-name/darwin_var bs=65536 skip={i} count=1 2>/dev/null'],timeout=10)
        if len(blob)!=65536:raise ValueError(len(blob))
        cache[i]=blob
    return b''.join(cache[i] for i in range(start,end))[offset%65536:offset%65536+n]
with tempfile.TemporaryDirectory() as t:
    tmp=Path(t);src=(ap/'apfs-tool.c').read_text().replace('ssize_t n = pread(fd, p, len, (off_t)off);',r'''fprintf(stderr,"READ %llu %zu\n",(unsigned long long)off,len);fflush(stderr);
        ssize_t n = fread(p,1,len,stdin);''').replace('want_write ? O_RDWR : O_RDONLY','O_RDONLY')
    (tmp/'reader.c').write_text(src)
    build=(ap/'build-tool.sh').read_text().replace('HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)','HERE='+str(ap)).replace('"$HERE/apfs-tool.c"',str(tmp/'reader.c'))
    subprocess.run(['bash','-c',build,'reader',tmp/'reader'],check=True)
    with (tmp/'size').open('wb') as f:f.truncate(size)
    def cat(name,verb="cat"):
        with tempfile.TemporaryFile() as output, subprocess.Popen([tmp/'reader',verb,tmp/'size',name],stdin=subprocess.PIPE,stderr=subprocess.PIPE,stdout=output) as proc:
            while line:=proc.stderr.readline():
                if line.startswith(b'READ '):
                    proc.stdin.write(fetch(*map(int,line.split()[1:])));proc.stdin.flush()
                else:print(line[:100],flush=True)
            proc.wait();output.seek(0);return output.read()
    prefs='/mobile/Library/Preferences/'
    if '--list' in sys.argv:
        for row in cat(prefs,'ls').splitlines():
            if b'GlobalPreferences' in row or b'language' in row.lower():print(row)
    for name in ('.GlobalPreferences.plist','.GlobalPreferences_m.plist','com.apple.Preferences.plist'):
        print(cat(prefs+name,'stat')[:340]);blob=cat(prefs+name)
        if blob:
            obj=plistlib.loads(blob);print({k:v for k,v in obj.items() if k in ('AppleLanguages','AppleLocale','AppleLanguagesDidMigrate','AppleLanguagesSchemaVersion','ApplePreferredLanguages')},flush=True)
    stages=[k for k in ('latency','fair','account','same','queue','deadline','gallery','early','stride','handoff','relay','frames','flow','signal','pulse','tempo','glide','dawn') if '--'+k in sys.argv]
    if stages:
        stage,=stages
        from pagani_latency_report import parse,show
        trace=f'/mobile/Library/Caches/pkx-{stage}-v1.csv'
        print(cat(trace,'stat')[:300]);blob=cat(trace)
        if blob:
            rows=parse(blob)
            (root/f'private/ios27-24B119/build/full-128/dual-{stage}/samples.csv').write_bytes(blob)
            show(rows)
        if stage in ('fair','account','same','queue','deadline','gallery','early','stride','handoff','relay','frames','flow','signal','pulse','tempo','glide','dawn'):
            import struct
            metric='sync' if stage=='fair' else stage+'io' if stage in ('same','queue','deadline','gallery','early','stride','handoff','relay','frames','flow','signal','pulse','tempo','glide','dawn') else 'io'
            sync=cat(f'/mobile/Library/Caches/pkx-{metric}-v1.bin')
            if sync and len(sync)<=32*264 and not len(sync)%264:
                services='cfprefsd lsd SpringBoard backboardd Preferences logd runningboardd launchd notifyd cameracaptured gpsd ReportCrash diagnosticd analyticsd iconservicesagent containermanagerd mobileassetd symptomsd securityd trustd duetexpertd powerd searchd installd mediaserverd accountsd corespotlightd UserEventAgent other commits metadata_bytes delayed'.split()
                if stage in ('account','same','queue','deadline','gallery','early','stride','handoff','relay','frames','flow','signal','pulse','tempo','glide','dawn'): services[-1]='strategy_write_bytes'
                assert len(services)==32
                snapshots=list(struct.iter_unpack('<33Q',sync))
                assert all(0<r[0]<360000 and max(r[1:])<2**44 for r in snapshots)
                for r in snapshots[::5]+[snapshots[-1]]:
                    print(r[0],{k:n for k,n in zip(services,r[1:]) if n})
                (root/f'private/ios27-24B119/build/full-128/dual-{stage}/{metric}.bin').write_bytes(sync)
        if stage in ('stride','handoff','relay','frames','flow','signal','pulse','tempo','glide','dawn'):
            from pagani_stride_report import events, launch_report, callback_report
            from pagani_graphics_report import resource_reads
            decoded=[]
            data=cat(f'/mobile/Library/Caches/pkx-{stage}events-v1.bin')
            if data:
                decoded=events(data,signal=stage=='signal',pulse=stage=='pulse',
                               tempo=stage=='tempo',glide=stage=='glide',dawn=stage=='dawn')
                folder=root/f'private/ios27-24B119/build/full-128/dual-{stage}'
                (folder/f'{stage}events.bin').write_bytes(data)
                (folder/'milestones.txt').write_text(''.join(f'{t} {line}\n' for t,line in decoded))
                for t,line in decoded: print(t,line)
                report=list(launch_report(decoded))
                if stage in ('pulse','tempo','glide','dawn'):
                    (folder/'launch.txt').write_text(''.join(line+'\n' for line in report))
                for line in report: print(line)
                if stage in ('signal','pulse','tempo','glide','dawn'):
                    callbacks=list(callback_report(decoded))
                    (folder/'callbacks.txt').write_text(''.join(line+'\n' for line in callbacks))
                    for line in callbacks: print(line)
                if len(decoded)==(448 if stage in ('tempo','glide','dawn') else 320 if stage in ('signal','pulse') else 192): print('Milestone buffer reached capacity')
                print('prefetch',resource_reads(f'PAGANI-TRIAL pkx-{stage}-128\n'+'\n'.join(line for _,line in decoded)))
            else: print('No independent milestone records')
            if stage in ('frames','flow','signal','pulse','tempo','glide','dawn'):
                import pagani_frames_report as motion
                raw=cat(f'/mobile/Library/Caches/pkx-{stage}-motion-v1.bin')
                if raw:
                    folder=root/f'private/ios27-24B119/build/full-128/dual-{stage}'
                    (folder/'motion.bin').write_bytes(raw)
                    summary='\n'.join(motion.report(motion.parse(raw),decoded))+'\n'
                    (folder/'motion.txt').write_text(summary)
                    print(summary)
                else: print('No motion records, cannot infer gesture throughput')
