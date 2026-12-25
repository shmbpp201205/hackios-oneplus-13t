"""Isolate one-shot dual boot from DSU and virtual RAM profiles."""
import json, subprocess, sys, shutil, os
from pathlib import Path


def prepare(root,dest,stage):
    source=(root/'upstream/hakios-xnu-kernel/init/init.c').read_text()
    a=source.index('static uint64_t\nfnv64(')
    b=source.index('static void\nmount_writable(',a)
    source=source[:a]+'''static int
mount_var_apfs(void)
{
    const char *wanted=boot_arg("var_apfs");
    if (!wanted || strcmp(wanted,"1") || boot_arg("var_store")) return 0;
    if (mount("apfs", "/private/var", 0, (void *)(VAR_APFS_DEV ",rw"))) return 0;
    var_is_apfs=1;
    return 1;
}

'''+source[b:]
    a=source.index('ok = mount("ramfs", "/private/var"')
    b=source.index('/* the directories of the data volume',a)
    source=source[:a]+'''printf("PKX110: persistent Data mount failed, stopping before launchd.\\n");
        reboot(0);
        for (;;) usleep(500000);
    }

    '''+source[b:]
    if 'var_apfs_format(' in source or '/dev/ufs_dsu' not in stage: raise ValueError('Unexpected stage')
    # stage0 already switched to the read-only volume before exec /hakios/sbin/init.
    if source.count('if (dev != NULL) {\n\t\t\tflash_root(dev);')!=1: raise ValueError('root stage')
    source=source.replace('if (dev != NULL) {\n\t\t\tflash_root(dev);', '''if (!dev || strcmp(dev,"ufs_darwin") || strcmp(base,"/hakios")) {
            reboot(0);
            for (;;) usleep(500000);''')
    (dest/'init-dual.c').write_text(source)
    if os.getenv('PKX_STAGE') in ('latency','fair','account','same','queue','deadline','gallery','early','stride','handoff','relay','frames','flow','signal','pulse','tempo','glide','dawn'): (dest/'latency').touch()
    if os.getenv('PKX_STAGE') in ('same','queue','deadline','gallery','early','stride','handoff','relay','frames','flow','signal','pulse','tempo','glide','dawn'): (dest/os.environ['PKX_STAGE']).touch()
    if os.getenv('PKX_STAGE') in ('account','same','queue','deadline','gallery','early','stride','handoff','relay','frames','flow','signal','pulse','tempo','glide','dawn'): (dest/'account').touch()
    if os.getenv('PKX_STAGE')=='fair': (dest/'fair').touch()
    if os.getenv('PKX_STAGE') in ('resources','latency','fair','account','same','queue','deadline','gallery','early','stride','handoff','relay','frames','flow','signal','pulse','tempo','glide','dawn'):
        from pagani_prefetch import plan
        tree=Path('/tmp/ios27-24B119/pagani-full-i8ywg2g3/tree')
        rows=[r for r in plan(tree) if r[3]<2 or Path(r[0]).name in ('HOME.HEIC','HOME_FLOATING.HEIC','SHADOW_FLOATING.HEIC','Elongated Glow Mask.HEIC') or (r[0].startswith('/Applications/') and r[3]==3 and r[2]<=131072)]
        rows.sort(key=lambda r: {0:0,2:1,1:2,3:3}[r[3]])
        if os.getenv('PKX_STAGE') in ('gallery','early','stride','handoff','relay','frames','flow','signal','pulse','tempo','glide','dawn'):
            from pagani_gallery import prepare as gallery_prepare
            stage=gallery_prepare(tree,dest,stage,rows)
            if os.getenv('PKX_STAGE') in ('signal','pulse','tempo','glide','dawn'):
                from pagani_signal import pack_animation_assets
                pack_animation_assets(tree,dest)
            if os.getenv('PKX_STAGE') in ('early','stride','handoff','relay','frames','flow','signal','pulse','tempo','glide','dawn'):
                if os.getenv('PKX_STAGE') in ('stride','handoff','relay','frames','flow','signal','pulse','tempo','glide','dawn'):
                    (dest/'early').touch()
                    flags='#define PKX_STRIDE 1\n'
                    if os.getenv('PKX_STAGE') in ('handoff','relay','frames','flow','signal','pulse','tempo','glide','dawn'): flags+='#define PKX_HANDOFF 1\n'
                    if os.getenv('PKX_STAGE') in ('frames','flow','signal','pulse','tempo','glide','dawn'):
                        (dest/'relay').touch()
                        flags+='#define PKX_FRAMES 1\n'
                    if os.getenv('PKX_STAGE') in ('flow','signal','pulse','tempo','glide','dawn'): flags+='#define PKX_FLOW 1\n'
                    if os.getenv('PKX_STAGE') in ('signal','pulse','tempo','glide','dawn'): flags+='#define PKX_SIGNAL 1\n'
                    if os.getenv('PKX_STAGE') in ('glide','dawn'):
                        # Use the tempo probe ABI for both UI clients. Only the
                        # home sampler needs a new persistent file prefix.
                        (dest/'tempo').touch()
                        flags+='#define PKX_GLIDE 1\n'
                    if os.getenv('PKX_STAGE')=='dawn':
                        flags+='#define PKX_DAWN 1\n'
                    (dest/'pagani_stride_profile.h').write_text(flags)
                from pagani_early import resources
                rows=resources(tree,rows)
                if os.getenv('PKX_STAGE') in ('pulse','tempo','glide','dawn'):
                    from pagani_pulse import catalogs
                    rows=catalogs(tree,rows)
                cfg=dest/'root/etc/inject.conf'
                line='/hakios/lib/libpagani-poster.dylib PosterBoard SpringBoard MercuryPosterExtension CollectionsPoster'
                text=cfg.read_text()
                if text.count(line+'\n') != 1: raise ValueError('unexpected poster clients')
                clients=' Preferences'
                if os.getenv('PKX_STAGE') in ('pulse','tempo','glide','dawn'):
                    clients+=' AegirPoster WeatherPoster'
                cfg.write_text(text.replace(line+'\n',line+clients+'\n'))
        if sum(r[2] for r in rows)>20*1024**2 or len(rows)>(128 if os.getenv('PKX_STAGE') in ('pulse','tempo','glide','dawn') else 80): raise ValueError('prefetch bound')
        (dest/'pagani_prefetch_files.inc').write_text(''.join('{%s,%d,%d,%d},\n'%(json.dumps(p),o,n,k) for p,o,n,k in rows))
    (dest/'dual128').touch()
    return stage.replace('/dev/ufs_dsu','/dev/ufs_darwin').replace('initial RAM install','persistent Data seed')

