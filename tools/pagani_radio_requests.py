"""Measure only regulator requests during a stock Android radio transition.

No sysfs writes. Resolve all devices by their board-specific consumer links
on each boot. Do not touch network configuration, pairing or user data.
"""
from pathlib import Path
import argparse
import json
import subprocess as sp
import time

root=Path(__file__).resolve().parents[1]
targets=("io","io12","ant-share","aon","dig","rfa1","rfa2")
expected=("pm_v8f_l3","pm_v8f_l2","pm_humu_l8","pm_v8d_s4","pm_v8f_s5","pm_v8g_s3","pm_v8i_s7")


def capture(radio):
    phones=[r.split()[0] for r in sp.check_output(["adb","devices"],text=True).splitlines()
            if r.endswith("\tdevice")]
    if len(phones)!=1: raise RuntimeError("Expected one Android device")
    adb=["adb","-s",phones[0]]
    def call(*args):
        return sp.check_output([*adb,*args],text=True,timeout=14).strip()
    def state():
        return tuple(call("shell","settings","get","global",key) for key in
                     ("wifi_on","bluetooth_on","airplane_mode_on"))
    if (call("shell","getprop","ro.product.model")!="PKX110" or
        call("shell","getprop","ro.build.display.id")!="PKX110_15.0.2.101(CN01)" or
        call("shell","getprop","sys.boot_completed")!="1" or
        call("exec-out","su","-c","id -u")!="0" or state()!=("0","0","0")):
        raise RuntimeError("Expected original PKX110, Android booted and both radios initially off")
    consumer="b0000000.qcom,cnss-peach-vdd-wlan-"
    dirs={}
    for name,driver in zip(targets,expected):
        path=call("exec-out","su","-c","echo /sys/class/regulator/regulator.*/"+consumer+name)
        if not path.startswith("/sys/class/regulator/regulator.") or path.count(consumer)!=1:
            raise RuntimeError("Missing consumer "+name)
        directory=path.rsplit("/",1)[0]
        if not directory.split(".")[-1].isdigit() or call("exec-out","su","-c","cat "+directory+"/name")!=driver:
            raise RuntimeError("Wrong regulator "+name)
        dirs[name]=directory
    script="i=0; while [ $i -lt 450 ]; do read t ignore </proc/uptime; "
    for i,path in enumerate(dirs.values()):
        script+=f"read v{i} <{path}/microvolts || exit 4; "
    script+="echo $t $v0 $v1 $v2 $v3 $v4 $v5 $v6; i=$((i+1)); usleep 9000; done"
    cmd=("cmd","bluetooth_manager") if radio=="bt" else ("svc","wifi")
    with sp.Popen([*adb,"exec-out","su","-c",script],stdout=sp.PIPE,text=True) as observer:
        first=observer.stdout.readline()
        if len(first.split())!=8: raise RuntimeError("No initial read")
        try:
            call("shell",*cmd,"enable")
            stdout,_=observer.communicate(timeout=13)
            if observer.returncode: raise RuntimeError("Observer exited early")
            on=state()
        finally:
            call("shell",*cmd,"disable")
            for _ in range(12):
                if state()==("0","0","0"): break
                time.sleep(0.5)
            else: raise RuntimeError("Android radio setting not restored")
    if on!=(("0","1","0") if radio=="bt" else ("1","0","0")):
        raise RuntimeError("No radio setting transition")
    changes=[]
    for i,line in enumerate((first+stdout).splitlines()):
        t,*uv=line.split()
        if len(uv)!=len(targets): raise RuntimeError("Incomplete read")
        if i==0: start=float(t)
        values=list(map(int,uv))
        if not changes or changes[-1]["uv"]!=values:
            changes.append(dict(ms=round((float(t)-start)*1000),uv=values))
    if i+1!=450: raise RuntimeError("Missing samples")
    return dict(radio=radio,source="Android regulator microvolts, cached requests only",samples=i+1,
                duration_ms=round((float(t)-start)*1000),regulators=expected,changes=changes,
                restored_settings=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("radio",choices=("bt","wifi"))
    args=parser.parse_args()
    result=capture(args.radio)
    dest=root/"private/ios27-24B119/build/driver-check"/("android-"+args.radio+"-requests.json")
    dest.write_text(json.dumps(result,indent=2)+"\n")
    print(result["samples"],result["duration_ms"],"ms,",len(result["changes"]),"changes")
    for row in result["changes"][:18]: print(row)
