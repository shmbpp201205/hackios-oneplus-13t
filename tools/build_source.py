#!/usr/bin/env python3
"""Build published source components in a fresh Linux directory. No device I/O."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import importlib
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
APPLE_COMMIT = "ac9718fb1af618d5ce8678d0dc6e8a58f252216f"


def run(args, **kwargs):
    subprocess.run([str(x) for x in args], check=True, **kwargs)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def copy_core(work):
    core = work / "hakios"
    if not core.exists():
        shutil.copytree(ROOT / "src/hakios", core)
    manifest = json.loads((ROOT / "src/hakios-manifest.json").read_text())
    for rel, expected in manifest["files"].items():
        if digest(core / rel) != expected:
            raise ValueError(f"Source mismatch: {core / rel}; use a new work directory")
    for rel in json.loads((ROOT / "src/hakios-executables.json").read_text()):
        (core / rel).chmod(0o755)
    return core


def shim(args):
    core = copy_core(args.work)
    sys.path.insert(0, str(core / "boot/opencore"))
    duet = importlib.import_module("Library.OcDuetLib")
    dest = args.work / "OpenDuet-pagani-ro.bin"
    duet.FLAGS.append("-DHAKIOS_PAGANI_ONLY")
    duet.build(dest)
    print(json.dumps({"component": str(dest), "sha256": digest(dest),
                      "bootable_system_image": False}, indent=2))


def kernel(args):
    core = copy_core(args.work)
    xnu, deps = args.work / "xnu", args.work / "deps"
    if not xnu.exists():
        run(["git", "init", "-q", xnu])
        run(["git", "-C", xnu, "fetch", "--depth", "1", args.xnu_origin, APPLE_COMMIT])
        run(["git", "-C", xnu, "checkout", "--detach", "FETCH_HEAD"])
        patch = ROOT / "patches/xnu-12377-base.patch"
        run(["git", "-C", xnu, "apply", "--check", patch])
        run(["git", "-C", xnu, "apply", "--whitespace=nowarn", patch])
        (xnu / ".pagani-source-prepared").write_text(digest(patch) + "\n")
    actual = subprocess.check_output(["git", "-C", xnu, "rev-parse", "HEAD"],
                                     text=True).strip()
    if actual != APPLE_COMMIT or (xnu / ".pagani-source-prepared").read_text().strip() != digest(ROOT / "patches/xnu-12377-base.patch"):
        raise ValueError("Unexpected XNU checkout; use a new work directory")
    deps.mkdir(exist_ok=True)
    env = dict(os.environ, XNU_SRC=str(xnu), XNUDEPS=str(deps),
               DARWIN_SDK=str(args.sdk), XNU_CLANG_DIR=str(args.llvm),
               TOOLCHAIN="llvm", JOBS=str(args.jobs))
    # Optional reuse is restricted to external SDKs, source libraries and host tools.
    # No previously compiled kernel, kernel objects or generated driver sources.
    if args.stage1:
        prereq = args.work / "prerequisites"
        prereq.mkdir(exist_ok=True)
        link = prereq / "xnu-deps"
        if not link.exists():
            link.symlink_to(args.stage1, target_is_directory=True)
        env["DARWIN_RENOIR"] = str(prereq)
    if args.macos26_sdk and not (deps / "MacOSX26.5.sdk").exists():
        (deps / "MacOSX26.5.sdk").symlink_to(args.macos26_sdk, target_is_directory=True)
    run(["bash", core / "kernel/build-hakios27.sh", f"-j{args.jobs}"], env=env)
    integrate(args, xnu, deps, env)


def integrate(args, xnu, deps, env):
    """Use build-generated flags for the checked-in Dawn driver snapshot."""
    obj = xnu / "BUILD/obj/DEVELOPMENT_ARM64_BCM2837"
    tree = ROOT / "src/kernel-dawn"
    out = args.work / "dawn"
    out.mkdir(exist_ok=True)
    env = dict(env, PATH=str(deps / "host/bin") + ":" + str(args.llvm) + ":" + env["PATH"])
    specials = {
        "loader_return": "osfmk", "kern_exit": "bsd", "apfs_rw": "bsd",
        "apfs_w": "bsd", "apfs_vnops": "bsd", "ufs": "bsd",
        "vm_pageout": "osfmk", "arm_vm_init": "osfmk", "zalloc": "osfmk",
    }
    sources = sorted(tree.rglob("*.c")) + sorted(tree.rglob("*.cpp"))
    sources.append(xnu / "iokit/Kernel/BoardGPU.cpp")
    if len({p.stem for p in sources}) != len(sources):
        raise ValueError("Duplicate compilation output names")

    def compile_one(src):
        template = "iokit/DEVELOPMENT/MiniIOMobileFramebuffer.cpo.json" if src.suffix == ".cpp" else "bsd/DEVELOPMENT/adreno.o.json"
        if src.stem in specials:
            template = f"{specials[src.stem]}/DEVELOPMENT/{src.stem}.o.json"
        entry = json.loads((obj / template).read_text().strip().rstrip(","))
        cmd = entry["arguments"].copy()
        cmd[cmd.index(entry["file"])] = str(src)
        cmd[cmd.index("-o") + 1] = str(out / (src.stem + ".o"))
        for flag in ("-MF", "-MJ", "-MT", "-MQ", "-dependency-file", "-serialize-diagnostics"):
            while flag in cmd:
                index = cmd.index(flag)
                del cmd[index:index + 2]
        cmd = [v for v in cmd if v not in ("-MD", "-MMD", "-MP")]
        for include in (tree / "bsd", xnu / "iokit/Kernel", xnu / "bsd/dev/board", tree):
            cmd.append("-I" + str(include))
        cmd += ["-DPAGANI_ENDURANCE=1", "-DPAGANI_GX_BATTERY=1", "-DPAGANI_KEYS=1"]
        if src.name == "pagani_touch.c":
            cmd += ["-DPAGANI_LANGUAGE=1"]
        if src.stem in ("apfs_w", "apfs_vnops"):
            cmd += ["-I" + str(xnu / "bsd/miscfs/apfs")]
        for name, folder in (("vm_pageout", "vm"), ("arm_vm_init", "arm64"), ("zalloc", "kern")):
            if src.stem == name:
                cmd += ["-I" + str(xnu / "osfmk" / folder)]
        if src.parent != tree:
            cmd += ["-Dannibale_image_file=hakios_image_file", "-Dannibale_tl=hakios_tl",
                    "-Dgpu_log=pagani_gpu_log", "-Dgpu_va=pagani_gpu_va"]
        if src.name == "BoardGPU.cpp":
            cmd += ["-DMiniIOSurfaceDrawn=LegacyMiniIOSurfaceDrawn"]
        result = subprocess.run(cmd, cwd=entry["directory"], env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        return src.name, result.returncode, result.stdout

    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        results = list(pool.map(compile_one, sources))
    (out / "compile.log").write_text("\n".join(f"{name}: {code}\n{text}" for name, code, text in results))
    errors = [name for name, code, _ in results if code]
    if errors:
        raise RuntimeError(f"Compilation failed: {errors}; see {out / 'compile.log'}")
    entries = (obj / "link.filelist").read_text().splitlines()
    removed = {
        "bsd/DEVELOPMENT/apfs_rw.o", "bsd/DEVELOPMENT/apfs_w.o", "bsd/DEVELOPMENT/apfs_vnops.o",
        "bsd/DEVELOPMENT/ufs.o", "osfmk/DEVELOPMENT/loader_return.o", "bsd/DEVELOPMENT/kern_exit.o",
        "osfmk/DEVELOPMENT/vm_pageout.o", "osfmk/DEVELOPMENT/arm_vm_init.o", "osfmk/DEVELOPMENT/zalloc.o",
        "iokit/DEVELOPMENT/MiniIOMobileFramebuffer.cpo", "bsd/DEVELOPMENT/drivers.o",
        "bsd/DEVELOPMENT/board.o", "bsd/DEVELOPMENT/thermal.o", "iokit/DEVELOPMENT/BoardGPU.cpo",
    }
    for rel in removed:
        entries.remove(str(obj / rel))
    entries += [str(out / (src.stem + ".o")) for src in sources]
    listing = out / "link.filelist"
    listing.write_text("\n".join(entries) + "\n")
    cmd = shlex.split((obj / ".LDFLAGS").read_text().rstrip("\0\n"))
    if cmd[0] != "xnu-clang++" or cmd[-1] != "-lcc_kext":
        raise ValueError("Unexpected link command")
    cmd[0] = str(deps / "host/bin/xnu-clang++")
    unstripped = out / "xnu-pagani-a830.unstripped"
    cmd = cmd[:-1] + ["-filelist", str(listing), "lastkerneldataconst.o",
                     "lastkernelconstructor.o", "nonlto.o", "version.o",
                     "-o", str(unstripped), cmd[-1]]
    cmd += shlex.split((obj / "mach.development.bcm2837.link/mach.development.bcm2837.linkarchives").read_text())
    with (out / "link.log").open("w") as log:
        run(cmd, cwd=obj, env=env, stdout=log, stderr=subprocess.STDOUT)
    dest = out / "xnu-pagani-a830.kernel"
    run([deps / "host/bin/strip", "-S", "-o", dest, unstripped], env=env)
    undefined = subprocess.check_output([args.llvm / "llvm-nm", "-u", dest], text=True)
    if undefined.strip():
        raise ValueError("Kernel contains undefined symbols")
    receipt = {"translation_units": len(sources), "kernel_sha256": digest(dest),
               "kernel_bytes": dest.stat().st_size, "boot_verified": False,
               "profile": "dawn", "apple_commit": APPLE_COMMIT}
    (out / "build.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps(receipt, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("component", choices=("shim", "kernel"))
    parser.add_argument("--work", required=True, type=Path, help="Fresh Linux filesystem directory")
    parser.add_argument("--sdk", type=Path, help="Local iPhoneOS16.5.sdk (kernel)")
    parser.add_argument("--llvm", type=Path, default=Path("/usr/lib/llvm-21/bin"))
    parser.add_argument("--xnu-origin", default="https://github.com/apple-oss-distributions/xnu.git")
    parser.add_argument("--stage1", type=Path, help="Optional prepared external host dependencies")
    parser.add_argument("--macos26-sdk", type=Path, help="Optional local MacOSX26.5.sdk")
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    if os.name == "nt":
        parser.error("Run under Linux/WSL")
    if args.jobs < 1:
        parser.error("--jobs must be positive")
    args.work = args.work.expanduser().resolve()
    if args.component == "kernel" and (not args.sdk or not (args.sdk / "usr/include").is_dir()):
        parser.error("--sdk must contain an iPhoneOS16.5.sdk with usr/include")
    args.work.mkdir(parents=True, exist_ok=True)
    if args.component == "shim":
        shim(args)
    else:
        args.sdk = args.sdk.resolve()
        for key in ("stage1", "macos26_sdk", "llvm"):
            value = getattr(args, key)
            if value:
                setattr(args, key, value.resolve())
        kernel(args)


if __name__ == "__main__":
    main()
