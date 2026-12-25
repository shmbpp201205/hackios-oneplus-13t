"""Read only stock firmware from the matched PKX110. Keep private, off-device."""
from pathlib import Path
import hashlib
import json
import re
import subprocess
from pagani_trial import base, devices, require

dest=base/"driver-check"
store=dest/"firmware"
found=devices("adb")
require(len(found)==1, "One authorized phone required")
def read(arg):
    return subprocess.check_output(["adb","-s",found[0],"exec-out","su","-c",arg],timeout=45)

facts=read("getprop ro.build.display.id; getprop ro.product.device; getprop ro.boot.slot_suffix; "
           "getprop sys.boot_completed; getprop persist.vendor.qcom.bluetooth.soc; "
           "getprop persist.vendor.qcom.bluetooth.soc.productid; cat /sys/bus/pci/devices/0000:01:00.0/vendor "
           "/sys/bus/pci/devices/0000:01:00.0/device").decode().split()
require(facts==["PKX110_15.0.2.101(CN01)","OP60F5L1","_a","1","ganges","33","0x17cb","0x110e"],"Board, PCI or Bluetooth mismatch")
sources={
 "/vendor/firmware/": ["gen80000_"+n for n in ("gmu.bin","aqe.fw","sqe.fw","zap.mbn")],
 "/vendor/firmware_mnt/image/":["tmel_peach_20.elf"],
 "/vendor/firmware_mnt/image/peach/":["amss20.bin","phy_ucode20.elf","aux_ucode20.elf","qdss_trace_config_v2.cfg"],
 "/odm/etc/wifi/peach/":["bdwlan.elf","regdb.bin"],
 "/vendor/bt_firmware/image/":["gngbtfw20.mbn","gngbtfw20.ver","gngbtnv20.bin"]+
    [f"gngbtnv20.b{x:02x}" for x in (0x11,*range(0x24,0x28),*range(0x29,0x34),*range(0x3a,0x41),0x42,0x43)]
}
store.mkdir(exist_ok=True)
files={}
for directory,names in sources.items():
    for name in names:
        path=directory+name
        digest=read("sha256sum "+path).decode().split()[0]
        require(re.fullmatch("[0-9a-f]{64}",digest),"Unavailable "+path)
        buf=read("cat "+path)
        require(0<len(buf)<64*1024*1024 and hashlib.sha256(buf).hexdigest()==digest,"Readback failed "+name)
        out=store/name
        if out.exists():
            require(out.read_bytes()==buf,"Unexpected host change "+name)
        else:
            out.write_bytes(buf)
        files[name]=dict(sha256=digest,bytes=len(buf),source=path)
check=hashlib.sha256()
for name in sorted(files):
    if name.startswith("gen80000_") or name=="qdss_trace_config_v2.cfg": continue
    check.update(name.encode()+b"\0"+bytes.fromhex(files[name]["sha256"]))
report=dict(android=facts[0],bluetooth=facts[4],product=int(facts[5]),wlan="17cb:110e",
            bt_version=(store/"gngbtfw20.ver").read_text().strip(),radio_digest=check.hexdigest(),
            dodge_matches=check.hexdigest()=="5b15bd95c656c27a69a5b13f18b6f428f35be738c18252bdb2c57b38427b1641",
            qdss_matches=files["qdss_trace_config_v2.cfg"]["sha256"]=="17a855ff76656f3f8ea2571e2523a52a20d0ce036f42bd5728dcae49425ad889")
print(report,len(files))
report["files"]=files
(dest/"firmware.json").write_text(json.dumps(report,indent=2)+"\n")
