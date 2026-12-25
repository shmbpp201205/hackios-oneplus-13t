"""Save boot components and check partition geometry. All device commands read only."""
from pathlib import Path
import argparse
import hashlib
import json
import subprocess
import struct
import zlib

ROOT = Path(__file__).resolve().parents[1]
FW = ROOT / "PKX110-Coloros15.0.2.101CN01"
BACKUP = ROOT / "private" / "before"
PARTS = ("boot", "init_boot", "vendor_boot", "dtbo", "vbmeta", "vbmeta_vendor", "vbmeta_system")


def read(command, serial):
    return subprocess.check_output(["adb", "-s", serial, "exec-out", "su", "-c", command], timeout=100)


def prop(name, serial):
    return read("getprop " + name, serial).decode().strip()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def geometry(serial):
    # Hash both GPT copies, including the meaningful portion of each entry array.
    result = {}
    for disk in ("sda", "sdb", "sdc", "sdd", "sde", "sdf"):
        block = int(read(f"cat /sys/block/{disk}/queue/logical_block_size", serial))
        size = int(read(f"cat /sys/block/{disk}/size", serial)) * 512
        if block != 4096 or size < 8 * block or size % block:
            raise ValueError(disk)
        last = size // block - 1

        def blocks(start, count):
            if not (0 <= start and 0 < count <= 256 and start + count <= last + 1):
                raise ValueError("Invalid GPT extent")
            data = read(f"dd if=/dev/block/{disk} bs={block} skip={start} count={count} 2>/dev/null", serial)
            if len(data) != count * block:
                raise ValueError("Short read")
            return data

        digests = []
        for index in (1, last):
            hdr = blocks(index, 1)
            if hdr[:8] != b"EFI PART":
                digests.append(None)
                continue
            n, crc = struct.unpack_from("<II", hdr, 12)
            at, count, width, entries_crc = struct.unpack_from("<QIII", hdr, 72)
            if not 92 <= n <= block or zlib.crc32(hdr[:16] + bytes(4) + hdr[20:n]) != crc:
                raise ValueError(f"{disk} GPT header CRC")
            if struct.unpack_from("<QQ", hdr, 24) != (index, last if index == 1 else 1):
                raise ValueError(f"{disk} GPT location")
            length = count * width
            arr = blocks(at, (length + block - 1) // block)[:length]
            if zlib.crc32(arr) != entries_crc:
                raise ValueError(f"{disk} GPT entries CRC")
            digests.append({"header": sha(hdr[:n]), "entries": sha(arr), "count": count})
        result[disk] = digests
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--serial", required=True)
    args = parser.parse_args()
    if (prop("ro.product.model", args.serial), prop("ro.product.device", args.serial),
            prop("ro.boot.prjname", args.serial), prop("ro.boot.slot_suffix", args.serial),
            read("id -u", args.serial).strip()) != ("PKX110", "OP60F5L1", "24821", "_a", b"0"):
        raise SystemExit("Unexpected phone, active slot or permissions")
    BACKUP.mkdir(parents=True, exist_ok=True)
    report = {"model": "PKX110", "slot": "_a", "build": prop("ro.build.display.id", args.serial),
              "gpt": geometry(args.serial), "parts": {}}
    for suffix in ("_a", "_b"):
        for part in PARTS:
            name = part + suffix
            device = "/dev/block/by-name/" + name
            file = BACKUP / (name + ".img")
            size = int(read("blockdev --getsize64 " + device, args.serial))
            if not 0 < size <= 128 * 1024**2:
                raise ValueError(name)
            digest = read("sha256sum " + device, args.serial).decode().split()[0]
            if not file.exists() and not args.check:
                data = read("cat " + device, args.serial)
                if len(data) != size or sha(data) != digest:
                    raise ValueError(name + " transfer mismatch")
                with file.open("xb") as out:
                    out.write(data)
            data = file.read_bytes()
            if len(data) != size or sha(data) != digest:
                raise ValueError(name + " different from backup")
            stock = (FW / (part + ".img")).read_bytes()
            match = data[:len(stock)] == stock
            report["parts"][name] = {"bytes": size, "sha256": digest, "stock_bytes": len(stock),
                                      "stock_sha256": sha(stock), "stock_prefix_matches": match}
            print(name, size, "verified", "stock prefix" if match else "differs", flush=True)
    record = BACKUP / "snapshot.json"
    if args.check or record.exists():
        if report != json.loads(record.read_text()):
            raise ValueError("Snapshot changed")
    else:
        with record.open("x") as out:
            json.dump(report, out, indent=2)
    print("GPT copies", {d: sum(bool(h) for h in g) for d, g in report["gpt"].items()})


if __name__ == "__main__":
    main()
