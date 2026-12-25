from pagani_graphics_report import inspect

base='''PKX-PERF scan us=800000 f=96 m=96 t=0 mode=18003a b=490/701 r=96 q=2 hz=120
PKX-PERF lines lo=2640 hi=5388 reset=96
PKX-PERF scan_end us=300000000 f=36100 m=36100 t=0 hz=120
PKX-WALL fps=120 scale=300 native=1216,2640
PKX-WALL edge s=58 n=168 b=0 l=168 c=160 v=7 r=70
PKX-WALL edge s=118 n=168 b=0 l=168 c=160 v=7 r=74
PKX-WALL edge s=211 n=168 b=0 l=168 c=160 v=7 r=72
PKX-WALL pages sw=6 got=6 f=90 same=0 lag=22000 n=3289 busy=2111 cross=70 rise=52 race=0
PKX-PERF pages n=56 us=1400000 p50=25 p95=101 max=120000 l25=36 l50=4 q=10 w=1 g=8370 c=810
PKX-WALL move i=1 n=51 ok=50 drop=0 soft=51,51,51 flat=0,0,0
PKX-WALL move i=2 n=51 ok=50 drop=0 soft=51,51,51 flat=0,0,0
'''
cards=[dict(ordinal=i,timing_valid=True,control_ok=True,pattern_change_rate=15.0,
            p95_ms_upper=70,intervals=50,changes=50) for i in (1,2)]


def data(s):
    return inspect(s,True,True,cards)


