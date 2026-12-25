"""Exercise actual AArch64 instructions against the phone DT and simulated keys."""
import sys,struct,json,gzip,hashlib
from pathlib import Path
lab=Path(__file__).resolve().parents[1]/'private/ios27-24B119/build/full-128/dual-lab'
sys.path.insert(0,str(lab/'emu-deps'))
from unicorn import Uc,UC_ARCH_ARM64,UC_MODE_ARM,UC_HOOK_MEM_READ,UC_HOOK_CODE
from unicorn.arm64_const import UC_ARM64_REG_X0,UC_ARM64_REG_SP,UC_ARM64_REG_PC

def verify(source=lab):
    meta=json.loads((source/'select-v4.json').read_bytes()); data=(source/'select-v4.img').read_bytes()
    assert hashlib.sha256(data).hexdigest()==meta['sha256']
    raw=gzip.decompress(data[4096:4096+struct.unpack_from('<I',data,8)[0]])
    board=(lab/'live.dtb').read_bytes()
    for case in ['normal','held','press','bounce','wrong-model','bad-gpio','bad-mux','late','unstable','wrong-clock']:
        base=0xa8000000; dt=0xb5600000; gpio=0xf161000
        u=Uc(UC_ARCH_ARM64,UC_MODE_ARM)
        u.mem_map(base,65536);u.mem_write(base,raw[:4096]);u.mem_map(dt,0x200000)
        u.mem_write(dt,board if case!='wrong-model' else board.replace(b'pagani',b'foobar'))
        for target in ('android','openduet'):u.mem_map(base+meta[target],4096)
        u.mem_map(gpio,4096);u.reg_write(UC_ARM64_REG_X0,dt);u.reg_write(UC_ARM64_REG_SP,0xb5000000)
        samples=[]; ticks=[]
        def read(uc,kind,addr,n,value,ctx):
            i=len(samples)
            if addr==gpio: val=0x200 if case=='bad-mux' or (case=='unstable' and i>=30) else 0
            else:
                val={'normal':1,'bounce':i%2,'late':int(i<115),'bad-gpio':0xffffffff,'held':0}.get(case,int(i>=35))
                samples.append(val)
            uc.mem_write(addr,struct.pack('<I',val))
        def instruction(uc,pc,n,ctx):
            if pc>=base+65536: uc.emu_stop();return
            code=struct.unpack_from('<I',raw,pc-base)[0]
            mrs=code&~31
            if mrs in (0xd53be000,0xd53be040):
                if mrs==0xd53be040: ticks.append(1)
                val=len(ticks)*192000 if mrs==0xd53be040 else (1 if case=='wrong-clock' else 19200000)
                uc.reg_write(UC_ARM64_REG_X0+(code&31),val);uc.reg_write(UC_ARM64_REG_PC,pc+4)
        u.hook_add(UC_HOOK_MEM_READ,read,begin=gpio,end=gpio+7);u.hook_add(UC_HOOK_CODE,instruction)
        u.emu_start(base,base+meta['raw'],count=100000)
        pc=u.reg_read(UC_ARM64_REG_PC)
        assert pc==base+meta['openduet' if case=='press' else 'android'],(case,hex(pc),len(samples))
        assert [u.reg_read(UC_ARM64_REG_X0+i) for i in range(4)]==[dt,0,0,0] and u.reg_read(UC_ARM64_REG_SP)==0xb5000000
        print(case,hex(pc),len(samples))
if __name__=='__main__':verify()
