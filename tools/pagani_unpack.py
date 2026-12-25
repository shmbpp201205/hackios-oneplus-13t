"""Complete the two pre-extracted APFS trees in WSL without touching a device."""
import argparse
import os
import plistlib
import re
import struct
import subprocess
from pathlib import Path


def inside(root, name):
    path = root / name
    if not name or Path(name).is_absolute() or ".." in Path(name).parts:
        raise ValueError(name)
    if not path.parent.resolve().is_relative_to(root):
        raise ValueError(name)
    return path


def finish(root, log, decoder):
    root = root.resolve(strict=True)
    text = log.read_text()
    errors = [line for line in text.splitlines() if line.startswith("ERROR")]
    counts = re.findall(r"^Sub items Errors: (\d+)$", text, re.M)
    if not (counts and all(int(n) == len(errors) for n in counts)) and "Everything is Ok" not in text:
        raise ValueError(f"incomplete 7z report: {log}")
    links, files = {}, []
    for line in errors:
        if line.startswith("ERROR: Unsupported Method : "):
            files.append(inside(root, line.split(" : ", 1)[1]))
        elif line.startswith("ERROR: Dangerous link ") and "was ignored : " in line:
            name, target = line.split("was ignored : ", 1)[1].split(" : ", 1)
            where = inside(root, name)
            if not target.startswith("/") and not (where.parent / target).resolve().is_relative_to(root):
                raise ValueError(line)
            links[where] = target
        else:
            raise ValueError(line)
    expected = {}
    for path in files:
        header = Path(str(path) + ":com.apple.decmpfs")
        fork = Path(str(path) + ":com.apple.ResourceFork")
        if not path.is_file() or path.is_symlink():
            raise ValueError(str(path))
        if not header.exists() and not fork.exists() and path.stat().st_size:
            continue
        if header.is_symlink() or fork.is_symlink() or not fork.is_file():
            raise ValueError(str(path))
        magic, kind, size = struct.unpack("<4sIQ", header.read_bytes())
        if magic != b"fpmc" or kind != 14 or not 0 < size <= 2**32:
            raise ValueError(str(header))
        expected[path] = size
    names = list(expected)
    for at in range(0, len(names), 100):
        group = names[at:at + 100]
        subprocess.run([decoder, *group], check=True)
        for path in group:
            if path.stat().st_size != expected[path]:
                raise ValueError(path)
    for path, target in links.items():
        if path.is_symlink() and os.readlink(path) == target:
            continue
        if path.is_symlink() or not path.is_file() or path.stat().st_size:
            raise ValueError(f"unexpected link placeholder {path}")
        path.unlink()
        path.symlink_to(target)
    print(f"{root}: {len(links)} links, {len(files)} compressed files, {len(names)} expanded", flush=True)
    (root / ".done").touch()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("work", type=Path)
    parser.add_argument("unzbm", type=Path)
    args = parser.parse_args()
    work = args.work.resolve(strict=True)
    for plist in (work / "BuildManifest.plist", work / "rootfs/System/Library/CoreServices/SystemVersion.plist"):
        info = plistlib.loads(plist.read_bytes())
        if info["ProductBuildVersion"] != "24B119" or info["ProductVersion"] != "27.2":
            raise ValueError(plist)
        if "SupportedProductTypes" in info and "iPhone16,1" not in info["SupportedProductTypes"]:
            raise ValueError("not an iPhone 15 Pro image")
    finish(work / "rootfs", work / "rootfs-7z.log", args.unzbm)
    finish(work / "cryptex/os", work / "cryptex-7z.log", args.unzbm)
    cache = work / "cryptex/os/System/Library/Caches/com.apple.dyld"
    link = work / "dyld"
    if not link.is_symlink():
        link.symlink_to(cache.relative_to(work))
    if link.resolve() != cache or not (cache / "dyld_shared_cache_arm64e").is_file():
        raise ValueError("unexpected dyld cache path")


if __name__ == "__main__":
    main()
