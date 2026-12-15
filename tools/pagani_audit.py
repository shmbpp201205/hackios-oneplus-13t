"""Recompute evidence across four different RAM boot IDs. No phone access."""
import hashlib
import json
import plistlib
import re
from pathlib import Path
from pagani_result import summary

root=Path(__file__).resolve().parents[1]
ios=root/"private/ios27-24B119"
trials=ios/"build/dsu-test"
manifest=plistlib.loads((ios/"BuildManifest.plist").read_bytes())
assert manifest["SupportedProductTypes"]==["iPhone16,1"]
assert {i["Info"]["DeviceClass"] for i in manifest["BuildIdentities"]}=={"d83ap"}
assert (manifest["ProductVersion"],manifest["ProductBuildVersion"])==("27.2","24B119")
report={"model":"PKX110","identity":"iPhone16,1","build":"24B119","version":"27.2",
        "boot":"temporary HakiOS RAM boot with read-only DSU","runs":[],
        "prior_failure":"20261215-124219/recovery.log","physical_headsets_tested":False}
records=report["runs"]
for name in ("125503","130554","133049","134345"):
    folder=trials/("20261215-"+name)
    data=summary(folder)
    assert data["base_checks"] and data["planned_seconds"]==300
    assert data["backup_verified"] and data["recovered_android_slot"]=="_a" and not data["dsu_enabled"]
    assert not data["dsu"]["errors"] and not data["dsu"]["writes"]
    assert data["supervised_heartbeats"][-1]==(30,290)
    # These four early trials had the legacy GPU and Metal disabled, while
    # Adreno 830 was limited to stage 2. Do not treat them as rendering trials.
    args=json.loads((folder/"manifest.json").read_text())["args"].split()
    assert [a for a in args if a.startswith("adreno8=")]==["adreno8=2"]
    assert set(data["disabled"])=={"legacy_gpu","metal","bt","wifi"}
    assert data["panel_geometry"] and data["gauge"]["percent"]==[100,100]
    assert data["wireless_rails"]["vdd-wlan-rfa2"]["ufs_parent"]
    for prog in ("SpringBoard","backboardd"):
        pids=data[prog]["pids"]
        assert len(pids)==1 and not data[prog]["terminated"]
        assert data[prog]["main_queue_s"][pids[0]]==[10,45,90,135,180,225,270]
    txt=(folder/"verified.txt").read_text(errors="replace")
    samples=[(int(t),h) for t,h in re.findall(r"pagani: live (\d+)s lit=\d+ middle=\d+ hash=([0-9a-f]+)",txt)]
    rows=[h for t,h in samples if t>=70]
    events=(folder/"events.log").read_text()
    assert "Booting" in events and "ADB returned" in events
    before=(folder/"before.log").read_bytes()
    assert before.count(b"': 2")==6
    records.append(dict(directory=folder.name,trial=data["trial"],verified_log_sha256=data["log_sha256"],
        base_checks=35,backup_match=True,dsu=data["dsu"],timer_marker=data["return_timer_seen"],
        last_kernel_heartbeat_s=290,last_main_queue_s=270,screen_hashes_from_70s=len(set(rows)),
        touch_counts=data["touch"]["last_controller_counters"],touch_simulated=data["touch"]["synthetic_completed"],
        audio_overlay=data.get("overlay_mounted",False),crashes=data["crashes"],
        omissions_before_reset=data["omission_before_reset"],omitted=data["unverified_blocks"],
        s7i_mV=data["s7i_mV"],gauge=data["gauge"],thermal_tenths_C=data["thermal_tenths_C"]))
assert len({r["trial"] for r in records})==len(records)
assert all(r["timer_marker"] for r in records[1:])
assert all(r["audio_overlay"] for r in records[2:])
assert "900E" in (trials/"20261215-124219/recovery.log").read_text()
report["reads"]=sum(r["dsu"]["reads"] for r in records)
report["timer_markers"]=sum(r["timer_marker"] for r in records)
report["early_omissions"]=[r["trial"] for r in records if r["omissions_before_reset"]]
(trials/"audit-20261215.json").write_text(json.dumps(report,indent=2)+"\n")
print("Verified",len(records),"runs,",report["reads"],"reads,",report["timer_markers"],
      "explicit timer markers, damaged before reset:",report["early_omissions"])
