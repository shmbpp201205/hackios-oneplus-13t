"""Save a QEMU ramfb screenshot, keeping blank frames distinguishable from UI."""
import hashlib
import json
from pathlib import Path
import socket
import struct
import sys
import zlib


def frame(endpoint):
    path = endpoint.with_suffix(".ppm")
    with socket.socket(socket.AF_UNIX) as client:
        client.settimeout(20)
        client.connect(str(endpoint))
        with client.makefile("rb") as stream:
            if "QMP" not in json.loads(stream.readline()):
                raise ValueError("QEMU monitor greeting missing")
            for cmd in ({"execute": "qmp_capabilities"},
                        {"execute": "screendump", "arguments": {"filename": str(path)}}):
                client.sendall(json.dumps(cmd).encode() + b"\n")
                while True:
                    reply = json.loads(stream.readline())
                    if "error" in reply:
                        raise ValueError(reply)
                    if "return" in reply:
                        break
    raw = path.read_bytes()
    fmt, size, peak, pixels = raw.split(b"\n", 3)
    width, height = map(int, size.split())
    stride, rest = divmod(len(pixels), height)
    if fmt != b"P6" or peak != b"255" or rest or stride not in (width*3, (width*3+3)&~3):
        raise ValueError("Unexpected QEMU image")
    rows = [pixels[y*stride:y*stride+width*3] for y in range(height)]
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))
    def save_png(out, step):
        scan = b"".join(b"\0" + (row if step == 1 else b"".join(row[x:x+3] for x in range(0, len(row), 3*step)))
                        for row in rows[::step])
        header = struct.pack(">IIBBBBB", (width+step-1)//step, (height+step-1)//step, 8, 2, 0, 0, 0)
        out.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) +
                        chunk(b"IDAT", zlib.compress(scan, 3)) + chunk(b"IEND", b""))
    save_png(path.with_suffix(".png"), 1)
    save_png(path.with_suffix(".small.png"), 3)
    print(path, width, height, "sampled colors", len(set(row[i:i+3] for row in rows for i in range(0,width*3,303))),
          "sha256", hashlib.sha256(raw).hexdigest())


if __name__ == "__main__":
    frame(Path(sys.argv[1]).resolve())
