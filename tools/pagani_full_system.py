"""WSL only. Build the unpruned PKX110 userland in a new staging area."""
import re, os, sys, tempfile, subprocess, importlib.util, json, hashlib
from pathlib import Path

base=Path('/tmp/ios27-24B119')
repo=Path(__file__).resolve().parents[1]/'upstream/hakios-xnu-kernel'
for name in ['rootfs/.done','cryptex/os/.done','cryptex/app/usr/libexec/browserkitd','cache-verified.json','pagani-obj/stage0']:
    if not (base/name).is_file(): raise ValueError(name)
resume=len(sys.argv)==3 and sys.argv[1]=='--repack'
if resume:
    out=Path(sys.argv[2]).resolve(strict=True)
    if out.parent!=base or not re.fullmatch(r'pagani-full-[a-z0-9_]{8}',out.name): raise ValueError(out)
    if not (out/'tree/System/Library/CoreServices/HakiosImageID').is_file(): raise ValueError('Missing tree')
else:
    if len(sys.argv)!=1: raise ValueError('Unexpected arguments')
    out=Path(tempfile.mkdtemp(prefix='pagani-full-',dir=base))
print(out,flush=True)
tree=out/'tree'
image=out/'system.apfs'
os.environ.update(IOS=str(base),WORK=str(tree),OBJ=str(base/'pagani-obj'),JB='0',
    PACSTRIP=str(base/'bin/pacstrip'),LAUNCHDAEMONS=str(base/'pagani-jobs'),METAL='1',WALLPAPER='stock')
spec=importlib.util.spec_from_file_location('mkimage26',repo/'darwin/tools/mkimage26.py')
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
staged='private/var/staged_system_apps/'
def remap(rel):
    if rel.startswith(staged): return 'Applications/'+rel[len(staged):]
    if rel.startswith('private/var/'): return None
    return rel

def select(minimal):
    if minimal: raise ValueError('Full system only')
    for source,prefix in [('rootfs',''),('cryptex/os','System/Cryptexes/OS/'),('cryptex/app','System/Cryptexes/App/')]:
        root=str(base/source)
        for path,dirs,files in os.walk(root):
            rel=remap(path[len(root)+1:]+'/')
            if rel and path.endswith('.lproj'):
                (tree/prefix/rel).mkdir(parents=True,exist_ok=True)
            for name in files:
                src=os.path.join(path,name)
                rel=remap(src[len(root)+1:])
                if not rel or rel=='.done' or name.endswith('.a2s') or os.path.islink(src): continue
                if ':com.apple.' in name: raise ValueError(src)
                if source=='cryptex/os' and rel.startswith('System/Library/Caches/com.apple.dyld/'): continue
                yield prefix+rel,src
m.selection=select
old_links=m.links
m.links=lambda mini: [(remap(p),v) for p,v in old_links(mini) if remap(p)]
sys.argv=['mkimage26.py','--metal',str(image)]
if sys.version_info<(3,14): raise RuntimeError('Use Python 3.14 for bounded compression')
if image.exists(): raise FileExistsError(image)
packer=Path(m.APFS).read_text()
for original,replacement in [('ProcessPoolExecutor()', 'ProcessPoolExecutor(max_workers=4)'),
        ('chunksize=16)', 'chunksize=4, buffersize=8)'),
        ('return any(node.path.startswith(p) for p in self.plain)',
         'return node.size > 32*1024*1024 or any(node.path.startswith(p) for p in self.plain)')]:
    if packer.count(original)!=1: raise ValueError(original)
    packer=packer.replace(original,replacement)
m.APFS=str(out/'pack.py')
Path(m.APFS).write_text(packer)
if resume:
    subprocess.run([sys.executable,m.APFS,'-z','-o',image,'System='+str(tree)],check=True)
else:
    m.main()
subprocess.run([base/'local/usr/sbin/apfsck',image],check=True)
apps=sorted(p.name for p in (tree/'Applications').glob('*.app'))
expected={p.name for root in ['rootfs/Applications','rootfs/'+staged] for p in (base/root).glob('*.app')}
if expected-set(apps): raise ValueError(expected-set(apps))
with image.open('rb') as f: digest=hashlib.file_digest(f,'sha256').hexdigest()
print(len(apps),image.stat().st_size,digest)
(out/'inventory.json').write_text(json.dumps(dict(apps=apps,bytes=image.stat().st_size,sha256=digest),indent=2))
