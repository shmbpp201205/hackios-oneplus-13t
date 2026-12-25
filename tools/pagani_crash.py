"""Identify captured addresses against the matching D83 dyld cache. Never read phone memory."""
import bisect
import hashlib
import json
import mmap
from pathlib import Path
import plistlib
import re
import struct
import sys
import subprocess
import functools

ios=Path("/tmp/ios27-24B119")
manifest=plistlib.loads((ios/"BuildManifest.plist").read_bytes())
assert manifest["ProductBuildVersion"]=="24B119" and manifest["SupportedProductTypes"]==["iPhone16,1"]
cache=ios/"dyld/dyld_shared_cache_arm64e"
header=cache.read_bytes()
base=struct.unpack_from("<Q",header,0xe0)[0]
assert base==0x180000000 and header.startswith(b"dyld_v1")
toc,count=struct.unpack_from("<II",header,0x1c0)
images={}
for i in range(count):
    addr,_,_,name,_=struct.unpack_from("<QQQII",header,toc+i*32)
    images[addr]=header[name:header.index(0,name)].decode()
starts=sorted(images)
info=open(str(cache)+".symbols","rb")
symbols=mmap.mmap(info.fileno(),0,access=mmap.ACCESS_READ)
pos,length=struct.unpack_from("<QQ",symbols,0x48)
assert 0<pos<pos+length<=len(symbols)
io,num,so,ss,eo,ec=struct.unpack_from("<6I",symbols,pos)
tables={}
for i in range(ec):
    rel,first,n=struct.unpack_from("<QII",symbols,pos+eo+i*16)
    assert first+n<=num
    tables[base+rel]=(first,n)
assert set(images)==set(tables)
ranges=[]
for sub in cache.parent.glob(cache.name+"*"):
    if sub.suffix in (".atlas",".symbols"): continue
    with sub.open("rb") as f:
        buf=f.read(16384)
        start,n=struct.unpack_from("<II",buf,16)
        for i in range(n):
            va,size,offset=struct.unpack_from("<QQQ",buf,start+32*i)
            ranges.append((va,va+size,sub,offset))

def read_cache(addr,n):
    for low,high,path,offset in ranges:
        if low<=addr and addr+n<=high:
            with path.open("rb") as f:
                f.seek(offset+addr-low)
                return f.read(n)
    raise ValueError(hex(addr))

@functools.lru_cache(maxsize=1024)
def identify(address,slide):
    addr=address-slide
    result={"address":hex(address)}
    if not starts[0]<=addr<0x300000000: return result
    image=starts[bisect.bisect_right(starts,addr)-1]
    code=read_cache(image,32)
    if code[:4]!=b"\xcf\xfa\xed\xfe": return result
    count,size=struct.unpack_from("<II",code,16)
    if not 8*count<=size<=1024*1024: return result
    code=read_cache(image,32+size)
    cursor=32
    text=False
    link=None
    public=None
    for _ in range(count):
        cmd,size=struct.unpack_from("<II",code,cursor)
        assert size>=8 and cursor+size<=len(code)
        if cmd==25 and code[cursor+8:cursor+15]==b"__TEXT\0":
            va,span=struct.unpack_from("<QQ",code,cursor+24)
            text=va<=addr<va+span
        elif cmd==25 and code[cursor+8:cursor+19]==b"__LINKEDIT\0":
            va,_,filepos,span=struct.unpack_from("<QQQQ",code,cursor+24)
            link=(va-filepos,filepos,filepos+span)
        elif cmd==2:
            public=struct.unpack_from("<4I",code,cursor+8)
        cursor+=size
    if not text: return result
    result.update(unslid=hex(addr),image=images[image],offset=hex(addr-image))
    first,n=tables[image]
    candidates=[]
    for i in range(first,first+n):
        k,ty,sect,_,val=struct.unpack_from("<IBBHQ",symbols,pos+io+i*16)
        if ty&0xe!=0xe or not sect or not 0<=addr-val<4096 or not 0<k<ss: continue
        start=pos+so+k
        end=symbols.find(b"\0",start,min(start+300,pos+so+ss))
        if end>start: candidates.append((addr-val,symbols[start:end].decode(errors="replace"),"local"))
    if link and public:
        offset,low,high=link
        start,n,strings,strlen=public
        assert low<=start<=start+16*n<=high and low<=strings<=strings+strlen<=high
        best=min((v[0] for v in candidates),default=4096)
        for k,ty,sect,_,val in struct.iter_unpack("<IBBHQ",read_cache(offset+start,16*n)):
            if ty&0xe!=0xe or not sect or not 0<=addr-val<=best or not 0<k<strlen: continue
            name=read_cache(offset+strings+k,min(300,strlen-k)).split(b"\0")[0]
            if name and name!=b"<redacted>":
                best=addr-val
                candidates.append((best,name.decode(errors="replace"),"nlist"))
    if candidates:
        delta,name,source=min(candidates)
        result["nearest_symbol"]=name
        result["symbol_source"]=source
        result["distance_bytes"]=delta
    return result

