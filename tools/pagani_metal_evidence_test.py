"""Offline regression checks using recovered hardware records as the fixture."""
from pathlib import Path
from pagani_result import gpu_evidence, summary


build=Path(__file__).resolve().parents[1]/"private/ios27-24B119/build"
orig=build/"dsu-gx-draw/20261215-174947"
text=(orig/"verified.txt").read_text(errors="replace")
result=summary(orig)["gpu_evidence"]
assert result["graphics_readback_verified"] and not result["system_device_readback_verified"]
assert not result["system_surface_fences_verified"] and not result["desktop_hardware_rendering_verified"]
assert [r["completion_fence"] for r in result["readbacks"]]==[4,6]
cases=[
    ("Adreno (TM) 830 ready=1","llvmpipe ready=1"),
    ("A830 draw pid=165 exit=0","A830 draw pid=165 exit=11"),
    ("client=pkx_draw pid=165 fence=4 irq=4","client=other pid=165 fence=4 irq=4"),
    ("client=pkx_draw pid=165 fence=5","client=pkx_draw pid=180 fence=5"),
    ("pid=165 fence=6 irq=6","pid=165 fence=4 irq=6"),
    ("fence=5 seq=3 ib=1","fence=5 seq=3 ib=0"),
    ("covered=152 wrong=0","covered=152 wrong=1"),
    ("edge=0 expected=0xb1aaa39c","edge=0xb1aaa39c expected=0xb1aaa39c"),
    ("sample=0x928b847d","sample=0xb1aaa39c"),
    ("expected=0x928b847d","expected=0xb1aaa39c"),
    ("final HFI interrupts=6","final HFI interrupts=0"),
    ("A830 step=23 passed","A830 step=23 failed"),
    ("== END PAGANI XNU LOG ==",""),
    ("A830 draw pid=165 start path=plugin","A830 draw pid=165 start path=plugin\npanic(cpu 1 caller"),
    ("A830 draw pid=165 exit=0","A830 draw pid=165 exit=0\n<unverified block omitted>"),
    ("A830 draw pid=165 exit=0","A830 draw pid=165 exit=0\npagani: A830 draw pid=166 start path=system"),
]
for old,new in cases:
    assert text.count(old)==1,old
    assert not gpu_evidence(text.replace(old,new))["graphics_readback_verified"],old
for name in ("dsu-gx-draw/20261215-173644","dsu-gx-service/20261215-172027",
             "dsu-gx-submit32/20261215-171505","dsu-gx-submit/20261215-171011"):
    assert not summary(build/name)["gpu_evidence"]["graphics_readback_verified"],name
print("PASS real A830 plugin readback, 16 invalid traces and 4 incomplete or non-rendering trials")
journal=build/"dsu-gx-journal/20261215-185228"
text=(journal/"verified.txt").read_text(errors="replace")
result=summary(journal)["gpu_evidence"]
assert result["system_device_readback_verified"] and result["native_surface_readback_verified"]
assert result["system_writable_surfaces_verified"] and not result["compositor_draws_verified"]
assert [r["completion_fence"] for r in result["native_surface_readbacks"]]==[175,177]
assert sum(r["pixels"] for r in result["native_surface_readbacks"])==6420480
mutations=[
    ("GPU journal complete bytes=21950","GPU journal incomplete"),
    ("GPU journal complete bytes=21950","panic marker count=1"),
    ("bgra sid=18 row=4864","bgra sid=18 row=5120"),
    ("bgra commit=2","bgra commit=1"),
    ("bgra pass=2 sid=18","bgra pass=2 sid=19"),
    ("pixels=3210240 wrong=0 first=0xffff0000","pixels=3210240 wrong=1 first=0xffff0000"),
    ("last=0xff00ffff","last=0xffff0000"),
    ("fence=175 seq=5 ib=1 surface=1","fence=175 seq=5 ib=1 surface=0"),
    ("fence=177 seq=6 ib=1 surface=1","fence=175 seq=6 ib=1 surface=1"),
    ("fence=177 irq=175","fence=177 irq=9000"),
    ("write client=pkx_draw pid=163 fence=175 sid=18",""),
    ("write client=pkx_draw pid=163 fence=177 sid=18","write client=pkx_draw pid=163 fence=177 sid=71"),
    ("draw pid=163 exit=0","draw pid=163 exit=28"),
    ("accelerator metal=1","accelerator metal=0"),
]
for old,new in mutations:
    assert text.count(old)==1,old
    assert not gpu_evidence(text.replace(old,new))["native_surface_readback_verified"],old
