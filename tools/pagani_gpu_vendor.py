"""Fetch the PKX110 GPU sources pinned by the OnePlus SM8750 tree manifest."""
import concurrent.futures
import base64
import hashlib
import json
from pathlib import Path
import subprocess
import time


REPO = "OnePlusOSS/android_kernel_modules_and_devicetree_oneplus_sm8750"
PIN = "a14e294aec6cead2343539da77e078de8ea883f9"
CLOCK_REPO = "OnePlusOSS/android_kernel_oneplus_sm8750"
CLOCK_PIN = "89541823f1bedd81224d3ba08a40046fce70de25"
BASE = Path(__file__).resolve().parents[1] / "research/OnePlusOSS"
OUT = BASE / "graphics"
FILES = ("adreno_gen8.c", "adreno-gpulist.h", "gen8_reg.h", "adreno_pm4types.h",
         "adreno_gen8_hwsched_hfi.c", "adreno_gen8_hwsched.c", "adreno_gen8_gmu.c",
         "adreno_gen8_hfi.c", "adreno_gen8_rpmh.c", "kgsl_iommu.c", "kgsl_sharedmem.c",
         "adreno_gen8.h", "adreno_gen8_gmu.h", "adreno_gen8_hwsched_hfi.h", "sun-gpu.dtsi")


def manifest():
    tree = json.loads((BASE / (REPO.split("/")[1] + "-tree.json")).read_text())
    if tree["sha"] != PIN or tree["truncated"]:
        raise ValueError("Wrong OnePlusOSS manifest")
    entries = {entry["path"]: entry for entry in tree["tree"]}
    return {name: entries["vendor/qcom/opensource/" +
                          ("graphics-devicetree/gpu/" if name.endswith(".dtsi") else "graphics-kernel/") +
                          name] for name in FILES}


def checked(data, entry):
    return (len(data) == entry["size"] and
            hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest() == entry["sha"])


def clock_manifest():
    tree = json.loads((BASE / (CLOCK_REPO.split("/")[1] + "-tree.json")).read_text())
    if tree["sha"] != CLOCK_PIN:
        raise ValueError("Wrong PKX110 kernel manifest")
    required = ("gpucc-sun.c", "gcc-sun.c", "clk-alpha-pll.c", "clk-alpha-pll.h")
    # The recursive kernel tree is truncated after drivers/clk, require every entry.
    entries = {entry["path"]: entry for entry in tree["tree"]}
    return {name: entries["drivers/clk/qcom/"+name] for name in required}


def download(item):
    name, entry = item
    dest = OUT / name
    if dest.is_file() and checked(dest.read_bytes(), entry):
        return name
    repo = CLOCK_REPO if entry["path"].startswith("drivers/clk/") else REPO
    if repo == CLOCK_REPO and (BASE/name).exists() and checked((BASE/name).read_bytes(),entry):
        dest.write_bytes((BASE/name).read_bytes())
        return name
    url = f"https://api.github.com/repos/{repo}/git/blobs/{entry['sha']}"
    for attempt in range(3):
        p = subprocess.run(["curl", "-fsSL", "--connect-timeout", "9", "--max-time", "28",
                            "-H", "Accept: application/vnd.github.raw+json", url], stdout=subprocess.PIPE)
        data = p.stdout
        if not p.returncode and data.startswith(b"{"):
            blob = json.loads(data)
            if blob.get("sha") == entry["sha"] and blob.get("encoding") == "base64":
                data = base64.b64decode(blob["content"])
        if not p.returncode and checked(data, entry):
            dest.write_bytes(data)
            return name
        time.sleep(1 + attempt)
    raise ValueError(f"Cannot verify {name} against the OnePlusOSS tree")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for name in pool.map(download, (manifest() | clock_manifest()).items()):
            print("verified", name, flush=True)
