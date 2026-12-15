"""Run K90's driver fixtures against the PKX110 source tree under Linux."""
from pathlib import Path
import hashlib
import re
import shutil
import subprocess
import sys
import tempfile
import pagani_gpu_vendor as vendor
from pagani_gx import battery_guard, zap_io

project = Path(__file__).resolve().parents[1]
k90 = Path("/tmp/ios27-24B119/graphics-k90/hackios-xnu-kernel-1e00295c2870e527caf521e83193e4ae8af2c464")
dev = project/"research/remote/dodge-kernel-6d82333/xnu/files/bsd/dev/adreno8"
check = project/"private/ios27-24B119/build/driver-check"
kgsl = check/"pkx110-msm_kgsl.ko"
kgsl_hash = "d3815e459693f8acc1ff79856d77a32585275c2b17bb7e8b1e201ceb71358943"
tests = sys.argv[1:] or ["hwsched", "hfi", "smmu", "memory", "secure", "translation", "context"]


def adapt_gpu(body):
    """Keep the K90 table, relocation, command stream and failure assertions on PKX110."""
    tree = vendor.manifest()
    for name in re.findall(r'^\s+"([\w.-]+)": "[0-9a-f]{64}",', body, re.M):
        data = (vendor.OUT/name).read_bytes()
        if not vendor.checked(data, tree[name]):
            raise ValueError(f"Invalid local source {name}")
        body = re.sub(r'("' + re.escape(name) + r'": ")[0-9a-f]{64}"',
                      lambda m: m[1] + hashlib.sha256(data).hexdigest() + '"', body)
    body = re.sub(r'KGSL_SHA256 = "[0-9a-f]+"', f'KGSL_SHA256 = "{kgsl_hash}"', body)
    # The production 13T module has 240-byte catalog entries. Its two ABS64
    # relocations still point to the same 41-entry table at offset 0xa8.
    body = body.replace("assert core_size == 256", "assert core_size == 240")
    body = body.replace("assert offset == 0x4f29c", "assert offset == 0xede64")
    body = body.replace("GEN8_TPL1_DBG_ECO_CNTL, 0x10100000,", "GEN8_TPL1_DBG_ECO_CNTL, 0x10000000,")
    return body


def replace_once(file, before, after):
    source = file.read_text()
    if source.count(before) != 1:
        raise ValueError(before)
    file.write_text(source.replace(before, after))


with tempfile.TemporaryDirectory(prefix="pkx-gpu-") as d:
    root = Path(d)
    shutil.copytree(k90/"tools/tests", root/"tools/tests")
    shutil.copytree(dev, root/"xnu/files/bsd/dev/adreno8")
    battery_guard(root/"xnu/files/bsd/dev/adreno8/adreno8_hfi.c", replace_once)
    zap_io(root/"xnu/files/bsd/dev/adreno8/adreno8_zap.c", replace_once)
    shutil.copytree(dev.parents[1]/"sys",root/"xnu/files/bsd/sys")
    (root/"fw-gpu").mkdir()
    for blob in (check/"firmware").glob("gen80000_*"):
        shutil.copy2(blob,root/"fw-gpu"/blob.name)
    for test in tests:
        path = root/"tools/tests"/f"test-adreno8-{test}.py"
        if path.parent != root/"tools/tests" or not path.is_file():
            raise ValueError(test)
        # The Darwin C library provides this format attribute via sys/cdefs.h.
        body = path.read_text().replace('["cc", "-std=c11"', '''["cc", "-std=c11",
            "-D__unused=__attribute__((__unused__))",
            "-D__printflike(a,b)=__attribute__((__format__(__printf__,a,b)))"''')
        args = []
        if test == "gpu":
            body = adapt_gpu(body)
            args = ["--vendor-dir", vendor.OUT, "--kgsl-module", kgsl, "--firmware-dir", root/"fw-gpu"]
        if test == "hfi":
            # Exercise identical assertions at the 13T's own trip points.
            for old, new in [(900, 700), (850, 600), (849, 599)]:
                body = body.replace(f"hot = {old};", f"hot = {new};")
        if test == "clock":
            for name, entry in vendor.clock_manifest().items():
                data = (vendor.OUT/name).read_bytes()
                if not vendor.checked(data,entry):
                    raise ValueError(name)
                dest = root/"vendor"/entry["path"]
                dest.parent.mkdir(parents=True,exist_ok=True)
                dest.write_bytes(data)
            args = ["--vendor-dir", root/"vendor"]
        path.write_text(body)
        result = subprocess.run([sys.executable, path, *args], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, timeout=150)
        if result.returncode:
            errors = [s for s in result.stdout.splitlines() if "error:" in s or "undefined reference" in s]
            print(test, "\n".join(errors[:12]) or result.stdout[:1100], result.stdout[-420:], flush=True)
            raise SystemExit(result.returncode)
        print(test, "passed", result.stdout.strip().splitlines()[-1:] or "-", flush=True)