print("PASS native IOSurface, two GPU fences, 6420480 pixels, 14 rejected mutations")
render=summary(build/"dsu-gx-render/20261215-190000")
assert render["gpu_evidence"]["compositor_draws_verified"]
assert not render["gpu_evidence"]["native_compositor_verified"]
native=summary(build/"dsu-gx-native/20261215-191214")
assert native["ui_restarts"]=={"SpringBoard":1,"backboardd":1}
assert not native["stable_ui_300s"] and not native["gpu_evidence"]["compositor_draws_verified"]
home=build/"dsu-gx-home/20261215-193412"
full=summary(home)
gpu=full["gpu_evidence"]
assert full["stable_ui_300s"] and gpu["sustained_native_samples"]
assert full["uncovered_home_samples"]==0 and len(full["home_observations"])==7
assert not gpu["desktop_hardware_rendering_verified"]
assert full["display"]["shown"]==1392 and full["display"]["native"]==1384
assert [r["held"] for r in full["physical_key_polls"]]==[0,2,0,2,0]
assert [p["fence"] for p in gpu["linked_compositor_frames"]]==[8,9,144,1201,2818,4260,5074]
text=(home/"verified.txt").read_text(errors="replace")
for old,new in (("pid=36 commit=","pid=99 commit="),("layer=0 sid=","layer=1 sid="),
                ("size=1216x2640 draws=","size=1179x2556 draws="),("write=1 size=","write=0 size="),
                ("native=1","native=0"),("A830 render client=backboardd","A830 render client=SpringBoard"),
                ("Metal backboardd client=1","Metal backboardd client=0")):
    assert old in text
    assert not gpu_evidence(text.replace(old,new))["sustained_native_samples"]
import re
for pattern,new in ((r"draws=\d+","draws=0"),(r"sid=\d+ size=","sid=99999 size="),
                    (r"sample=\d+ fence=\d+","sample=999 fence=99999")):
    assert not gpu_evidence(re.sub(pattern,new,text))["compositor_draws_verified"]
print("PASS scaled and native compositor, 10 false matches rejected, PID restart and Wi-Fi screen excluded")
fresh=build/"dsu-gx-fresh/20261215-195353"
report=summary(fresh)
assert report["stable_ui_300s"] and report["setup_preferences"]["version"]==11
assert not report["gpu_evidence"]["texture_readback_verified"]
assert not report["gpu_evidence"]["desktop_hardware_rendering_verified"]
actual=(fresh/"verified.txt").read_text(errors="replace")
end="pagani: A830 draw pid=162 exit=0"
assert actual.count(end)==1
# Synthetic extension to a real trace, never saved as a physical result.
texture=actual.replace(end,"""pagani: A830 draw pid=162 texture commit sid=26
pagani: A830 write client=pkx_draw pid=162 fence=16 sid=26
pagani: A830 submit client=pkx_draw pid=162 fence=16 seq=7 ib=2 surface=1
pagani: A830 done client=pkx_draw pid=162 fence=16 irq=16
pagani: A830 draw pid=162 texture sid=26 pixels=2048 mixed=644 wrong=0 max=0 hash=0x8ad4af04
"""+end)
assert gpu_evidence(texture)["texture_readback_verified"]
for old,new in (("mixed=644","mixed=643"),("hash=0x8ad4af04","hash=0x8ad4bf04"),
                ("texture commit sid=26","texture commit sid=4"),("texture sid=26","texture sid=25"),
                ("wrong=0 max=0","wrong=0 max=2"),("wrong=0 max=0","wrong=1 max=1"),
                ("fence=16 sid=26","fence=16 sid=4"),("fence=16 seq=7","fence=16 seq=6"),
                ("fence=16 irq=16","fence=17 irq=16"),("ib=2 surface=1","ib=2 surface=0"),
                ("pid=162 exit=0","pid=162 exit=40"),("sid=26","sid=4")):
    assert old in texture and not gpu_evidence(texture.replace(old,new))["texture_readback_verified"],old
