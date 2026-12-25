"""Reconstruct the 24B119 FontServices path in a separate RAM volume."""
from pathlib import Path
import hashlib
import plistlib
import shutil
import struct
import tempfile

ios = Path("/tmp/ios27-24B119")
ref = ios/"overlay.ehBTrMdK"
assert hashlib.sha256((ref/"root-phone.apfs").read_bytes()).hexdigest()=="04e7f448cb98f18723e9de931609c12b7caf083919ed117048a7886cb8fd2fce"
out = Path(tempfile.mkdtemp(prefix="overlay.",dir=ios))
print(out,flush=True)
tree = out/"root"
shutil.copytree(ref/"root",tree,symlinks=True)
original = ios/"rootfs"
current = ios/"pagani-image-tree"
framework = Path("System/Library/PrivateFrameworks")
font = framework/"FontServices.framework/CorePrivate/PingFangUI.ttc"
raw = (original/font).read_bytes()
assert not (current/font).exists()
assert hashlib.sha256(raw).hexdigest()=="39d42acd292ed5c9de5cf185b54a3c460630d610a718ed84c9e4f148e226f890"
assert raw[:4]==b"ttcf" and struct.unpack_from(">I",raw,8)==(32,)
def glyphs(index):
    def u16(p): return struct.unpack_from(">H",raw,p)[0]
    def u32(p): return struct.unpack_from(">I",raw,p)[0]
    base=u32(12+4*index)
    tables={raw[i:i+4]:u32(i+8) for i in range(base+12,base+12+16*u16(base+4),16)}
    cmap=tables[b"cmap"]
    codes=set()
    for i in range(u16(cmap+2)):
        p=cmap+u32(cmap+8+8*i)
        if u16(p)!=12: continue
        for k in range(u32(p+12)):
            lo,hi,first=struct.unpack_from(">III",raw,p+16+12*k)
            for c in "简体中文繁體國家地区":
                if lo<=ord(c)<=hi and first+ord(c)-lo: codes.add(c)
    return codes
faces=sum(set("简体中文")<=glyphs(i) for i in range(32))
assert faces
print("faces covering language label:",faces,flush=True)
stage=(ref/"phone.c").read_text()
anchor='\t\texecve(init_argv[0], init_argv, envp);'
assert stage.count(anchor)==1
calls=[]
for name in ("FontServices","SetupAssistant","SetupAssistantUI","OnBoardingKit"):
    rel=framework/(name+".framework")
    dest=tree/"localization"/rel
    shutil.copytree(current/rel,dest,symlinks=True)
    if name=="FontServices":
        shutil.copytree((original/font).parent,dest/"CorePrivate")
    else:
        shutil.copytree(original/rel/"zh_CN.lproj",dest/"zh_CN.lproj")
        for src in (original/rel).glob("*.loctable"):
            data=plistlib.loads(src.read_bytes())
            keep={k:v for k,v in data.items() if k.startswith(("Loc","en","zh","Base"))}
            assert keep and "en" in keep
            (dest/src.name).write_bytes(plistlib.dumps(keep,fmt=plistlib.FMT_BINARY))
    calls.append(f'\t\tif (mount("bindfs","/{rel}",MNT_RDONLY,(void *)"/hakios/localization/{rel}")) '
                 f'{{ printf("stage0dsu: bind {name} failed %d\\n",errno); goto out; }}')
calls.append(f'\t\tif (stat("/{font}",&st) || (st.st_mode&S_IFMT)!=S_IFREG || st.st_size!={len(raw)}) goto out;')
calls.append('\t\tprintf("stage0dsu: 24B119 PingFangUI 61473880 and 3 localized frameworks mounted ro\\n");')
stage=stage.replace(anchor,"\n".join(calls)+"\n"+anchor)
(out/"phone.c").write_text(stage)
(out/"virt.c").write_text(stage.replace("/dev/ufs_dsu","/dev/rvblk0"))
conf=tree/"etc/inject.conf"
with conf.open("a") as f:
    f.write("/hakios/lib/libpagani-setup.dylib Setup\n")