if __name__=='__main__':
    root=Path(__file__).resolve().parents[1]
    cmd=json.loads((root/'private/ios27-24B119/build/driver-check/gx-adaptive/adaptive-build.json').read_bytes())['overlay_command']
    if cmd[:3]!=['python3','-B','tools/pagani_metal_overlay.py'] or cmd[-1]!='--adaptive': raise ValueError(cmd)
    if os.getenv('PKX_STAGE') in ('flow','signal','pulse','tempo','glide','dawn'):
        from pagani_flow import build
        idx=cmd.index('--responsive-driver')+1
        cmd[idx]=str(build(root,Path(cmd[idx])))
    run=subprocess.run([sys.executable,*cmd[1:],'--dual128'],cwd=root,env=dict(os.environ,PKX_RAM_BUILD='1'),stdout=subprocess.PIPE,text=True)
    print(run.stdout)
    run.check_returncode()
    folder=Path(run.stdout.splitlines()[0])
    target=root/'private/ios27-24B119/build/full-128/dual-lab'
    if os.getenv('PKX_STAGE') in ('resources','latency','fair','account','same','queue','deadline','gallery','early','stride','handoff','relay','frames','flow','signal','pulse','tempo','glide','dawn'):target=target.with_name('dual-'+os.environ['PKX_STAGE'])
    target.mkdir(exist_ok=True,parents=True)
    if os.getenv('PKX_STAGE') in ('flow','signal','pulse','tempo','glide','dawn'):
        (target/'flow-driver.json').write_text(json.dumps({'receipt':cmd[idx],
            **json.loads(Path(cmd[idx]).read_bytes())},indent=2)+'\n')
    for name in ('phone.c','init-dual.c','root-phone.apfs','build.log'):
        shutil.copyfile(folder/name,target/name)
