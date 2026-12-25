"""Validate the original D83 corecrypto POST and the local HakiOS build's POST."""
import hashlib
import hmac
import json
import os
from pathlib import Path
import plistlib
import struct
import subprocess
import tempfile


def digest_sections(cache):
    main = cache / "dyld_shared_cache_arm64e"
    head = main.read_bytes()
    if not head.startswith(b"dyld_v1") or b"arm64e" not in head[:16]:
        raise ValueError(main)
    offset, count = struct.unpack_from("<II", head, 0x1c0)
    addresses = set()
    for i in range(count):
        addr, _, _, path, _ = struct.unpack_from("<QQQII", head, offset + i*32)
        if head.startswith(b"/usr/lib/system/libcorecrypto.dylib\0", path):
            addresses.add(addr)
    address, = addresses
    for file in sorted(cache.glob(main.name + "*")):
        if file.suffix in (".symbols", ".atlas"):
            continue
        with file.open("rb") as src:
            buf = src.read(32768)
        start, mappings = struct.unpack_from("<II", buf, 16)
        for n in range(mappings):
            va, length, base = struct.unpack_from("<QQQ", buf, start + n*32)
            if not va <= address < va + length:
                continue
            data = file.read_bytes()
            pos = address - va + base
            if data[pos:pos+4] != b"\xcf\xfa\xed\xfe":
                raise ValueError("unexpected Mach-O")
            cmds = struct.unpack_from("<I", data, pos+16)[0]
            pos += 32
            sections = {}
            for _ in range(cmds):
                cmd, size = struct.unpack_from("<II", data, pos)
                if cmd == 25:
                    for i in range(struct.unpack_from("<I", data, pos+64)[0]):
                        sect, seg, location, size_bytes = struct.unpack_from("<16s16sQQ", data, pos+72+80*i)
                        name = sect.rstrip(b"\0")
                        if seg.rstrip(b"\0") == b"__TEXT" and name in (b"__text", b"__fips_hmacs"):
                            if name in sections or not va <= location < location+size_bytes <= va+length:
                                raise ValueError(name)
                            sections[name] = (location - va + base, size_bytes)
                pos += size
            at, size = sections[b"__text"]
            slot, width = sections[b"__fips_hmacs"]
            if width != 32 or max(slot+width, at+size) > len(data):
                raise ValueError("unexpected POST field")
            return file, slot, data[slot:slot+width], hmac.digest(b"\0", data[at:at+size], "sha256")
    raise ValueError("missing image mapping")


def main():
    work = Path("/tmp/ios27-24B119")
    orig, built = work / "dyld", work / "dyld-strip"
    info = plistlib.loads((work / "BuildManifest.plist").read_bytes())
    if info["SupportedProductTypes"] != ["iPhone16,1"] or info["ProductBuildVersion"] != "24B119":
        raise ValueError("unexpected device or build")
    original, offset, stored, computed = digest_sections(orig)
    if not hmac.compare_digest(stored, computed):
        raise ValueError("original self-test digest mismatch")
    local, local_slot, previous, updated = digest_sections(built)
    if (original.name, offset) != (local.name, local_slot) or previous not in (stored, updated):
        raise ValueError("unknown local cache")
    if previous != updated:
        if local.stat().st_nlink != 1 or local.is_symlink():
            raise ValueError("refusing to change a linked image")
        with tempfile.TemporaryDirectory(dir=work) as temp:
            tmp = Path(temp) / local.name
            data = bytearray(local.read_bytes())
            data[offset:offset+32] = updated
            tmp.write_bytes(data)
            tmp.chmod(local.stat().st_mode & 0o777)
            subprocess.run([work / "bin/pacstrip", "resign", tmp], check=True)
            os.replace(tmp, local)
    _, _, after, expected = digest_sections(built)
    if not hmac.compare_digest(after, expected) or expected != updated:
        raise ValueError("local self-test digest mismatch")
    record = dict(build="24B119", device="iPhone16,1", subcache=local.name, post_offset=offset,
                  original_verified=True, local_verified=True, sha256=hashlib.sha256(local.read_bytes()).hexdigest())
    (work/"cache-verified.json").write_text(json.dumps(record, indent=2)+"\n")
    print(record)


if __name__ == "__main__":
    main()
