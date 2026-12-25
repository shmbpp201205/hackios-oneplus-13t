"""Exercise the PKX110 draft on a throwaway 4K sparse file only, never on a block device."""
import json,struct,tempfile,subprocess,uuid,zlib
from snapshot import BACKUP
from pagani_dual_plan import B,plan

base=BACKUP/'dual128'
primary=(base/'primary.bin').read_bytes()
mirror=(base/'secondary.bin').read_bytes()
reference=json.loads((BACKUP/'snapshot.json').read_bytes())['gpt']['sda']
size=len(primary)//B+struct.unpack_from('<Q',mirror,len(mirror)-B+48)[0]
proposal=plan(primary,mirror,size,reference)
for k in (510,B+16,B*2+32):
    bad=bytearray(primary); bad[k]^=1
    try: plan(bad,mirror,size,reference)
    except ValueError: continue
    raise ValueError('Accepted corrupt GPT')
parts=proposal['partitions']
if sum(x['bytes'] for x in parts[1:])!=128<<30: raise ValueError('Wrong capacity')
for a,b in zip(parts,parts[1:]):
    if a['last_lba']+1!=b['first_lba']: raise ValueError('Gap or overlap')
entries=bytearray(primary[B*2:B*3])
for i,item in enumerate(parts,14):
    off=i*128
    if i!=14:
        # Dummy GUIDs. No real partition identity is generated or installed.
        entries[off:off+16]=uuid.UUID('0fc63daf-8483-4772-8e79-3d69d8477de4').bytes_le
        entries[off+16:off+32]=uuid.uuid4().bytes_le
        name=item['name'].encode('utf-16le'); entries[off+56:off+56+len(name)]=name
    struct.pack_into('<QQ',entries,off+32,item['first_lba'],item['last_lba'])
if entries[:14*128+40]!=primary[2*B:2*B+14*128+40]: raise ValueError('Unexpected change')
with tempfile.NamedTemporaryFile(dir='/tmp') as disk:
    disk.truncate(size*B)
    for blob,at,header,table in [(primary,0,B,2*B),(mirror,size-5,4*B,0)]:
        data=bytearray(blob);data[table:table+B]=entries
        struct.pack_into('<I',data,header+88,zlib.crc32(entries))
        struct.pack_into('<I',data,header+16,0)
        struct.pack_into('<I',data,header+16,zlib.crc32(data[header:header+92]))
        disk.seek(at*B);disk.write(data);disk.flush()
    result=subprocess.run(['fdisk','-b','4096','-l','-o','Start,End,Name',disk.name],capture_output=True,text=True,check=True)
    if result.stderr: raise ValueError(result.stderr)
    rows=[line.split() for line in result.stdout.splitlines()]
    for p in parts:
        row=[str(p['first_lba']),str(p['last_lba']),p['name']]
        if rows.count(row)!=1: raise ValueError(result.stdout)
        print(*row)
    print('PASS sparse 4K GPT geometry only')
