"""Read only. Archive actual PKX110 LUN0 GPT blocks and calculate a 128 GiB layout."""
import json, struct, sys, zlib
from snapshot import BACKUP, read, sha, prop

B=4096
M=256

def plan(head,tail,size,reference):
    if size!=124186624 or len(head)!=6*B or len(tail)!=5*B or head[510:512]!=b'\x55\xaa':
        raise ValueError('Unexpected disk')
    entries=head[2*B:3*B]
    if entries!=tail[:B]: raise ValueError('GPT copies differ')
    for i,h in enumerate([head[B:2*B],tail[-B:]]):
        table=struct.unpack_from('<QIII',h,72)
        n,crc=struct.unpack_from('<II',h,12)
        if (h[:8]!=b'EFI PART' or n!=92 or sha(h[:n])!=reference[i]['header'] or
            sha(entries)!=reference[i]['entries'] or zlib.crc32(h[:16]+bytes(4)+h[20:n])!=crc or
            table!=((size-5 if i else 2),32,128,zlib.crc32(entries))): raise ValueError('GPT mismatch')
    if any(entries[15*128:]): raise ValueError('Unexpected partition')
    data=entries[14*128:15*128]
    first,last=struct.unpack_from('<QQ',data,32)
    if data[56:].decode('utf-16le').rstrip('\0')!='userdata' or (first,last)!=(4020972,124186618):
        raise ValueError((first,last))
    end=(last+1)//M*M
    start=end-128*1024*M
    ranges=[('userdata',first,start),('darwin',start,start+24*1024*M),
            ('darwin_var',start+24*1024*M,end-32*M),('darwin_nvram',end-32*M,end)]
    if not all(first<=a<b<=last+1 and b%M==0 for _,a,b in ranges): raise ValueError('Invalid layout')
    return dict(status='offline proposal only',block_bytes=B,alignment_gap_bytes=(last+1-end)*B,
                partitions=[dict(name=k,first_lba=a,last_lba=b-1,bytes=(b-a)*B) for k,a,b in ranges])

if __name__=='__main__':
    serial=sys.argv[1]
    if prop('ro.product.model',serial)!='PKX110' or prop('ro.boot.slot_suffix',serial)!='_a': raise ValueError('Device')
    size=int(read('cat /sys/block/sda/size',serial))//8
    if size!=124186624 or int(read('cat /sys/block/sda/queue/logical_block_size',serial))!=B: raise ValueError('Size')
    chunks=[read(f'dd if=/dev/block/sda bs=4096 skip={a} count={n} 2>/dev/null',serial) for a,n in [(0,6),(size-5,5)]]
    ref=json.loads((BACKUP/'snapshot.json').read_bytes())['gpt']['sda']
    report=plan(*chunks,size,ref)
    dest=BACKUP/'dual128'
    dest.mkdir(exist_ok=True)
    for name,blob in zip(['primary.bin','secondary.bin','plan.json'],chunks+[json.dumps(report,indent=2).encode()]):
        p=dest/name
        if not p.exists():
            with p.open('xb') as f: f.write(blob)
        if p.read_bytes()!=blob: raise ValueError(name)
    print(json.dumps(report,indent=2))
