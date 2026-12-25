"""Choose the smaller of two compatible zlib encoders for a RAM APFS.

All input and output stays local. Keep APFS's ordinary 64 KiB decmpfs
pieces. Independently decode and compare each block before accepting it.
"""
import ctypes as c
from pathlib import Path
import os
import sys
import zlib
import hashlib
import subprocess
import tempfile
import shutil

lib=c.CDLL("libdeflate.so.0")
lib.libdeflate_alloc_compressor.restype=c.c_void_p
lib.libdeflate_alloc_compressor.argtypes=(c.c_int,)
lib.libdeflate_zlib_compress.restype=c.c_size_t
lib.libdeflate_zlib_compress.argtypes=(c.c_void_p,c.c_char_p,c.c_size_t,c.c_void_p,c.c_size_t)
lib.libdeflate_free_compressor.argtypes=(c.c_void_p,)
lib.libdeflate_free_compressor.restype=None


def shorter(chunk,cache=None):
    if len(chunk)<1024:
        return zlib.compress(chunk,9)
    key=cache/hashlib.sha256(chunk).hexdigest() if cache else None
    if key and key.is_file():
        saved=key.read_bytes()
        if zlib.decompress(saved)==chunk:
            return saved
        raise ValueError("Local compression cache mismatch")
    standard=zlib.compress(chunk,9)
    encoder=lib.libdeflate_alloc_compressor(12)
    if not encoder:
        raise MemoryError("libdeflate")
    try:
        buf=c.create_string_buffer(len(standard))
        n=lib.libdeflate_zlib_compress(encoder,chunk,len(chunk),buf,len(buf))
        result=buf.raw[:n] if n and n<len(standard) else standard
    finally:
        lib.libdeflate_free_compressor(encoder)
    if zlib.decompress(result)!=chunk:
        raise ValueError("Nonidentical decompressed resource")
    if key:
        tmp=key.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_bytes(result)
        os.replace(tmp,key)
    return result


def measure():
    from concurrent.futures import ThreadPoolExecutor
    base=Path("/tmp/ios27-24B119")
    files=list((base/"rootfs/System/Library/Frameworks/MetalPerformanceShaders.framework/Frameworks").glob("MPS*/default.metallib"))
    files=[f for f in files if f.parent.name in ("MPSCore.framework","MPSImage.framework","MPSFunctions.framework")]
    files+=list((base/"rootfs/System/Library/PrivateFrameworks/RenderBox.framework").glob("*.metallib"))
    files+=[base/"rootfs/System/Library/PrivateFrameworks/FontServices.framework/CorePrivate/PingFangUI.ttc",
            base/"graphics-k90/metal.JPsggLvt/lib/libannibaleair.dylib"]
    total=0
    with ThreadPoolExecutor(max_workers=4) as pool:
        for path in files:
            data=path.read_bytes()
            blocks=[data[i:i+65536] for i in range(0,len(data),65536*12)]
            sizes=[len(zlib.compress(b,9))-len(out) for b,out in zip(blocks,pool.map(shorter,blocks))]
            estimate=int(sum(sizes)*len(data)/len(blocks)/65536)
            total+=estimate
            print(path.parent.name,path.name,estimate,flush=True)
    print("estimated savings",total)


def compact(block):
    cache=Path(os.environ["PKX_DEFLATE_CACHE"])
    return shorter(block,cache)


def pack(args):
    # Use an isolated scratch directory shared by the phone and QEMU
    # builds. No global monkey patch of zlib or change to the APFS layout.
    src=Path("tools/apfs/mkapfs.py").resolve(strict=True)
    candidate=Path(args[0]).resolve(strict=True)
    if candidate.parent!=Path("/dev/shm")/("pagani-24B119-"+str(os.getuid())):
        raise ValueError("This compression profile is for RAM builds only")
    cache=candidate/"deflate"
    cache.mkdir(exist_ok=True,mode=0o700)
    if cache.resolve(strict=True)!=cache or cache.stat().st_mode&0o077:
        raise ValueError("Untrusted RAM build directory")
    text=src.read_text()
    assert text.count("zlib.compress(chunk, 9)")==1 and text.count("zlib.compress(content, 9)")==1
    text=text.replace("import zlib\n","import zlib\nfrom pagani_zlib import compact\n")
    text=text.replace("zlib.compress(chunk, 9)","compact(chunk)").replace("zlib.compress(content, 9)","compact(content)")
    with tempfile.TemporaryDirectory(dir=candidate) as directory:
        program=Path(directory)/src.name
        program.write_text(text)
        shutil.copy2(__file__,program.parent/"pagani_zlib.py")
        env=dict(os.environ,PKX_DEFLATE_CACHE=str(cache))
        subprocess.run([sys.executable,"-B",program,*args[1:]],env=env,check=True)


if __name__=="__main__":
    if sys.argv[1:]==["measure"]: measure()
    else: pack(sys.argv[1:])