@functools.lru_cache(maxsize=12)
def local_symbols(path):
    data=subprocess.check_output(["llvm-nm","-n",path],text=True,errors="replace")
    return [(int(m[1],16),m[2]) for m in re.finditer(r"(?m)^([0-9a-f]+) [Tt] (.+)$",data)]


def identify_with_plugins(address,slide,images_in_process,lib):
    found=identify(address,slide)
    if "image" in found: return found
    for start,name in images_in_process:
        if name not in ("/hakios/lib/HakiosMetal.bundle/HakiosMetal","/hakios/lib/libannibaleair.dylib"):
            continue
        path=lib/name.removeprefix("/hakios/lib/")
        off=address-start
        if not path.is_file() or not 0<=off<path.stat().st_size: continue
        found.update(image=name,offset=hex(off))
        options=[(off-addr,s) for addr,s in local_symbols(path) if 0<=off-addr<16384]
        if options:
            delta,sym=min(options)
            found.update(nearest_symbol=sym,symbol_source="local-plugin",distance_bytes=delta)
        return found
    return found


args=sys.argv[1:]
app="audiomxd"
lib=ios/"graphics-k90/metal.LUY6vVQb/lib"
if args and args[0].startswith("--app="):
    app=args.pop(0).partition("=")[2]
    assert app in ("audiomxd","SpringBoard","backboardd","Setup","pkx_draw")
if args and args[0].startswith("--lib="):
    lib=Path(args.pop(0).partition("=")[2]).resolve(strict=True)
for arg in args:
    folder=Path(arg)
    raw=(folder/"verified.txt").read_bytes()
    result=json.loads((folder/"result.json").read_text())
    assert result["log_sha256"]==hashlib.sha256(raw).hexdigest()
    text=raw.decode(errors="replace").replace("\r","")
    traces={}
    for m in re.finditer(r"hakios: crash "+app+r"\[(\d+)\] signal (\d+) pc (\w+) lr (\w+) .*? slide (\w+)\n",text):
        pid,signal,pc,lr,slide=m.groups()
        addresses=[pc,lr]
        section=text[m.end():].split("hakios: crash ",1)[0]
        lines=section.splitlines()
        for line in lines:
            hit=re.fullmatch(r"hakios:   frame \d+: ([0-9a-f]+)",line)
            if hit: addresses.append(hit[1])
        loaded=[(int(a,16),path) for a,path in re.findall(r"hakios:   frame image ([0-9a-f]+) (\S+)",section)]
        if pid in traces and len(traces[pid]["addresses"])>=len(addresses): continue
        traces[pid]=dict(signal=int(signal),addresses=[
            identify_with_plugins(int(v,16),int(slide,16),loaded,lib) for v in addresses])
        if app=='SpringBoard' and signal=='6':
            markers=re.findall(r'^PKX-ART stack sb '+pid+r',([0-3])((?:,[0-9a-f]{9}){1,10})$',text,re.M)
            if len(markers)==1:
                kind,frames=markers[0]
                traces[pid]['uncaught_exception']={
                    'category':['other','invalid_argument','internal_inconsistency','range'][int(kind)],
                    'return_addresses':[identify(int(pc,16),int(slide,16)) for pc in frames[1:].split(',')]}
    data=dict(build="24B119",trial=result["trial"],log_sha256=result["log_sha256"],
              abort=sorted(set(re.findall(r"exec: abort by "+app+r"\[.*",text))),
              note="Nearest symbols in the matching local and Mach-O tables are hints, not exact function boundaries.")
    data[app]=traces
    (folder/(("audio" if app=="audiomxd" else app)+"-trace.json")).write_text(json.dumps(data,indent=2)+"\n")
    print(folder.name,data["abort"])
    for pid,report in traces.items():
        print("PID",pid,"signal",report["signal"])
        for row in report["addresses"]:
            print(row.get("unslid",row["address"]),Path(row.get("image","unknown")).name,
                  row.get("nearest_symbol","")[:97],row.get("distance_bytes",""))
