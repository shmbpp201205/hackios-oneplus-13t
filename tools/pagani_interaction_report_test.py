"""Self-contained synthetic checks, never evidence of phone performance."""
from copy import deepcopy
import hashlib

from pagani_interaction_report import inspect, _unlock, _unlock_diagnostic
from pagani_reversal import launch_extensions


def fixture():
    text=("PKX-ART cold 0 1,10,83000,9000,8300,0,0,4000,4000,1\n"
          "PKX-ART cold 1 1,10,83000,9000,8300,0,0,4000,4000,1\n"
          "PKX-ART starts 0 25,100000,4000,25\n"
          "PKX-ART starts 1 25,100000,4000,25\n"
          "PKX-ART unlock 3,3,63,60,498000,9000,8300,0,0,12000,4000,3\n")
    extension=launch_extensions(text)
    digest=hashlib.sha256(text.encode()).hexdigest()
    g=dict(trial="synthetic",log_sha256=digest,profile="synthetic",
        stable=True,hardware_compositor=True,display_120_confirmed=True,
        every_copy_in_window=True,rates=dict(interface_hz=120.4,transfer_hz=120.4),
        rapid=dict(completed=True,series_with_short_pauses=[
            dict(intervals=200,elapsed_us=1660000,worst_us=8300) for _ in range(2)]),
        interrupted=dict(expected=26,returns=26,transitions_complete=True,process_exits=[],
            first_page=dict(verified_tiles=13,complete_passes=2,input_cycles=True),
            animation_intervals={phase:dict(gestures=25,intervals=100,
                elapsed_us=830000,max_us=8300) for phase in ("open","return")},
            **extension))
    r=dict(trial="synthetic",log_sha256=digest,stable_ui_300s=True,
        ui_restarts=dict(SpringBoard=0,backboardd=0),backup_verified=True,dsu_enabled=False,
        dsu=dict(reads=9000,writes=0,errors=0),gpu_evidence=dict(metal_errors=[]))
    return g,r,text


def test():
    g,r,text=fixture()
    report=inspect(g,r,text)
    assert report["accepted"]
    assert all(v["status"]=="passed" for v in report["scenarios"].values())
    # Recompute byte identity before normalizing line endings for parsers.
    raw=text.replace("\n","\r\n").encode()
    g["log_sha256"]=r["log_sha256"]=hashlib.sha256(raw).hexdigest()
    assert inspect(g,r,text,raw_bytes=raw)["accepted"]
    assert not inspect(g,r,text)["accepted"]
    g,r,text=fixture()
    for field in ("rapid","interrupted"):
        absent=deepcopy(g); absent.pop(field)
        result=inspect(absent,r,text)
        assert not result["accepted"]
        assert any(v["status"]=="unverified" for v in result["scenarios"].values())
    assert g["display_120_confirmed"] # Panel Hz alone must never imply fps.
    for field in ("cold_animation_intervals","first_output"):
        old=deepcopy(g); old["interrupted"].pop(field)
        result=inspect(old,r,text)
        assert not result["scenarios"]["interrupted_apps"]["accepted"]
    slow=deepcopy(g)
    slow["rapid"]["series_with_short_pauses"][0].update(
        elapsed_us=3333400,worst_us=16667)
    assert inspect(slow,r,text)["scenarios"]["fast_swipe"]["status"]=="failed"
    # A good average cannot conceal a single missed refresh.
    slow["rapid"]["series_with_short_pauses"][0].update(
        elapsed_us=1660000,worst_us=16667)
    assert inspect(slow,r,text)["scenarios"]["fast_swipe"]["status"]=="failed"
    slow=deepcopy(g)
    slow["interrupted"]["cold_animation_intervals"]["open"]["first_output_us"]=200000
    assert inspect(slow,r,text)["scenarios"]["interrupted_apps"]["status"]=="failed"
    sparse=deepcopy(g)
    sparse["interrupted"]["first_output"]["open"]["timed_gestures"]=24
    assert not inspect(sparse,r,text)["scenarios"]["interrupted_apps"]["accepted"]
    settings=deepcopy(g); settings["interrupted"]["first_page"]={}
    assert not inspect(settings,r,text)["scenarios"]["interrupted_apps"]["accepted"]
    for field in ("stable","hardware_compositor","display_120_confirmed","every_copy_in_window"):
        bad=deepcopy(g); bad[field]=False
        assert not inspect(bad,r,text)["accepted"]
    for field,value in (("ui_restarts",dict(SpringBoard=1,backboardd=0)),
                        ("trial","another"),("dsu_enabled",True)):
        bad=deepcopy(r);bad[field]=value
        assert not inspect(g,bad,text)["accepted"]
    stalled=deepcopy(g);stalled["missing_main_queue_s"]={"backboardd":[180]}
    assert not inspect(stalled,r,text)["accepted"]
    # Exit evidence wins over rates and a superficially healthy cached lifetime.
    fault=text+"PKX-ART exit 1,66,-1,11,2,0xb\n"
    assert inspect(g,r,fault)["scenarios"]["interrupted_apps"]["status"]=="failed"
    for invalid in ("",text+text,text.replace("1,10,83000","2,10,83000"),
                    text.replace("4000,4000,1","4001,4000,1")):
        assert not launch_extensions(invalid)["cold_animation_intervals"]
    for invalid in ("",text+text,text.replace("25,100000,4000,25","25,100000,4000,26")):
        assert not launch_extensions(invalid)["first_output"]
    assert _unlock(text)["gestures"]==3
    for invalid in ("",text+text,text.replace("3,3,63,60","3,3,62,60"),
                    text.replace("0,0,12000,4000,3","0,0,1000,4000,3")):
        assert not _unlock(invalid)
    # A partial or missing unlock stays unverified despite good app animation.
    for value in ("",text.replace("3,3,63,60","3,2,62,60")):
        assert not inspect(g,r,value)["scenarios"]["unlock_and_launch"]["accepted"]
    diagnostic="PKX-ART unlockdiag 81000000,81270000,80000000,0,40,4\n"
    assert _unlock_diagnostic(diagnostic)["reason"]=="rendered_home_not_confirmed_before_timeout"
    assert not _unlock_diagnostic(diagnostic+diagnostic)
    assert not _unlock_diagnostic(diagnostic.replace(",4\n",",3\n"))
    first=text.replace("3,3,63,60,498000,9000,8300,0,0,12000,4000,3",
                       "1,1,21,20,166000,9000,8300,0,0,4000,4000,1")
    digest=hashlib.sha256(first.encode()).hexdigest()
    g["log_sha256"]=r["log_sha256"]=digest
    first_report=inspect(g,r,first)["scenarios"]["unlock_and_launch"]
    assert first_report["status"]=="unverified"
    assert first_report["observations"]["unlock"]["completed"]==1
    print("PASS 120 fps scenario gates, cold/warm coverage, missing unlock, faults and log identity")


if __name__=="__main__":
    test()