def test():
    report=data(base)
    assert report["display_120_confirmed"] and report["two_filtered_runs"]
    assert report["colored_background"] and not report["poster_and_background"]
    gov="PKX-PERF mhz=342 peak=400 changes=4 touch=0 limit=32 drain=0 errors=0\n"
    votes="PKX-FX load n=90 lo=160 hi=400 avg=300 min=410 max=500\n"
    assert data(base+gov+votes)["home_votes"]["avg"]==300
    wall_votes=votes.replace("PKX-FX","PKX-WALL")
    assert data(base+gov+wall_votes)["home_votes"]["avg"]==300
    assert not data(base+gov+votes+wall_votes)["home_votes"]
    for part in ("",votes+votes,votes.replace("90","89"),votes.replace("400","401"),
                 votes.replace("500","650"),votes.replace("300","151")):
        assert not data(base+gov+part)["home_votes"]
    temps="PKX-FX heat at=52 ch=3 v=51602,55801,60212,60902,58412,59004,61200,63012,63617,52934,46333\n"
    h=data(base+temps)["heat"]
    assert h["peak_channel"]==3 and h["hotspots"][-1]==dict(sample=235,tenths_c=463,channel=33)
    for part in ("",temps+temps,temps.replace("52 ","246 "),temps.replace("ch=3","ch=23"),
                 temps.replace("61200","61215"),temps.replace("46333","65033"),temps.replace("46333","")):
        assert not data(base+part)["heat"]
    wall='''PKX-WALL scene t=103 snap=1216,0,0,255
PKX-WALL replica n=2 src=1 set=2
PKX-WALL scene t=180 snap=1080,166,204,255
PKX-WALL metal CollectionsPoster hw=1 pid=32
PKX-WALL draw pid=32 c=1 n=3
'''
    assert data(base+wall)["wallpaper"]["static_restored"]
    assert not data(base+wall)["poster_and_background"]
    assert data(base+wall.replace("src=1","src=2"))["wallpaper"]["source"]=="jpeg"
    still="PKX-WALL asset f=1 img=1 snap=1080,166,204,255\n"+wall.replace("replica","still").replace("set=2","set=1")
    assert data(base+still)["wallpaper"]["static_restored"]
    assert not data(base+still)["poster_and_background"]
    native='''stage0dsu: PKX110 native Titanium 7580 405w collection available
PKX-WALL metal CollectionsPoster hw=1 pid=254
PKX-WALL ca t=2 r=3 p=3 l=49 i=15 s=0 k=15 d=3 v=14
PKX-WALL ca t=12 r=3 p=3 l=49 i=15 s=0 k=15 d=3 v=14
PKX-WALL scene t=104 snap=1216,252,252,255
PKX-WALL scene t=179 snap=1216,252,252,255
'''
    g=data(base+native)
    assert g["wallpaper"]["native_collection"] and g["poster_and_background"]
    for duplicate in ("2","3","120"):
        assert not data(base+native.replace("ca t=12 ","ca t="+duplicate+" "))["wallpaper"]["native_collection"]
    assert data(base+native.replace("ca t=12 ","ca t=59 "))["wallpaper"]["native_collection"]
    const="PKX-FX const l=2048 h=100 c=2148 b=110592 f=0\n"
    assert data(base+const)["constant_uploads"]["balanced"]
    assert not data(base+const)["plane_stages"]
    plane=const.rstrip()+" n=1002 s=994\n"
    assert data(base+plane)["plane_stages"]==dict(checked=1002,skipped=994,scanned=8,exercised=True)
    assert not data(base+plane.replace("994","0"))["plane_stages"]["exercised"]
    fast=plane.rstrip()+" v=392 p=502\n"
    assert data(base+fast)["plane_stages"]["normal_bindings"]==108
    for bad in (fast.replace("392","512"),fast.replace("502","603"),
                fast.replace(" p=502",""),fast.replace(" v=392","")):
        assert not data(base+bad)["plane_stages"]
    for bad in (plane+plane,plane.replace("994","1003"),plane.replace("994","-10"),
                plane.replace(" n=1002",""),plane.replace(" s=994","")):
        assert not data(base+bad)["plane_stages"] and not data(base+bad)["constant_uploads"]
    for bad in (const+const,const.replace("2148","2149"),const.replace("110592","19"),
                const.replace("h=100","h=-100"),const.replace("h=100","h=100 z=0")):
        assert not data(base+bad)["constant_uploads"]
    for pending in (const.replace("2148","2147"),const.replace(" f=0"," f=1"),
                    "PKX-FX const l=0 h=0 c=0 b=0 f=0\n"):
        assert not data(base+pending)["constant_uploads"]["balanced"]
    early="PKX-FX start t=21000 up=76004 n=92 first=56008 last=58004 seen=701 good=700 dark=1\n"
    opening=data(base+native+early)["wallpaper"]["opening"]
    assert opening["before_swipe"] and opening["ms_before_swipe"]==19996
    assert opening["seen_seconds"]==[48,56,57,58] and opening["black_seconds"]==[48]
    for src in ("",early+early,early.replace("seen=701","seen=700"),early.replace("58004","59004"),
                early.replace("first=56008","first=54008"),early.replace("seen=701","seen=1000000000000")):
        assert not data(base+native+src)["wallpaper"]["opening"]
    for src in (early.replace("76004","0"),early.replace("dark=1","dark=201")):
        assert not data(base+native+src)["wallpaper"]["opening"]["before_swipe"]
    assert not g["poster_draw"] and not g["wallpaper"]["static_restored"]
    for old,new in (("405w","393w"),("hw=1","hw=0"),("t=12","t=2"),("v=14","v=2"),
                    ("d=3","d=1"),("p=3","p=0"),("k=15","k=14"),("s=58 n=168 b=0","s=58 n=168 b=160"),
                    ("1216,252","1080,252"),("252,252,255","0,0,255"),("252,255","252,254")):
        assert not data((base+native).replace(old,new,1))["wallpaper"]["native_collection"]
    for injection in ("PKX-WALL replica n=2 src=1 set=2\n","PKX-WALL still n=1 src=1 set=1\n"):
        assert not data(base+native+injection)["poster_and_background"]
    assert not inspect(base+native,True,False,cards)["wallpaper"]["native_collection"]
    late=data(base.replace("s=58 n=168 b=0","s=58 n=168 b=168")+native)["wallpaper"]
    assert late["native_home"] and not late["native_collection"]
    bar="PKX-FX dock n=90 g=6 m=6 d=68 b=0 w=0 f=0 j=0 rep=0 lo=92 hi=94 dt=4 r=11 s=21\n"
    assert data(base+native+bar)["dock_no_dropouts"]
    compact_dock="PKX-FX dock 90,6,6,68,0,0,0,0,0,92,94,4,11,21\n"
    assert data(base+native+compact_dock)["dock_motion"]==data(base+native+bar)["dock_motion"]
    for bad in (bar+compact_dock,compact_dock[:-4],compact_dock.replace("68,0","68,1")):
        assert not data(base+native+bad)["dock_no_dropouts"]
    later=bar.replace("dock","later")
    late="PKX-WALL late sw=6 got=6 f=90 same=0 n=48 us=1200000 p95=35 max=48800 g=12000 m=342 v=90 t=541\n"
    rpt=data(base+native+bar+gov+late+later)["repeat"]
    split="PKX-PERF waits a=56,56,78,4890,2980 b=48,48,13,7350,4431\n"
    waits=data(base+late+split)["surface_wait"]
    assert waits[0]["total_us"]==8370 and waits[1]["other_us"]==206
    jobs="PKX-PERF chip a=56,10004,10500,50 b=48,4900,5740,0\n"
    assert data(base+late+split+jobs)["gpu_batches"][1]["mean_execution_us"]==4900
    for bad in (jobs+jobs,jobs.replace("56,","55,"),jobs.replace("10500","9000"),
                jobs.replace("5740","8910"),jobs.replace("50 b","7 b"),jobs.replace("48,","0,"),
                jobs.replace("10004","3001"),jobs.replace("50 b","57 b")):
        assert not data(base+late+split+bad)["gpu_batches"]
    assert not data(base+late+jobs)["gpu_batches"]
    sampled="PKX-FX slices a=260,4375,2800,735,16321,30,0 b=336,3800,2743,805,16432,27,1\n"
    stamped=base+late+split+jobs
    windows=data(stamped+sampled)["texture_windows"]
    assert windows[0]["commits"]==260 and windows[0]["refresh_us"]==4375
    assert windows[1]["start_s"]==188 and windows[1]["read_failures_or_overflows"]==1
    assert not data(base+sampled)["texture_windows"]
    for bad in (sampled*2,sampled[:-4],sampled.replace("4375","-5"),sampled.replace("16321","45678"),
                sampled.replace("27,1","0,1"),sampled.replace("336","4999"),sampled.replace("260,","0,")):
        assert not data(stamped+bad)["texture_windows"]
    for bad in (split+split,split.replace("56,56","55,55"),split.replace("48,48","48,49"),
                split.replace("7350","8500"),split.replace("56,56","56,0"),split.replace("13,","-13,")):
        assert not data(base+late+bad)["surface_wait"]
    assert rpt["new_fences_per_second"]==40 and rpt["dock_no_dropouts"] and rpt["votes_complete"]
    assert not data(base+native+gov+late+later.replace("dt=4","dt=41"))["repeat"]["dock_no_dropouts"]
    assert not data(base+native+gov+late.replace("v=90","v=89"))["repeat"]["votes_complete"]
    peaks="PKX-PERF peak a=120000,210,45,11500,5145,960 b=48800,330,11,16734,6010,927\n"
    cross="PKX-FX cross a=33537 b=207192 w=51 d=1\n"
    r=data(base+late+peaks+cross)
    assert r["peak_phases"]["a"]["before_presenter_us"]==102350
    assert r["peak_phases"]["b"]["queue_age_us"]==330 and r["transfer_overlap"]["d"]==1
    assert not data(base+cross.replace("w=51","w=53"))["transfer_overlap"]
    assert not data(base+peaks.replace("120000","120001"))["peak_phases"]
    for part in ("",late+late,late.replace("got=6","got=4"),late.replace("p95=35","p95=135"),
                 late.replace("1200000","0"),late.replace("n=48","n=150")):
        assert not data(base+native+part+later)["repeat"]
    assert not data(base+native)["dock_no_dropouts"]
    for old,new in (("m=6","m=4"),("g=6","g=5"),("d=68","d=86"),("rep=0","rep=1"),
                    ("dt=4","dt=42"),("b=0","b=1"),("n=90","n=75"),("w=0","w=1"),
                    ("hi=94","hi=244"),("r=11","r=0"),("j=0","j=1"),("f=0","f=1")):
        assert not data(base+native+bar.replace(old,new))["dock_no_dropouts"]
    assert not data(base.replace("soft=51","soft=50")+native+bar)["dock_no_dropouts"]
    assert not data(base.replace("race=0","race=1")+native+bar)["dock_no_dropouts"]
    track=''.join(f"PKX-FX follow i={i} n=51 bad=0 x=83 y=83,78,82 span=8,8,7 abs=88,126,50\n" for i in (1,2))
    assert data(base+track)["two_tracking_runs"]
    nav=("PKX-FX back i=1 n=51 lost=0 bad=0 ok=51 flat=0 bg=238 disk=249 ink=22 lo=248 hi=250 at=90,497 sz=26,46\n"
         "PKX-FX back i=2 n=51 lost=0 bad=0 ok=51 flat=0 bg=0 disk=42 ink=245 lo=41 hi=43 at=90,497 sz=26,46\n")
    assert data(base+track+nav)["both_navigation_contrasts"]
    assert not data(base+nav)["both_navigation_contrasts"]
    assert not data(base+track+nav+nav)["both_navigation_contrasts"]
    arc=("PKX-FX ring 1,51,0,0,51,0,238,249,22,248,250,90,497,26,46 f9fafbfcddeeff004142434445464748\n"
         "PKX-FX ring 2,51,0,0,51,0,0,42,245,41,43,90,497,26,46 28292a2b2c2d2e2f3010200000000000\n")
    probe=data(base+track+arc)
    assert probe["both_navigation_contrasts"]
    assert probe["navigation_probe"][0]["probe_right"][:4]==[249,250,251,252]
    assert probe["navigation_probe"][1]["probe_right"][-1]==0
    assert probe["navigation_probe"][1]["probe_offsets_px"][-1]==145
    rim="".join(row.replace("PKX-FX ring","PKX-FX rim")+"ceffddfe\n" for row in arc.splitlines())
    prof=data(base+track+rim)
    assert prof["both_navigation_contrasts"]
    assert prof["navigation_probe"][0]["rim_right"]==[206,255]
    assert prof["navigation_probe"][0]["rim_top"]==[221,254]
    assert "rim_top" not in data(base+track+rim.replace("ceffddfe","00000000"))["navigation_probe"][0]
    for a,b in (("ceff","ffce"),("ddfe","fedd"),("ceff",""),("rim ","ring ")):
        assert not data(base+track+rim.replace(a,b,1))["both_navigation_contrasts"]
    assert not data(base+track+arc.splitlines()[0]+"\n"+nav.splitlines()[1])["both_navigation_contrasts"]
    for a,b in (("f9fa","f9f"),("f9fa","zzzz"),("1,51,0","1,51,1"),
                ("51,0,238,249,22,248,250","51,51,242,245,22,245,245"),("497,26","497")):
        assert not data(base+track+arc.replace(a,b,1))["both_navigation_contrasts"]
    for a,b in (("i=2","i=1"),("bg=238","bg=246"),("lo=248","lo=100"),("n=51","n=49"),
                ("bad=0","bad=1"),("lost=0","lost=1"),("disk=249","disk=164"),
                ("flat=0","flat=5"),("sz=26","sz=1"),("ink=245","ink=39"),("at=90","at=1")):
        assert not data(base+track+nav.replace(a,b,1))["both_navigation_contrasts"]
    edge=("PKX-WALL pull n=7 f=349 open=4 back=3 mask=127 bad=0 rep=0 jump=23 last=891\n"
          "PKX-CHART sheet n=80 us=2000000 p95=51 max=62000 a=5800 b=3220\n")
    tour=base+native+bar+late+later+track
    assert data(tour+edge)["edge_gestures"]["moving_fences_per_second"]==40.0
    lift="PKX-CHART lift us=185000,33000,0,33123,67001,48345,29175\n"
    assert data(tour+edge+lift)["edge_gestures"]["across_lift_us"][:3]==[185000,33000,None]
    newer=lift.replace("PKX-CHART","PKX-FX")
    assert data(tour+edge+newer)["edge_gestures"]["across_lift_us"][:3]==[185000,33000,None]
    assert data(tour+edge+lift.replace("CHART","WALL"))["edge_gestures"]["across_lift_us"][0]==185000
    for part in (lift+lift,lift+newer,lift.replace("185000","1600001"),lift.replace("0,33123","0"),
                 lift.replace("67001","-1")):
        assert "across_lift_us" not in data(tour+edge+part)["edge_gestures"]
    assert "across_lift_us" not in data(tour+lift)["edge_gestures"]
    cpu=''.join(f"PKX-FX cpu i={i} s=4,10500,4500 p=0,0,0 f=10,23000,7100\n" for i in range(3))
    bands=data(tour+edge+cpu)["edge_gestures"]["cpu_windows"]
    assert bands[0]["specialization"]["thread_sum_us"]==10500 and bands[2]["end_ms"]==283000
    for part in (cpu+cpu,cpu.replace("i=2","i=1"),cpu.replace("4,10500","1,10500"),
                 cpu.replace("0,0,0","0,1,0"),cpu.replace("10,23000,7100","0,0,0"),
                 cpu.replace("4500","400"),cpu.replace("4500","4500,7000")):
        assert "cpu_windows" not in data(tour+edge+part)["edge_gestures"]
    cc="PKX-FX cc n=412 d=152 e=19854 r=10241 l=9126 f=2830 kb=52588 all=5 big=5 lk=0 max=114251 sync=48021\n"
    assert data(tour+edge+cc)["edge_gestures"]["submit_profile"]["all"]==5
    for a,b in (("all=5","all=601"),("n=412","n=0"),("max=114251","max=10241"),
                ("e=19854","e=9751")):
        assert "submit_profile" not in data(tour+edge+cc.replace(a,b))["edge_gestures"]
    breakout=("PKX-PERF pulls n=14,8,14,8,14,8,14 ms=350,200,350,200,350,200,350\n"
              "PKX-CHART pulls gpu=123,57,122,90,75,50,88 top=62,44,51,33,36,43,31\n"
              "PKX-PERF worst i=1 k=5 at=181000 gpu=39200 wait=1590\n")
    assert len(data(tour+edge+breakout)["edge_gestures"]["gestures"])==7
    for old,new in (("i=1","i=0"),("k=5","k=15"),("62,44","51,44"),
                    ("350,200","356,200"),("14,8","15,8"),("90,75","5000,75")):
        assert "gestures" not in data(tour+edge+breakout.replace(old,new,1))["edge_gestures"]
    for old,new in (("open=4","open=3"),("back=3","back=1"),("mask=127","mask=123"),
                    ("bad=0","bad=1"),("rep=0","rep=1"),("jump=23","jump=110"),
                    ("last=891","last=20"),("b=3220","b=0"),("n=80","n=351")):
        assert not data(tour+edge.replace(old,new))["edge_gestures"]["open_return_observed"]
    assert not data(tour+edge+edge)["edge_gestures"]["open_return_observed"]
    for old,new in (("n=51","n=50"),("bad=0","bad=1"),("x=83","x=41"),("i=1","i=2"),
                    ("78,82","78,0"),("span=8","span=33"),("126,50","126,2040")):
        assert not data(base+track.replace(old,new,1))["two_tracking_runs"]
    synced=base.replace("busy=2111 cross=70 rise=52","busy=1 cross=1 rise=0")
    window="PKX-PERF gap at=2036 len=680 ok=3288 miss=0 avg=3940\n"
    assert data(synced+window)["quiet_copy"]
    wake="PKX-WALL wake bad=0 again=2 out=0 max=12700\n"
    assert data(synced+window+wake)["wake"]["again"]==2
    recheck=wake.rstrip()+" rr=2 rv=2\n"
    assert data(synced+window+recheck)["wake"]["valid_rereads"]==2
    for suffix in (" rr=3 rv=2"," rr=3 rv=4"," rr=4000 rv=4000"," rr=2"," rv=1",
                   " rr=2 rv=2 rr=2 rv=2"," rr=-2 rv=-1"):
        assert not data(synced+window+wake.rstrip()+suffix+"\n")["wake"]
    assert not data(synced+window+wake+recheck)["wake"]
    beat="PKX-PERF beat n=29310 alt=1 skip=0 near=29000 err=12\n"
    assert data(synced+beat)["notifications"]["near_wrap_percent"]==98.94
    for part in (beat+beat,beat.replace("29000","30000"),beat.replace("err=12","err=2900")):
        assert not data(synced+part)["notifications"]
    for a,b in (("bad=0","bad=1"),("out=0","out=1"),("max=12700","max=3200"),
                ("again=2","again=50000")):
        assert not data(synced+window+wake.replace(a,b))["wake"]
    passive=(synced.replace("sw=6 got=6 f=90","sw=0 got=0 f=0")
             .replace("busy=1 cross=1","busy=0 cross=0")
             +window.replace("ok=3288","ok=3289")+
             "PKX-WALL late sw=0 got=0 f=0 same=0 n=0 us=0 p95=0 max=0 g=0 m=0 v=0 t=0\n"
             "PKX-FX cross a=0 b=0 w=0 d=0\n"
             "stage0dsu: PKX110 interactive Home without charts\n")
    hand=inspect(passive,True,True,[])
    assert hand["interactive_profile"] and hand["quiet_link"] and hand["every_copy_in_window"]
    assert inspect(passive.replace("PKX-FX cross","PKX-CHART cross"),True,True,[])["every_copy_in_window"]
    assert not inspect(passive+"PKX-CHART cross a=0 b=0 w=0 d=0\n",True,True,[])["every_copy_in_window"]
    guard="PKX-WALL guard n=32 c=1477 a=32 t=1488\n"
    assert inspect(passive+wake+guard,True,True,[])["entry_guard"]["t"]==1488
    for part in (guard+guard,guard.replace("n=32","n=33"),guard.replace("c=1477","c=0"),
                 guard.replace("1488","1455"),guard.replace("1488","1600")):
        assert not inspect(passive+wake+part,True,True,[])["entry_guard"]
    assert not inspect(passive.replace("ok=3289","ok=3288")+wake+guard,True,True,[])["entry_guard"]
    lead="PKX-WALL lead n=64 c=1600 a=81 t=1602 p=53\n"
    assert inspect(passive+wake+lead,True,True,[])["entry_guard"]["p"]==53
    for part in (lead+guard,lead+lead,lead.replace("n=64","n=32"),lead.replace("53","65"),
                 lead.replace("p=53",""),lead.replace("t=1602","t=1700")):
        assert not inspect(passive+wake+part,True,True,[])["entry_guard"]
    touch=("PKX-PERF presses=4 moving=3 first_sum=100204 first_max=44955\n"
           "PKX-PERF drag n=88 us=1760000 p50=17 p95=34 max=41100 l25=22 l50=0 q=2150 w=0 g=6123 c=930\n")
    assert not hand["physical_drag"]
    assert inspect(passive+touch,True,True,[])["physical_drag"]["screen_updates_per_second"]==50.0
    tw="PKX-PERF touchwait n=88 sync=88 lock=45 done=3010 cache=3000\n"
    assert inspect(passive+touch+tw,True,True,[])["physical_drag"]["surface_wait"]["other_us"]==68
    finger="PKX-PERF finger n=88 mean=3460 peak=10410 over=8\n"
    def finger_data(s):
        return inspect(passive+s,True,True,[])["physical_drag"].get("gpu_batch")
    assert finger_data(touch+tw+finger)["all_intervals"]
    longer=(touch+tw).replace("=88","=600").replace("1760000","12000000")
    capped=finger_data(longer+finger.replace("n=88","n=512"))
    assert capped and not capped["all_intervals"] and capped["matched_fences"]==512
    captures=(passive+longer+finger.replace("n=88","n=512"))
    assert not inspect(captures,True,True,[])["touch_diagnostics"]
    missing=inspect(captures,False,True,[])
    assert not missing["physical_drag"] and not missing["display_120_confirmed"]
    assert not missing["quiet_link"] and not missing["every_copy_in_window"]
    suspect=missing["touch_diagnostics"]
    assert not suspect["eligible"] and not suspect["ui_300s"] and suspect["gpu_batch"]==capped
    assert suspect["intervals"]==600 and "screen_updates_per_second" not in suspect
    mixed=inspect(captures.replace("busy=0 cross=0","busy=0 cross=2"),True,True,[])
    assert not mixed["physical_drag"] and mixed["touch_diagnostics"]["copy_crossings"]==2
    assert not mixed["touch_diagnostics"]["copy_window_confirmed"]
    assert not inspect(captures,False,False,[])["touch_diagnostics"]
    for anomaly in ("PKX-PERF drag truncated\n","PKX-PERF presses=0\n",
                    "PKX-WALL pages invalid\n","PKX-WALL late invalid\n"):
        assert not inspect(captures+anomaly,False,True,[])["touch_diagnostics"]
    for bad in (captures.replace("max=41100","max=1000"),
                captures.replace("max=41100","max=32000")):
        assert not inspect(bad,False,True,[])["touch_diagnostics"]
    assert "gpu_batch" not in inspect(captures+finger,False,True,[])["touch_diagnostics"]
    room=captures.replace("PKX-PERF finger ","PKX-BAND finger ").replace("PKX-FX cross ","PKX-BAND cross ")
    assert inspect(room,True,True,[])["physical_drag"]["gpu_batch"]==capped
    assert "gpu_batch" not in inspect(room+finger,True,True,[])["physical_drag"]
    assert not inspect(room+"PKX-FX cross a=0 b=0 w=0 d=0\n",True,True,[])["every_copy_in_window"]
    trial=("PKX-BAND test warm=96 skip=2 stop=0\n"
           "PKX-BAND copy method=0 n=512 us=512000 upper=1100 peak=1673 slow=3 cross=0\n"
           "PKX-BAND copy method=1 n=512 us=460800 upper=1000 peak=1550 slow=0 cross=0\n")
    def probe(s):
        return inspect(room+s,True,True,[])["transfer_probe"]
    assert probe(trial)["complete"] and probe(trial)["prefetch"]["mean_us"]==900
    assert not inspect(room+trial,False,True,[])["transfer_probe"]["complete"]
    for old,new in (("skip=2","skip=2900"),("warm=96","warm=90"),("stop=0","stop=2"),
                    ("method=1","method=0"),("460800","2000000"),("slow=3","slow=0"),
                    ("n=512","n=513"),("peak=1550","peak=3200"),("upper=1000","upper=1800")):
        assert not probe(trial.replace(old,new))
    assert not probe(trial+trial)
    early=trial.replace("stop=0","stop=2").replace("peak=1550 slow=0","peak=2101 slow=1")
    assert probe(early)["stop"]==2 and not probe(early)["complete"]
    chosen="PKX-BAND chosen how=2 n=2100 us=1796000 peak=1621 slow=3 stop=0\n"
    default="PKX-BAND chosen how=1 n=0 us=0 peak=0 slow=0 stop=0\n"
    assert probe(trial+chosen)["selection"]["method"]=="prefetch"
    assert probe(trial+chosen)["adaptive_ok"]
    assert "selection" not in probe(trial+default)
    assert "selection" not in probe(trial+chosen+chosen)
    assert "selection" not in probe(trial+chosen.replace("2100","2200"))
    assert "selection" not in probe(trial+chosen.replace("1621","2100"))
    assert not probe(trial+chosen.replace("1621","1850").replace("stop=0","stop=2"))["adaptive_ok"]
    for old,new in (("460800","501761"),("1550 slow=0","1674 slow=1"),
                    ("upper=1000","upper=1125"),("1550 slow=0","1610 slow=4")):
        conservative=trial.replace(old,new)
        assert "selection" not in probe(conservative+chosen)
        assert probe(conservative+default)["adaptive_ok"]
    assert probe(trial.replace("460800","501760")+chosen)["adaptive_ok"]
    compact="PKX-FX tx 96,2,0 512,512000,1100,1673,3,0 512,460800,1000,1550,0,0 2,2100,1796000,1621,3,0\n"
    exercise=(synced.replace("busy=1 cross=1","busy=0 cross=0")+
              window.replace("ok=3288","ok=3289")+late+"PKX-CHART cross a=0 b=0 w=0 d=0\n")
    assert data(exercise+compact)["transfer_probe"]==probe(trial+chosen)
    for glitch in (compact+compact,compact+chosen,compact+trial,compact.replace(",1796000,"," "),
                   compact.replace("96,2,0","96,2"),compact.replace("512,460800","512,-460800")):
        assert not data(exercise+glitch)["transfer_probe"]
    assert not probe(compact)
    assert not data(exercise+trial+chosen)["transfer_probe"]
    peak="PKX-BAND touchpeak n=600 worst=41100 q=1720 setup=30 wait=6012 window=2331 copy=944\n"
    assert inspect(room+peak,True,True,[])["physical_drag"]["peak_interval"]["remaining_us"]==31783
    assert inspect(room+peak,False,True,[])["touch_diagnostics"]["peak_interval"]["queued_us"]==1720
    for bad in (peak+peak,peak.replace("n=600","n=512"),peak.replace("41100","41200")):
        assert "peak_interval" not in inspect(room+bad,True,True,[])["physical_drag"]
    assert not finger_data(touch+finger) and not finger_data(tw+finger)
    for wrong in (finger*2,finger+"PKX-PERF chip a=0\n",finger.replace("n=88","n=87"),
                  finger.replace("3460","0"),finger.replace("10410","8310"),
                  finger.replace("over=8","over=0"),finger.replace("n=88","n=512")):
        assert not finger_data(touch+tw+wrong)
    assert not inspect(passive+tw,True,True,[])["physical_drag"]
    for bad in (tw+tw,tw.replace("n=88","n=87"),tw.replace("3010","3090"),
                tw.replace("sync=88","sync=0"),tw.replace("sync=88","sync=89")):
        assert "surface_wait" not in inspect(passive+touch+bad,True,True,[])["physical_drag"]
    for part in (touch+touch,touch.replace("moving=3","moving=7"),touch.replace("n=88","n=12"),
                 touch.replace("us=1760000","us=0")):
        assert not inspect(passive+part,True,True,[])["physical_drag"]
    assert not data(synced+touch)["physical_drag"]
    assert not hand["quiet_copy"] and not hand["two_filtered_runs"] and not hand["pages"]["complete"]
    for part in (passive+"PKX-CHART id=1\n",passive.replace("got=0","got=6"),
                 passive.replace("interactive","inactive"),passive.replace("late ","early ")):
        assert not inspect(part,True,True,[])["interactive_profile"]
    for change in ("ok=3288","ok=3290"):
        assert not data(passive.replace("ok=3289",change))["every_copy_in_window"]
    assert not data(passive)["interactive_profile"]
    for a,b in (("at=2036","at=3500"),("miss=0","miss=32"),("len=680","len=430"),
                ("rise=0","rise=1"),("ok=3288","ok=3000"),("race=0","race=1")):
        assert not data((synced+window).replace(a,b))["quiet_copy"]
    for old,new in (("still n=2","still n=0"),("set=1","set=2"),("src=1","src=2"),
                    ("snap=1080,166","snap=1080,164"),("s=211 n=168 b=0","s=211 n=168 b=168")):
        assert not data((base+still).replace(old,new,1))["wallpaper"]["static_restored"]
    for old,new in (("b=0 l=168","b=168 l=0"),("src=1","src=3"),("set=2","set=0"),
                    ("1216,0,0,255","1216,0,0,0"),("1080,166,204","1080,230,204")):
        assert not data((base+wall).replace(old,new))["wallpaper"]["static_restored"]
    assert report["pages"]["mean_interval_ms"]==25 and report["pages"]["p95_ms_upper"] is None
    for old,new in (("1216,2640","1216,2600"),("m=36100","m=18000"),("fps=120","fps=60"),
                    ("q=2","q=1"),("reset=96","reset=50"),("18003a","8003a")):
        assert not data(base.replace(old,new))["display_120_confirmed"]
    for old,new in (("soft=51","soft=50"),("drop=0","drop=1"),("flat=0","flat=1"),("ok=50","ok=10")):
        assert not data(base.replace(old,new,1))["two_filtered_runs"]
    for old,new in (("got=6","got=5"),("l25=36","l25=57"),("cross=70","cross=49"),("us=1400000","us=0")):
        assert not data(base.replace(old,new))["pages"]["complete"]
    assert not inspect(base,True,False,cards)["display_120_confirmed"]
    assert not inspect(base,False,True,cards)["two_filtered_runs"]
    assert not data(base+base)["pages"]["complete"]
    print("PASS panel and compositor rates, drag interval bounds, moving filter rejection and missing evidence")


if __name__=='__main__':
    test()
