#!/usr/bin/env python3
"""Validate a public source checkout without running device or integration scripts."""
import ast
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
MODULES = {
    "external/oneplus-13t-adreno-gpu": "9ea4bdefe082726c1bcc5401aec1430af3694634",
    "external/oneplus-13t-metal-driver": "821b06f59e5fdfbca6c5a573038e442649cd9ba2",
}
REQUIRED = (
    "tools/pagani_build.sh", "tools/pagani_pack.py", "tools/pagani_metal_overlay.py",
    "tools/pagani_gpu_overlay.py", "tools/pagani_stage.py", "tools/snapshot.py",
    "src/hakios/arch/arm64/boot/src/pagani.h",
    "src/hakios/kernel/build-hakios27.sh", "src/hakios/boot/opencore/Platform/OpenDuet/OpenDuet.c",
    "src/kernel-dawn/bsd/dev/adreno8/adreno8.c", "src/kernel-dawn/iokit/Kernel/AnnibaleGPU.cpp",
    "src/dawn-phone.c", "src/dawn-init-dual.c", "patches/xnu-12377-base.patch",
    "docs/BUILD.md", "docs/STATUS.md", "NOTICE.md",
)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def update_manifest():
    metadata = ROOT / "src/hakios-manifest.json"
    data = json.loads(metadata.read_text())
    for rel in data["files"]:
        data["files"][rel] = digest(ROOT / "src/hakios" / rel)
    metadata.write_bytes((json.dumps(data, indent=2) + "\n").encode())
    records = subprocess.check_output(["git", "-C", str(ROOT), "ls-files", "--stage", "-z"])
    rows = []
    for record in records.split(b"\0"):
        if not record:
            continue
        header, raw_name = record.split(b"\t", 1)
        mode, _, stage = header.split()
        rel = raw_name.decode("utf-8")
        if stage != b"0":
            raise ValueError("Resolve index conflicts before updating the manifest")
        if mode == b"160000" or rel == "SOURCE_MANIFEST.sha256":
            continue
        rows.append((rel, digest(ROOT / rel)))
    (ROOT / "SOURCE_MANIFEST.sha256").write_bytes(
        "".join(f"{value}  {rel}\n" for rel, value in sorted(rows)).encode()
    )
    print(f"Updated {len(rows)} source entries; stage the two manifest files with your changes.")


def main():
    if sys.argv[1:] == ["--update-manifest"]:
        update_manifest()
        return
    if sys.argv[1:]:
        raise SystemExit("Usage: source_audit.py [--update-manifest]")
    errors = []
    for rel in REQUIRED:
        if not (ROOT / rel).is_file():
            errors.append("Missing required source: " + rel)
    manifest = json.loads((ROOT / "src/hakios-manifest.json").read_text())
    for rel, expected in manifest["files"].items():
        path = ROOT / "src/hakios" / rel
        if not path.is_file() or digest(path) != expected:
            errors.append("HakiOS source mismatch: " + rel)
    for rel, expected in MODULES.items():
        module = ROOT / rel
        if not (module / ".git").exists():
            errors.append("Missing submodule; run git submodule update --init --recursive: " + rel)
            continue
        actual = subprocess.check_output(["git", "-C", str(module), "rev-parse", "HEAD"], text=True).strip()
        if actual != expected:
            errors.append("Unexpected submodule commit: " + rel)
    count = 0
    for path in sorted((ROOT / "tools").glob("*.py")):
        try:
            ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
            count += 1
        except SyntaxError as exc:
            errors.append(str(exc))
    listing = ROOT / "SOURCE_MANIFEST.sha256"
    if not listing.is_file():
        errors.append("Missing SOURCE_MANIFEST.sha256")
    else:
        for line in listing.read_text().splitlines():
            expected, rel = line.split("  ", 1)
            path = ROOT / rel
            if not path.is_file() or digest(path) != expected:
                errors.append("Published source mismatch: " + rel)
    if errors:
        print("\n".join(errors), file=sys.stderr)
        raise SystemExit(1)
    print(f"PASS {len(manifest['files'])} HakiOS files, {count} Python sources, two pinned submodules and source manifest")
    print("This check does not establish a complete OS build or a successful device boot.")


if __name__ == "__main__":
    main()
