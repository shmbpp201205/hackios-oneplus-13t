"""Build a temporary combined v4 kernel for PKX110 slot A. No device writes."""
import os, struct, subprocess, tempfile, gzip, hashlib, json, zlib
from pathlib import Path
from pagani_pack import project, image
from Library import OcAvbLib as avb
base=project/'private/ios27-24B119/build'
out=base/'full-128/dual-lab'
stock=project/'private/before/boot_a.img'
trial=base/'dsu-gx-adaptive/pagani-dsu-ro.img'
mode=os.getenv('PKX_STAGE','lab')
if mode not in ('lab','direct','fastcrc','resources'): raise ValueError(mode)
full=mode!='lab'
if full:
    out=out.with_name('dual-'+mode)
    trial=out/'dual-lab-300s.img'
sha=lambda data:hashlib.sha256(data).hexdigest()
M=1<<20

def build():
    a=stock.read_bytes(); b=trial.read_bytes()
    assert sha(a)=='930e1ee6bec213badada861888db16f57c65697486f58c8a513cf7da6127f573'
    if full: assert sha(b)==json.loads((out/"lab.json").read_bytes())["sha256"]
    else: assert sha(b)=='4b2cba415e336964a12eabe7d917cfb11d071dc3950840f2ba334f8e107becff'
    assert image.header_version(a)==4 and not any(a[44:4096])
    size,ramdisk=struct.unpack_from('<II',a,8)
    assert not ramdisk
    linux=a[4096:4096+size]
    duet=zlib.decompress(b[2048:],31)
    assert duet[64:68]==b'ODCF' and (('PAGANI-TRIAL pkx-'+mode+'-128').encode() if full else b'PAGANI-TRIAL 907b3e1253f3') in duet
    for k in (linux,duet):
        assert k[56:60]==b'ARMd' and struct.unpack_from('<Q',k,8)[0]==0 and struct.unpack_from('<Q',k,24)[0]==10
    offset=2*M
    other=offset+((max(size,struct.unpack_from('<Q',linux,16)[0])+2*M-1)//(2*M))*2*M
    end=other+max(len(duet),struct.unpack_from('<Q',duet,16)[0]); assert end<128*M
    with tempfile.TemporaryDirectory() as folder:
        tmp=Path(folder)
        for key in ('S','c'):
            subprocess.run(['clang','--target=aarch64-none-elf','-ffreestanding','-fno-builtin','-fno-stack-protector','-mgeneral-regs-only','-mstrict-align','-Oz','-Wall','-Wextra','-Werror',f'-DIMAGE_SIZE={end}',f'-DANDROID_MIB={offset//M}',f'-DDUET_MIB={other//M}','-c',project/('tools/pagani_select.'+key),'-o',tmp/key],check=True)
        (tmp/'entry.ld').write_text('SECTIONS { . = 0; .text : { *(.text.head) *(.text*) *(.rodata*) } }')
        subprocess.run(['ld.lld','-T',tmp/'entry.ld','--oformat=binary',tmp/'S',tmp/'c','-o',tmp/'selector'],check=True)
        selector=(tmp/'selector').read_bytes()
    assert len(selector)<4096 and struct.unpack_from('<Q',selector,16)[0]==end
    raw=selector.ljust(offset,b'\0')+linux
    raw=(raw.ljust(other,b'\0')+duet).ljust(end,b'\0')
    kernel=gzip.compress(raw,6,mtime=0)
    head=bytearray(a[:4096]);struct.pack_into('<I',head,8,len(kernel))
    marker='pkx.selector='+sha(selector)[:12]
    head[44:44+len(marker)]=marker.encode()
    attrs=avb.read_footer(a)
    data=avb.hash_footer(bytes(head)+kernel,len(a),attrs['properties'],attrs['kernel_cmdline'])
    check=gzip.decompress(data[4096:4096+len(kernel)])
    assert len(data)==len(a) and check==raw and check[offset:offset+size]==linux and check[other:other+len(duet)]==duet
    receipt=dict(sha256=sha(data),entry=sha(selector),marker=marker,android=offset,openduet=other,raw=end,compressed=len(kernel),source=sha(b))
    (out/'select-v4.img').write_bytes(data)
    (out/'select-v4.json').write_text(json.dumps(receipt,indent=2))
    print(receipt)
if __name__=='__main__':build()
