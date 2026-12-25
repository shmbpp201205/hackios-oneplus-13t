"""Decode the guest's exact RGB222 or greyscale samples from a verified RAM log."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import zlib


def png(rows, scale):
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))
    h = len(rows) * scale
    w = len(rows[0]) * scale
    scan = b"".join((b"\0" + b"".join(rgb * scale for rgb in row)) * scale for row in rows)
    header = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) +
            chunk(b"IDAT", zlib.compress(scan, 9)) + chunk(b"IEND", b""))


def decode(text):
    color = "FC0|" in text or "FC1|" in text
    if color:
        width, height, tag = 76, 165, "FC"
        alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
        lut = [bytes(((v >> 4) * 85, ((v >> 2) & 3) * 85, (v & 3) * 85)) for v in range(64)]
    else:
        width, height, tag = 51, 110, "FB"
        alphabet = " .:-=+*#%@"
        lut = [bytes([round(v * 255 / 9)]) * 3 for v in range(10)]
    rows = {}
    for match in re.finditer(tag + r"([0-9]{1,3})\|([" + re.escape(alphabet) +
                             "]{" + str(width) + r"})\|", text):
        y = int(match[1])
        if y >= height or y in rows and rows[y] != match[2]:
            raise ValueError("Contradictory framebuffer rows")
        rows[y] = match[2]
    missing = sorted(set(range(height)) - set(rows))
    if missing:
        raise ValueError(f"Missing {len(missing)} rows, starting at {missing[0]}")
    return [[lut[alphabet.index(c)] for c in rows[y]] for y in range(height)]


def save(folder):
    trial = json.loads((folder / "manifest.json").read_text())["trial_id"]
    data = (folder / "verified.txt").read_bytes()
    text = data.decode(errors="replace")
    if (set(re.findall(r"PAGANI-TRIAL ([0-9a-f]{12})", text)) != {trial}
            or "Matched trial " + trial not in (folder / "events.log").read_text()):
        raise ValueError("Unverified trial")
    rows = decode(text)
    record = dict(trial=trial, log_sha256=hashlib.sha256(data).hexdigest(),
                  width=len(rows[0]), height=len(rows), distinct=len({c for row in rows for c in row}),
                  source="HakiOS guest framebuffer samples only, not a camera or panel measurement.")
    for scale, name in ((1, "samples"), (4, "preview")):
        (folder / (name + ".png")).write_bytes(png(rows, scale))
    (folder / "preview.json").write_text(json.dumps(record, indent=2) + "\n")
    print(record)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    save(parser.parse_args().folder)
