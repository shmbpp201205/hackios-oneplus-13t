"""Host-only validity checks. None of these examples are phone results."""
from pagani_reversal import interrupted, reversals, tile_values, stock_artwork


def test():
    grid="PKX-FX grid 224558 14,12,0,1,1 LFECDGHMIAJKAB .............. .............. CCCCCCCCC.CC.C\n"
    run=grid+("PKX-WALL turns 16,16,16,0,879373,879373,657133,10028907,9\n"
              "PKX-WALL icon 1,1528,743,235,0,307997,0,1,1,1\n")
    assert interrupted(run,16)["transitions_complete"] and not interrupted(run,32)["transitions_complete"]
    assert interrupted(run.replace("16,16,16","32,32,32"),32)["transitions_complete"]
    assert not interrupted(run,16)["completed"]
    for old,new in [(grid,""),(grid,grid*2),("14,12","14,9"),("224558","115210"),
                    ("JKAB","JKAC"),("16,16,16","16,16,15"),("0,879373","4,879373"),
                    ("235,0","235,1"),("1528","900"),("10028907","400"),
                    ("1,1,1\n","1,1,2\n"),("743,235","743,0"),("743,235","0,235")]:
        assert not interrupted(run.replace(old,new),16).get("transitions_complete"),old
    assert not interrupted(run+run,16)
    page=run.replace("16,16,16","26,26,26").replace("14,12","14,13").replace("MIAJ","MIXJ")
    assert interrupted(page,26)["first_page"]["complete_passes"]==2
    assert not interrupted(page.replace("MIXJ","MIAJ"),26)
    assert not interrupted(page,26)["process_stable"]
    cuts="PKX-ART cuts G4"+"Aq"*12+"BQA1"*6+"Bz\n"
    timed=interrupted(page+cuts,26)["first_page"]["swipe_start"]
    assert timed["delay_upper_ms"][:2]==[880,84]
    assert (timed["by_100_ms"],timed["by_160_ms"],timed["over_300_ms"])==(12,24,1)
    for bad in (cuts*2,cuts[:-2],cuts.replace("G4","Aq"),cuts.replace("BQA1","AAA1"),
                cuts.replace("Bz","__"),cuts.replace("Aq","A!")):
        assert "swipe_start" not in interrupted(page+bad,26)["first_page"]
    fixed="PKX-ART timed "+"A4"*13+"Ak"*13+"\n"
    measured=interrupted(page+fixed,26)["first_page"]["swipe_start"]
    assert measured["trigger"]=="timed" and measured["by_160_ms"]==26 and measured["by_100_ms"]==13
    for bad in (fixed+cuts,fixed*2,fixed.replace("A4","A3"),fixed.replace("Ak","Aj")):
        assert "swipe_start" not in interrupted(page+bad,26)["first_page"]
    chain="PKX-ART chain "+"BK"*13+"Aw"*13+" 3ffffff,3\n"
    assert not interrupted(page+chain,26)["transitions_complete"] # first motion too late
    page=page.replace("879373,879373","130220,879373")
    observed=interrupted(page+chain,26)
    assert observed["transitions_complete"] and observed["first_page"]["input_cycles"]
    assert observed["first_page"]["before_swipe"]==[1,2]
    partial=interrupted(page+chain.replace("3ffffff","1fffff"),26)
    assert partial["first_page"]["input_cycles"] and not partial["transitions_complete"]
    assert partial["first_page"]["no_observed_motion"]==5
    for broken in ("",fixed,chain*2,chain[:-5],chain.replace("Aw ","AA "),chain.replace("BK","B!")):
        reading=interrupted(page+broken,26,True)
        assert not reading["transitions_complete"] and not reading["first_page"].get("input_cycles")
    for wrong in (chain.replace(",3",",4000000"),chain.replace("3ffffff","3fffffe"),
                  chain.replace("3ffffff","4ffffff"),chain.replace("3ffffff,3","3,4")):
        assert "swipe_start" not in interrupted(page+wrong,26)["first_page"]
    active="PKX-ART load 405 225005\nPKX-ART active 405 1 226121\nPKX-ART active 405 8 236644\n"
    bg="PKX-ART queue 405\nPKX-ART bg 405 1 228002\nPKX-ART bg 405 8 236120\n"
    assert interrupted(run+active+bg,16)["offline_background_callbacks_at_least"]==8
    for invalid in (bg+bg,bg.replace("queue 405","queue 406"),bg.replace("8 236120","8 225100")):
        assert "offline_background_callbacks_at_least" not in interrupted(run+active+invalid,16)
    warm="PKX-ART warm 2074210,400000,2,9,1\n"
    measured=interrupted(run+active+warm,16)
    assert measured["completed"] and measured["process_stable"]
    sample="PKX-ART stack m405,5,3,15,0,ABC123DEF456\nPKX-ART stack m405,9,3,15,0,ABC123DEF456\n"
    assert not interrupted(run+active+sample,16)["main_queue"]["progressed"]
    ok=interrupted(run+active+sample.replace(",9,3,",",9,8,")+"PKX-ART ctl unavailable\n",16)
    assert ok["main_queue"]["all_eight_delivered"] and ok["controller_offline_reply"]
    for mismatch in (sample*2,sample.replace(",5,3,",",5,8,"),sample.replace(",15,",",16,"),
                     sample.replace("ABC123","ABC"),sample.replace("m405,9","m406,9")):
        assert "main_queue" not in interrupted(run+active+mismatch,16)
    crash="PKX-ART exit 1,66,-1,11,2,0xb\n"
    hung="PKX-ART exit 3,405,-1,9,10,0x8badf00d\n"
    bad=interrupted(run+active+warm+crash*3+hung,16)
    assert bad["watchdog_terminations"]==1
    assert bad["transitions_complete"] and not bad["completed"]
    assert len(bad["process_exits"])==2 and bad["process_exits"][1]["watchdog"]
    second=interrupted(run+active+hung+"PKX-ART load 521 237219\n",16)
    assert second["lifecycle_observed"] and second["first_load_to_active_ms"]==1116
    assert not second["completed"] and second["settings_loads"]==2
    for addition in (crash,hung,active,"PKX-ART exit damaged\n","PKX-ART fault 66,11,0,0,0\n",
                     "PKX-ART active 888 1 260000\n","PKX-EXIT SpringBoard 2\n"):
        assert not interrupted(run+active+addition,16)["completed"]
    assert not interrupted(run.replace("0,1,1,1\n","0,1,2,1\n")+active,16)["completed"]
    assert measured["settings"]["load_to_active_ms"]==1116
    assert measured["settings"]["active_notifications_at_least"]==8
    intervals=("PKX-ART frames 0 15,122,2346154,26000,44120,8,0\n"
               "PKX-ART frames 1 15,455,6909090,25000,113452,16,3\n")
    grouped=interrupted(run+active+intervals,16)["animation_intervals"]
    assert grouped["return"]["ge_50_ms"]==3 and grouped["open"]["observed_hz"]==52
    for wrong in (intervals*2,intervals.replace("15,455","16,455"),intervals.replace("455","1500"),
                  intervals.replace("16,3","16,0"),intervals.replace("26000","25001")):
        assert "animation_intervals" not in interrupted(run+active+wrong,16)
    assert measured["subsequent"]["interrupted_by_160_ms"]==9
    assert "settings" not in interrupted(run+active.replace("405 1","222 1"),16)
    assert "settings" not in interrupted(run+active+active,16)
    assert "subsequent" not in interrupted(run+warm.replace(",9,1",",14,8"),16)
    groups=("PKX-PERF rush 0 340,5798952,74923,21,4,0\n"
            "PKX-PERF rush 1 287,4003910,50348,3,1,0\n")
    mock={"pages":{"counters":{"f":400},"complete":True},
          "repeat":{"counters":{"f":325},"votes_complete":True},"every_copy_in_window":False}
    data=reversals(groups,mock)
    assert data["completed"] and not data["all_copies_in_window"]
    assert not reversals(groups+groups,mock)["completed"]
    assert not reversals(groups.replace("74923","23000"),mock)["completed"]
    assert not reversals(groups.replace("287","501"),mock)["completed"]
    for i,pool,lo,hi in ((0,"FX",106000,145000),(1,"FX",182000,221000),(2,"WALL",215000,241000)):
        tile=f"PKX-{pool} tiles {i} {lo} "+84*"_"
        sample=reversals(groups+tile,mock)["fixed_grid_samples"]
        assert len(sample)==1 and len(sample[0]["tiles"])==14
        assert sample[0]["tiles"][13]==dict(row=4,column=2,rgb=[255]*3,spread=255,pale_15=15)
        assert not reversals(groups+tile.replace(str(lo),str(hi)),mock)["fixed_grid_samples"]
    for invalid in ("",83*"A",84*"!",85*"z"):
        try: tile_values(invalid)
        except ValueError: continue
        raise AssertionError(invalid)
    first=grid.replace("224558","103197").replace("0,1,1 ","0,1,0 ").replace("IAJK","IXJK").replace("14,12,0","14,13,0")
    art=[{"index":0,"time_ms":111231,"tiles":tile_values("_"*84)}]
    assert not stock_artwork(first,art)["all_five_in_range"]
    for slot,values in ((13,(181,181,184,143,4)),(10,(247,201,211,212,11)),
                        (9,(254,122,118,227,2)),(11,(159,139,120,255,0)),
                        (3,(148,207,255,255,5))):
        art[0]["tiles"][slot].update(rgb=list(values[:3]),spread=values[3],pale_15=values[4])
    assert stock_artwork(first,art)["all_five_in_range"]
    import base64
    def encode(tile):
        b=bytes(tile["rgb"]+[tile["spread"],tile["pale_15"]<<4])
        return base64.urlsafe_b64encode(b)[:6].decode()
    after="PKX-ART final 260335 "+"".join(encode(art[0]["tiles"][slot]) for slot in (13,10,9,11,3))+"\n"
    launches=first+run.replace("16,16,16","32,32,32").replace("IAJK","IXJK").replace("14,12,0","14,13,0")
    assert stock_artwork(launches+after,art)["after_returns"]["consistent"]
    assert not stock_artwork(launches+after[:-7]+"______\n",art)["after_returns"]["consistent"]
    for wrong in (after*2,after.replace("260335","222000"),after[:-2]):
        assert "after_returns" not in stock_artwork(launches+wrong,art)
    assert not stock_artwork(first.replace("IXJK","IAJK"),art)["all_five_in_range"]
    assert not stock_artwork(first*2,art)
    assert not stock_artwork(first.replace("103197","114000"),art)
    source="PKX-ART icon 5,1,141,200,253,255,8\n"
    assert stock_artwork(first+source,art)["icons"]["MobileMail"]["source"]["bundle_art"]
    assert not stock_artwork(first+source*2,art)
    art[0]["tiles"][3]["pale_15"]=10
    assert not stock_artwork(first+source,art)["all_five_in_range"]
    print("PASS marked Settings cycle, rapid page turns, rejected stale or contradictory grid samples")


if __name__=="__main__":
    test()