print("PASS Wi-Fi trial excluded, texture parser positive control and 12 corrupt controls")
desktop=build/"dsu-gx-desktop/20261215-201412"
trial=summary(desktop)
assert trial["log_sha256"]=="a718bbed9c81e0448273b22035d0fc24dd1ef0c96f5ea614d835396d40a236f2"
assert trial["setup_flow_requests"]==[dict(pid=32,reason=2,selected=2)]
assert trial["desktop_mode_ready"] and not trial["offline_shell_enabled"] and trial["stable_ui_300s"]
gpu=trial["gpu_evidence"]
assert gpu["texture_readback_verified"] and gpu["texture_readback"]["completion_fence"]==333
assert gpu["texture_readback"]["write_fences"]==[333] and gpu["texture_readback"]["exact"]
assert [f["frame"] for f in gpu["linked_compositor_frames"] if f["direct_glass_mask"]]==[528,529,530,572,645,647]
assert not gpu["desktop_hardware_rendering_verified"] and not gpu["frames_during_home_observations"]
assert all(f["textured"] for f in gpu["linked_compositor_frames"])
text=(desktop/"verified.txt").read_text()
for key,bad in (("tex=26 g=3 d=2","tex=36 g=3 d=2"),("tex=26 g=3 d=2","tex=26 g=1 d=2"),
                ("tex=26 g=3 d=2","tex=26 g=4 d=2"),("g=3 d=2 fence=1246","g=3 d=2 fence=1245")):
    assert key in text
    assert 529 not in [f["frame"] for f in gpu_evidence(text.replace(key,bad))["linked_compositor_frames"]]
print("PASS real Adreno sampled texture, six glass draws, no Home credit on Setup, four invalid draws excluded")
color=texture.replace(end,"""pagani: A830 draw pid=162 color commit sid=26
pagani: A830 write client=pkx_draw pid=162 fence=17 sid=26
pagani: A830 submit client=pkx_draw pid=162 fence=17 seq=8 ib=3 surface=1
pagani: A830 done client=pkx_draw pid=162 fence=17 irq=17
pagani: A830 draw pid=162 color sid=26 pixels=2048 wrong=0 max=1 dark=50 light=236 over=205,248
"""+end)
assert gpu_evidence(color)["color_readback_verified"]
for old,new in (("dark=50","dark=47"),("light=236","light=220"),("over=205,248","over=205,157"),
                ("fence=17 seq=8","fence=17 seq=9"),("fence=17 sid=26","fence=17 sid=27"),
                ("fence=17 irq=17","fence=18 irq=18"),("color commit sid=26","color commit sid=23"),
                ("max=1 dark","max=3 dark"),("wrong=0 max=1","wrong=1 max=1"),
                ("pid=162 exit=0","pid=162 exit=47"),("ib=3 surface=1","ib=3 surface=0")):
    assert old in color and not gpu_evidence(color.replace(old,new))["color_readback_verified"],old
print("PASS sRGB and premultiplied alpha synthetic control plus 11 invalid or misattributed results")
offline=summary(build/"dsu-gx-offline/20261215-203617")
assert offline["log_sha256"]=="495e81e870b3a28fe8257c154b99e99842aa3c0d3eba4b335eaaad3bb92f6ec1"
assert offline["offline_shell_enabled"] and not offline["stable_ui_300s"]
assert offline["display"]["native"]==2039 and offline["display"]["shown"]==2047
assert offline["ui_restarts"]==dict(SpringBoard=1,backboardd=1)
assert not offline["gpu_evidence"]["desktop_hardware_rendering_verified"]
print("PASS the first photographed Home boot still fails the uninterrupted session check")
pace=build/"dsu-gx-pace/20261215-211445"
trial=summary(pace)
assert trial["log_sha256"]=="5dcd5ab686f0b1a3699ba2fb7c8102d9637ab53738e1add6055053cab4787ddf"
gpu=trial["gpu_evidence"]
assert gpu["texture_readback_verified"] and gpu["color_readback_verified"]
assert gpu["texture_readback"]["unattributed_waits"]==[dict(fence=1701,irq=1697)]
assert gpu["texture_readback"]["completion_fence"]==1702
assert gpu["color_readback"]["actual"]==[50,236,205,248] and not trial["stable_ui_300s"]
text=(pace/"verified.txt").read_text(errors="replace")
wait="pagani: A830 done client=pkx_draw pid=136 fence=1701 irq=1697"
for a,b in ((wait,wait+"\n"+wait),("1701 irq=1697","1700 irq=1697"),("1701 irq=1697","1702 irq=1697"),
            ("1701 irq=1697","1800 irq=1697"),("1701 irq=1697","1701 irq=0"),
            ("1702 seq=7","1702 seq=6"),("1702 irq=1699","1701 irq=1699"),
            ("1702 irq=1699","1703 irq=1699"),("1702 sid=192","1702 sid=193"),
            ("1703 irq=1700","1702 irq=1700"),("1703 seq=8","1703 seq=9")):
    assert a in text and not gpu_evidence(text.replace(a,b))["color_readback_verified"],a
print("PASS real sRGB and separate prefix wait, 11 false completion or ordering cases rejected")
