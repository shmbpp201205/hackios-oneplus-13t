"""Independent host verification of the Android sparse file and complete new GPT."""
from pagani_dual_efi import expected, BACKUP, project
from pathlib import Path
import struct, json, hashlib,zlib
folder=project/'private/ios27-24B119/build/full-128/dual-migrate'
target=dict(expected()); table=bytes(target['table']);old=(BACKUP/'dual128/primary.bin').read_bytes()[8192:12288]
assert table[:14*128+40]==old[:14*128+40] and table[14*128+48:15*128]==old[14*128+48:15*128]
for key in ('primary','backup'):
    h=target[key];assert struct.unpack_from('<I',h,16)[0]==zlib.crc32(h[:16]+bytes(4)+h[20:]) and struct.unpack_from('<I',h,88)[0]==zlib.crc32(table)
parts=[struct.unpack_from('<QQ',table,128*i+32) for i in range(14,18)]
assert parts==[(4020972,90631935),(90631936,96923391),(96923392,124178175),(124178176,124186367)]
assert len({table[i*128+16:i*128+32] for i in range(18)})==18
checks=[];sha=hashlib.sha256();pos=4020972;template=(folder/'var-apfs.tmpl').read_bytes();data=bytearray()
with (folder/'volumes.sparse').open('rb') as f:
    assert struct.unpack('<IHHHHIIII',f.read(28))==(0xed26ff3a,1,0,28,12,4096,120165647,265,0)
    for i in range(265):
        kind,r,n,total=struct.unpack('<HHII',f.read(12));assert r==0 and n>0
        if kind==0xcac1:
            assert total==n*4096+12 and n<=16384
            b=f.read(n*4096);assert len(b)==n*4096
            checks.append([pos,n,zlib.crc32(b)])
            if i==0:assert b==bytes(2097152)
            elif pos<96923392:
                assert pos>=90631936 and pos+n<=96923392;sha.update(b)
            else:assert pos+n<=124178176;data.extend(b)
        else:assert kind==0xcac3 and total==12
        pos+=n
    assert pos==124186619 and not f.read(1)
assert checks==json.loads((folder/'checks.json').read_bytes()) and data==template[88:]
assert sha.hexdigest()=='9701e1af78e2738d0959894d2b2afd1726feb162a6970a1070f0b462db23eae4'
print('PASS complete sparse system digest, Data bytes, 260 CRCs, GPT mirrors and bounds')
