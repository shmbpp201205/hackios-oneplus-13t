"""Build a bounded Android sparse stream for the old, offline userdata extent."""
from pathlib import Path
import json,struct,hashlib,zlib
root=Path(__file__).resolve().parents[1];full=root/'private/ios27-24B119/build/full-128'
out=full/'dual-migrate';out.mkdir(exist_ok=True)
B=4096;start=4020972;end=124186619
system=full/'system.apfs';data=(full/'dual-lab/var-apfs.tmpl').read_bytes()
magic,v,bs,blocks,n,reserved,digest=struct.unpack_from('<8sIIQIIQ',data)
assert (magic,v,bs,blocks,reserved)==(b'HKVAPFS1',1,B,27254784,0)
size=system.stat().st_size;assert size==17167732736
sha=hashlib.sha256(); checks=[];cursor=start;chunks=0
with (out/'volumes.sparse').open('wb') as f:
    def chunk(kind,length):
        global chunks,cursor
        assert 0<length<=end-cursor
        f.write(struct.pack('<HHII',kind,0,length,12+(length*B if kind==0xcac1 else 0)))
        chunks+=1;cursor+=length
    def emit(first,blob):
        if first>cursor:chunk(0xcac3,first-cursor)
        assert first==cursor and not len(blob)%B
        chunk(0xcac1,len(blob)//B);f.write(blob)
        checks.append([first,len(blob)//B,zlib.crc32(blob)])
    f.write(bytes(28))
    # Include a zero prefix to verify that the old filesystem is gone.
    emit(start,bytes(2*1024*1024))
    with system.open('rb') as s:
        for offset in range(0,size,64<<20):
            blob=s.read(64<<20);sha.update(blob);emit(90631936+offset//B,blob)
    assert sha.hexdigest()=='9701e1af78e2738d0959894d2b2afd1726feb162a6970a1070f0b462db23eae4'
    pos=40+n*16
    for i in range(n):
        a,b=struct.unpack_from('<QQ',data,40+16*i);assert a+b<=blocks and (i or not a)
        emit(96923392+a,data[pos:pos+B*b]);pos+=B*b
    assert pos==len(data)
    chunk(0xcac3,end-cursor);f.seek(0);f.write(struct.pack('<IHHHHIIII',0xed26ff3a,1,0,28,12,B,end-start,chunks,0))
(out/'checks.json').write_text(json.dumps(checks))
print('sparse prepared',chunks,len(checks),checks[-4:])
