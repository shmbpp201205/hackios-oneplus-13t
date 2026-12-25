"""Distinguish link activity, iOS refresh, completed motion and backdrop fidelity."""
from pathlib import Path
import argparse
import json
import re


def copy_records(log,interactive,exercise):
    """Decode the same 21 fields in the interactive and gesture formats.
    The compact packet has no optional fields and must stand on its own.
    Never use one source to fill missing observations in the other.
    """
    lines=log.splitlines()
    brief=[x for x in lines if x.startswith("PKX-FX tx ")]
    head=[x for x in lines if x.startswith("PKX-BAND test ")]
    bins=[x for x in lines if x.startswith("PKX-BAND copy ")]
    decision=[x for x in lines if x.startswith("PKX-BAND chosen ")]
    if not brief:
        return (head,bins,decision) if interactive else ([],[],[])
    if interactive or not exercise or head or bins or decision or len(brief)!=1:
        return [],[],[]
    pieces=brief[0].removeprefix("PKX-FX tx ").split(" ")
    if len(pieces)!=4 or any(not re.fullmatch(r"[0-9]{1,12}(?:,[0-9]{1,12}){"+str(n-1)+"}",s)
                              for n,s in zip((3,6,6,6),pieces)):
        return [],[],[]
    start,left,right,selection=(v.split(",") for v in pieces)
    head=["PKX-BAND test warm={} skip={} stop={}".format(*start)]
    bins=["PKX-BAND copy method={} n={} us={} upper={} peak={} slow={} cross={}".format(i,*bucket)
          for i,bucket in enumerate((left,right))]
    decision=["PKX-BAND chosen how={} n={} us={} peak={} slow={} stop={}".format(*selection)]
    return head,bins,decision


def inspect(k, stable, hardware, cards, *, rapid=False, launch_only=False, cadence=False):
    def items(marker):
        for line in k.splitlines():
            if line.startswith(marker):
                yield {key:val for key,val in re.findall(r"\b([a-z][a-z0-9_]*)=([^ \n]+)",line)}
    def rows(marker,fields):
        out=[]
        for record in items(marker):
            if all(record.get(key,"").isdigit() for key in fields.split()):
                out.append({key:int(record[key]) for key in fields.split()})
        return out
    def only(marker,fields):
        candidates=rows(marker,fields)
        return candidates[0] if len(candidates)==1 else {}
    start=only("PKX-PERF scan us=","us f m t r q hz")
    end=only("PKX-PERF scan_end ","us f m t hz")
    lines=only("PKX-PERF lines ","lo hi reset")
    ui=only("PKX-WALL fps=","fps scale")
    mode=re.findall(r"PKX-PERF scan us=.*? mode=([0-9a-f]+)",k)
    link={}
    if end and end["us"]>0:
        link={"interface_hz":round(end["f"]*1e6/end["us"],3),
              "transfer_hz":round(end["m"]*1e6/end["us"],3)}
    link_counts=bool(link and end["us"]>=280_000_000 and
                 abs(end["m"]-end["f"])<=4 and all(115<=v<=125 for v in link.values()))
    link_ok=bool(stable and link_counts)
    panel_counters=bool(link_counts and hardware and start and lines and
        800000<=start["us"]<=1500000 and start["q"]==2 and len(mode)==1 and int(mode[0],16)&(1<<20)
        and start["hz"]==end["hz"]==120
        and 2640<=lines["lo"]<lines["hi"]<=5400 and lines["hi"]-lines["lo"]>2000
        and all(110<=n*1e6/start["us"]<=126 for n in (start["f"],start["m"],lines["reset"],start["r"])))
    observed_link=bool(panel_counters and ui and ui["fps"]==120 and ui["scale"]==300 and
        re.findall(r"PKX-WALL fps=.*? native=([0-9,]+)",k)==["1216,2640"])
    qualified=bool(stable and observed_link)
    edges=rows("PKX-WALL edge ","s n b l c v r")
    margin_evidence=bool(stable and hardware and len(edges)>=3 and
        all(e["n"]==168 and e["c"]>60 and e["l"]>90 and e["b"]<16 and
            e["v"]>=4 and e["r"]>=32 for e in edges[-2:]))
    def image_stats(prefix):
        out=[]
        for row in items(prefix):
            match=re.fullmatch(r"(\d+),(\d+),(\d+),(\d+)",row.get("snap",""))
            if not match: continue
            width,spread,peak,alpha=map(int,match.groups())
            if width<600 or width>3000 or not 0<=spread<=peak<=255 or alpha>255: continue
            out.append({"width":width,"spread":spread,"peak":peak,"alpha":alpha,
                        "opaque_black":peak==0 and alpha==255,
                        "contrast":spread>=32 and alpha>=240})
        return out
    snapshots=image_stats("PKX-WALL scene ")
    originals=image_stats("PKX-WALL asset ")
    replaces=rows("PKX-WALL replica ","n src set")
    stills=rows("PKX-WALL still ","n src set")
    # Distinguish an original poster from a working static Home replica. A
    # successful image assignment alone says nothing about final presentation.
    restore=next((x for x in replaces if x["src"] in (1,2) and 0<x["set"]<=x["n"]<=3),None)
    via="replica" if restore else None
    if not replaces and len(stills)==1 and 1<=stills[0]["n"]<=3 and stills[0]["src"]==stills[0]["set"]==1:
        restore=stills[0]
        via="window"
    restored=bool(restore and margin_evidence and len(snapshots)==2 and
                  snapshots[0]["opaque_black"] and snapshots[1]["contrast"] and
                  snapshots[1]["width"]==1080)
    if via=="window":
        restored=bool(restored and len(originals)==1 and originals[0]==snapshots[1])
    results=[]
    for r in items("PKX-WALL move "):
        if not all(r.get(key,"").isdigit() for key in ("i","n","ok","drop")):continue
        if not all(re.fullmatch(r"\d+,\d+,\d+",r.get(key,"")) for key in ("soft","flat")):continue
        idx,n,changes,invalid=[int(r[key]) for key in ("i","n","ok","drop")]
        soft=list(map(int,r["soft"].split(",")))
        flat=list(map(int,r["flat"].split(",")))
        result={"id":idx,"samples":n,"changes":changes,"invalid":invalid,
                "soft":soft,"flat":flat,"all_moving_edges_ok":False}
        match=[c for c in cards if c["ordinal"]==idx and c.get("timing_valid") and c.get("control_ok")]
        if len(match)==1:
            c=match[0]
            result["changes_per_sec"]=c["pattern_change_rate"]
            result["p95_ms_upper"]=c["p95_ms_upper"]
            result["all_moving_edges_ok"]=bool(hardware and stable and n>=20 and invalid==0 and
                n==c["intervals"]+1 and changes==c["changes"] and n>changes>=8 and
                all(s==n for s in soft) and not any(flat))
        results.append(result)
    metal=set(int(p) for p in re.findall(r"PKX-WALL metal (?:MercuryPosterExtension|CollectionsPoster) hw=1 pid=(\d+)",k))
    outputs=rows("PKX-WALL draw ","pid c n")
    producer=any(o["pid"] in metal and o["n"]>0 for o in outputs)
    # CollectionsPoster can hand CALayers to the render server without ever
    # submitting its own Metal draw. Require both the active lock layers and
    # native-size SpringBoard images. A decoded file alone is insufficient.
    layers=rows("PKX-WALL ca ","t r p l i s k d v")
    active={r["t"] for r in layers if r["t"] in (2,12,59) and 2<=r["r"]<=r["l"]<=1024 and
            1<=r["p"]<=r["r"] and 2<=r["i"]<=r["l"] and
            r["k"]==15 and r["d"]==3 and 12<=r["v"]<=15}
    home_collection=bool(stable and hardware and margin_evidence and
        "PKX110 native Titanium 7580 405w collection available" in k and
        re.search(r"^PKX-WALL metal CollectionsPoster hw=1 pid=[1-9]\d*$",k,re.M) and
        len(active)>=2 and not replaces and not stills and
        len(snapshots)==2 and all(s["width"]==1216 and s["contrast"] and
                                   s["alpha"]==255 for s in snapshots))
    collection=bool(home_collection and
        all(e["n"]==168 and e["b"]<16 and e["c"]>60 and e["r"]>=32 for e in edges))
    # The 58 s sample can precede CollectionsPoster startup. Keep that
    # observation intact and separately check completed frames before the
    # first gesture. Never interpolate across seconds with no presents.
    opening={}
    records=list(items("PKX-FX start "))
    early=only("PKX-FX start ","t up n first last")
    if early and len(records)==1 and all(
            re.fullmatch(r"[0-9a-f]{1,12}",records[0].get(k,"")) for k in ("seen","good","dark")):
        seen,good,dark=(int(records[0][k],16) for k in ("seen","good","dark"))
        first,last,up=(early[k] for k in ("first","last","up"))
        valid=bool(1<=seen.bit_count()<=early["n"]<=1200 and not (good|dark)&~seen and
            (not good and first==last==0 or 48000<=first<=last<96000 and
             first//1000-48==(good&-good).bit_length()-1 and last//1000-48==good.bit_length()-1))
        if valid:
            def seconds(mask):
                return [i+48 for i in range(48) if (mask>>i)&1]
            # Discard the first second and the gesture's own second. A
            # black-to-color transition can set both bits in the first one.
            covered=[s for s in seconds(seen) if first and first//1000<s<up//1000]
            opening={**early,"seen_seconds":seconds(seen),"color_seconds":seconds(good),
                     "black_seconds":seconds(dark),"ms_before_swipe":up-first if first and up else None,
                     "before_swipe":bool(home_collection and 55000<=up-early["t"]<56000 and
                         48000<=first<up<96000 and len(covered)>=2 and
                         all(s in seconds(good) and s not in seconds(dark) for s in covered))}
    pages=only("PKX-WALL pages ","sw got f same lag n busy cross rise race")
    intervals=only("PKX-PERF pages ","n us p50 p95 max l25 l50 q w g c")
    gap=only("PKX-PERF gap ","at len ok miss avg")
    wake={}
    raw_wake=[s for s in k.splitlines() if s.startswith("PKX-WALL wake ")]
    if len(raw_wake)==1:
        w=re.fullmatch(r"PKX-WALL wake bad=(\d{1,10}) again=(\d{1,10}) out=(\d{1,10}) "
                       r"max=(\d{1,10})(?: rr=(\d{1,10}) rv=(\d{1,10}))?",raw_wake[0])
        if w:
            wake={field:int(val) for field,val in zip(
                ("bad","again","out","max","rereads","valid_rereads"),w.groups()) if val is not None}
    if not (gap and wake and wake["bad"]<=wake["out"]==gap["miss"] and
            wake["again"]<=10*(gap["ok"]+gap["miss"]) and
            wake.get("valid_rereads",0)<=wake.get("rereads",0)<=gap["ok"]+gap["miss"] and
            wake.get("rereads",0)-wake.get("valid_rereads",0)<=wake["out"] and
            gap["avg"]<=wake["max"]<300_000_000):
        wake={}
    beat=only("PKX-PERF beat ","n alt skip near err")
    if (qualified and beat and 100<=beat["n"]<500_000 and
            max(beat["near"],beat["skip"])<=beat["n"] and beat["err"]<=1375):
        beat.update(near_wrap_percent=round(100*beat["near"]/beat["n"],2),
                    mean_distance_us=round(beat["err"]*8308/2750,1))
    else:
        beat={}
    def dock_sample(name):
        marker="PKX-FX "+name+" "
        fields="n g m d b w f j rep lo hi dt r s"
        lines=[s[len(marker):] for s in k.splitlines() if s.startswith(marker)]
        if len(lines)!=1: return {}
        if re.fullmatch(r"\d{1,9}(,\d{1,9}){13}",lines[0]):
            return dict(zip(fields.split(),map(int,lines[0].split(","))))
        return only(marker,fields)
    bar=dock_sample("dock")
    vote_keys=[name for name in ("PKX-FX load ","PKX-WALL load ") if name in k]
    votes=only(vote_keys[0],"n lo hi avg min max") if len(vote_keys)==1 else {}
    timestamps=rows("PKX-PERF sec=","sec min_free max_wire tsens")
    speed=only("PKX-PERF mhz=","mhz peak changes touch limit drain errors")
    heat={}
    sample_rows=list(items("PKX-FX heat "))
    peak=only("PKX-FX heat ","at ch")
    if len(sample_rows)==1 and peak and re.fullmatch(r"\d{3,5}(,\d{3,5}){10}",sample_rows[0].get("v","")):
        moments=(15,25,35,45,55,65,75,85,95,135,235)
        hottest=[divmod(int(n),100) for n in sample_rows[0]["v"].split(",")]
        def channel(k):
            return k//16<4 and k%16<(15,7,16,9)[k//16]
        if (channel(peak["ch"]) and peak["at"]<=245 and
                all(0<t<650 and channel(ch) for t,ch in hottest)):
            heat={"through_sample":245,"peak_sample":peak["at"],"peak_channel":peak["ch"],
                  "hotspots":[dict(sample=i,tenths_c=t,channel=ch) for i,(t,ch) in zip(moments,hottest)]}
    page_report={"counters":pages,"drag":intervals,"complete":False}
    turns=24 if rapid else 6
    budgets=(24*190000,24*150000) if rapid else (3000000,3000000)
    if (hardware and stable and pages and intervals and pages["sw"]==pages["got"]==turns
        and 0<intervals["n"]<=pages["f"]-turns and 0<intervals["us"]<=budgets[0]
        and 0<=intervals["l50"]<=intervals["l25"]<=intervals["n"]
        and 0<intervals["p50"]<=intervals["p95"]<=101
        and 0<=pages["rise"]<=pages["cross"]<=pages["n"] and pages["n"]>=pages["f"]):
        page_report.update(complete=True,
            mean_interval_ms=round(intervals["us"]/intervals["n"]/1000,3),
            new_fences_per_second=round(intervals["n"]*1e6/intervals["us"],2),
            p95_ms_upper=intervals["p95"] if intervals["p95"]<101 else None,
            max_ms=round(intervals["max"]/1000,3),
            no_source_changes=pages["race"]==0,
            intervals_ge_25ms_fraction=round(intervals["l25"]/intervals["n"],3),
            busy_rise_fraction=round(pages["rise"]/pages["n"],4))
    filtered=bool([r["id"] for r in results]==[1,2] and all(r["all_moving_edges_ok"] for r in results))
    tracks=[]
    for row in items("PKX-FX follow "):
        if not all(row.get(f,"").isdigit() for f in ("i","n","bad","x")): continue
        if not all(re.fullmatch(r"\d+,\d+,\d+",row.get(f,"")) for f in ("y","span","abs")): continue
        idx,n,bad,x=(int(row[k]) for k in ("i","n","bad","x"))
        y,span,err=([int(x) for x in row[f].split(",")] for f in ("y","span","abs"))
        match=[r for r in results if r["id"]==idx and r["samples"]==n]
        tracks.append({"id":idx,"frames":n,"invalid":bad,"raw_range":x,"ranges":y,
                       "error_ranges":span,"absolute_sum":err,
                       "mean_absolute_px":[round(e/n,2) for e in err] if n else None,
                       "tracked":bool(filtered and len(match)==1 and 20<=n<=4096 and not bad and
                                      72<=x<=90 and all(abs(a-x)<=18 for a in y) and
                                      max(span)<=24 and max(err)<=20*n)})
    follow_ok=bool([r["id"] for r in tracks]==[1,2] and all(r["tracked"] for r in tracks))
    # A real UINavigationBar on a marked disposable strip. These two
    # aggregates cannot certify the look of another app's navigation bar.
    nav=[]
    bar_lines=[s for s in k.splitlines() if s.startswith(("PKX-FX back ","PKX-FX ring ","PKX-FX rim "))]
    probe_offsets=(23,27,32,37,42,47,52,56,60,64,68,72,78,90,112,145)
    for line in bar_lines:
        arc=re.fullmatch(r"PKX-FX (?:ring|rim) ([0-9]{1,5}(?:,[0-9]{1,5}){14}) ([0-9a-fA-F]{32}(?:[0-9a-fA-F]{8})?)",line)
        rim=None
        if arc:
            fields=arc[1].split(",")
            if line.startswith("PKX-FX rim ")!=(len(arc[2])==40): continue
            if len(arc[2])==40:
                rim=list(bytes.fromhex(arc[2][32:]))
                if rim[0]>rim[1] or rim[2]>rim[3]: continue
        else:
            match=re.fullmatch(r"PKX-FX back i=(\d+) n=(\d+) lost=(\d+) bad=(\d+) ok=(\d+) "
                               r"flat=(\d+) bg=(\d+) disk=(\d+) ink=(\d+) lo=(\d+) hi=(\d+) "
                               r"at=(\d+),(\d+) sz=(\d+),(\d+)",line)
            if not match: continue
            fields=match.groups()
        i,n,lost,bad,ok,flat,bg,disk,ink,lo,hi,x,y,w,h=map(int,fields)
        same=[r for r in results if r["id"]==i and r["all_moving_edges_ok"]]
        valid=bool(i in (1,2) and len(same)==1 and same[0]["samples"]==n and 20<=n<=512
                   and ok==n and lost==bad==0 and flat<=n and lo<=disk<=hi<=255
                   and hi-lo<=6 and 11<=w<=51 and 24<=h<=68 and 10<=x<=280-w
                   and 96<=2*x+w-1<=424 and 410<=y<=622-h and max(bg,ink)<=255)
        contrast=bool(valid and not flat and disk>=bg+4 and
                      (i==1 and 216<=bg<=248 and lo>=242 and ink<=97 or
                       i==2 and bg<=55 and hi<=110 and ink>=161))
        nav.append(dict(id=i,samples=n,missing=lost,invalid=bad,accepted=ok,flat=flat,
                        background=bg,button=disk,arrow=ink,minimum=lo,maximum=hi,
                        chevron=[x,y,w,h],consistent=valid,contrast=contrast))
        if arc and valid:
            nav[-1].update(probe_offsets_px=list(probe_offsets),probe_right=list(bytes.fromhex(arc[2][:32])))
            # Guard against a legacy build that placed the feature define
            # after the include. Zero padding is not an observed black rim.
            if rim and any(rim):
                nav[-1].update(rim_right=rim[:2],rim_top=rim[2:])
    nav_ok=bool(qualified and follow_ok and len(bar_lines)==2 and
                len({line.split()[1] for line in bar_lines})==1 and
                [r["id"] for r in nav]==[1,2] and all(r["contrast"] for r in nav))
    # Detect complete dropouts/large jumps in the Home strips separately
    # from the material chart. A black or motionless page cannot validate it.
    def dock_check(dock,counts):
        return bool(page_report["complete"] and dock and counts and home_collection and filtered and
            page_report["no_source_changes"] and dock["g"]==dock["m"]==turns and
            48<=dock["n"] and abs(dock["n"]-counts["f"])<=2 and
            4*turns<=dock["d"]<=dock["n"]-turns and dock["rep"]==counts["same"]==0 and
            12<dock["lo"]<=dock["hi"]<243 and 2<dock["r"]<=dock["s"]<=255 and
            not any(dock[v] for v in ("b","w","f","j")) and dock["dt"]<=40)
    dock_ok=dock_check(bar,pages)
    late=only("PKX-WALL late ","sw got f same n us p95 max g m v t")
    late_bar=dock_sample("later")
    repeat={}
    if (page_report["complete"] and late and late["sw"]==late["got"]==turns and
            0<late["n"]<=late["f"]-turns and pages["f"]+late["f"]<=pages["n"] and
            0<late["us"]<=budgets[1] and 0<late["p95"]<=101 and 0<late["max"]<=late["us"]):
        repeat={"counters":late,"mean_interval_ms":round(late["us"]/late["n"]/1000,3),
                "new_fences_per_second":round(late["n"]*1e6/late["us"],2),
                "dock_motion":late_bar,"dock_no_dropouts":dock_check(late_bar,late),
                "votes_complete":bool(speed and late["v"]==late["f"] and
                    0<late["m"]<=speed["peak"] and 0<late["t"]<650)}
    # The aggregate 'g' field is the whole wait for all swap surfaces.
    # Split only the part timed inside the native layer-0 wait function.
    waits=[]
    measurements=[s for s in k.splitlines() if s.startswith("PKX-PERF waits ")]
    if repeat and len(measurements)==1:
        row=r"(\d{1,9}(?:,\d{1,9}){4})"
        record=re.fullmatch(r"PKX-PERF waits a="+row+" b="+row,measurements[0])
        if record:
            for raw,ref in zip(record.groups(),(intervals,late)):
                n,synced,lock,fence,cache=map(int,raw.split(","))
                total=ref["g"]
                if (n!=ref["n"] or synced>n or (not synced and cache) or
                        lock+fence+cache>total or total>ref["max"] or total*n>ref["us"]):
                    waits=[]
                    break
                waits.append(dict(samples=n,synced=synced,lock_us=lock,completion_us=fence,
                                  cache_us=cache,other_us=total-lock-fence-cache,total_us=total))
    def match_batch(expected,n,avg,peak,over):
        # Only complete samples count. SOP/EOP can overlap the wait.
        if (n!=expected or not 0<n<=512 or not 0<avg<=peak<=10000000 or
                over>n or (not over and peak>8333) or (over and peak<8333) or
                (avg+1)*n<over*8333 or avg*n>over*peak+(n-over)*8334):
            return {}
        return dict(matched_fences=n,mean_execution_us=avg,peak_execution_us=peak,
                    over_120hz_interval=over)
    gpu_jobs=[]
    jobs=[s for s in k.splitlines() if s.startswith("PKX-PERF chip ")]
    if waits and len(jobs)==1 and "PKX-PERF peak " not in k:
        seq=r"(\d{1,8}(?:,\d{1,8}){3})"
        stamp=re.fullmatch(r"PKX-PERF chip a="+seq+" b="+seq,jobs[0])
        if stamp:
            for raw,w in zip(stamp.groups(),waits):
                job=match_batch(w["samples"],*map(int,raw.split(",")))
                if not job:
                    gpu_jobs=[]
                    break
                gpu_jobs.append(job)
    # Averages over backboardd commits in wall-clock windows. These
    # include release and idle work. Never divide by drag fence counts.
    texture_windows=[]
    reads=[s for s in k.splitlines() if s.startswith("PKX-FX slices ")]
    if len(reads)==1 and gpu_jobs:
        seq=r"(\d{1,8}(?:,\d{1,8}){6})"
        split=re.fullmatch(r"PKX-FX slices a="+seq+" b="+seq,reads[0])
        if split:
            for raw,start_s in zip(split.groups(),(112,188)):
                n,r,d,f,kb,extra,fail=map(int,raw.split(","))
                if (not 10<=n<=5000 or min(r,d,f)<1 or
                        n*(r+d+f)>18_000_000 or not 0<extra<1024 or
                        not 0<kb<=(extra+1)*1024):
                    texture_windows=[]
                    break
                texture_windows.append(dict(start_s=start_s,end_s=start_s+16,commits=n,
                        refresh_us=r,encode_loop_us=d,flush_us=f,unchanged_split_kib=kb,
                        extra_parts_per_commit=extra,read_failures_or_overflows=fail))
    quiet_link=bool(qualified and pages and gap and pages["n"]>=1000 and
            gap["at"]<2750 and 505<=gap["len"]<=1030 and gap["avg"]<=8550 and
            pages["n"]-4<=gap["ok"]<=pages["n"] and gap["miss"]==0 and
            pages["rise"]==pages["race"]==0 and pages["busy"]<=4 and pages["cross"]<=4)
    synchronized=quiet_link and page_report["complete"]
    peaks={}
    worst=list(items("PKX-PERF peak "))
    if len(worst)==1:
        for i,s in (("a",intervals),("b",late)):
            vals=worst[0].get(i,"")
            if not s or not re.fullmatch(r"\d+(,\d+){5}",vals): continue
            total,queue,setup,gpu,window,copy=map(int,vals.split(","))
            if not total or total!=s["max"] or max(queue,setup,gpu,window,copy)>300000000: continue
            peaks[i]=dict(elapsed_us=total,queue_age_us=queue,setup_us=setup,gpu_wait_us=gpu,
                          ready_to_show_us=window,copy_us=copy,
                          before_presenter_us=max(0,total-setup-gpu-window-copy))
    markers=[name for name in ("PKX-FX cross ","PKX-CHART cross ","PKX-BAND cross ") if name in k]
    cross=only(markers[0],"a b w d") if len(markers)==1 and len(list(items(markers[0])))==1 else {}
    if not (cross and pages and max(cross["w"],cross["d"])<=pages["rise"] and
            ((not pages["rise"] and not cross["a"] and not cross["b"]) or
             (pages["rise"] and 0<cross["a"]<=cross["b"]<340000))):
        cross={}
    # A passive visit has no gesture intervals. Never count it as a passed
    # motion benchmark, even if every copy made the quiet window.
    observed_idle=bool(quiet_link and cross and not any(cross.values()) and
                       gap["ok"]==pages["n"] and pages["busy"]==pages["cross"]==0)
    # Each timing is a separate maximum. They may be from different frames.
    lead=list(items("PKX-WALL lead "))
    guard=only("PKX-WALL lead ","n c a t p") if lead else only("PKX-WALL guard ","n c a t")
    if not (observed_idle and wake and guard and len(list(items("PKX-WALL guard ")))+len(lead)==1 and
            0<guard["n"]==min(gap["len"]-528,64 if lead else 32) and guard.get("p",0)<=guard["n"] and
            0<guard["c"] and
            max(guard["a"],guard["c"])<=guard["t"]<=guard["a"]+guard["c"]<=300000000):
        guard={}
    interactive=bool(k.splitlines().count("stage0dsu: PKX110 interactive Home without charts")==1
                     and "PKX-CHART " not in k and not cards and pages and late
                     and all(r[key]==0 for r in (pages,late) for key in ("sw","got","f","same"))
                     and not any(late[x] for x in ("n","us","max","v")))
    # An isolated launch run deliberately has empty page-turn windows.
    # Require the explicit lab records. Never infer a successful page swipe.
    isolated=bool(launch_only and rapid and not interactive and cards and pages and late
                  and all(r[key]==0 for r in (pages,late) for key in ("sw","got","f","same"))
                  and not any(late[x] for x in ("n","us","max","v"))
                  and [s for s in k.splitlines() if s.startswith("PKX-PERF rush ")]==
                      [f"PKX-PERF rush {i} 0,0,0,0,0,0" for i in range(2)]
                  and len(re.findall(r"^PKX-WALL turns [1-9]\d?,",k,re.M))==1)
    transfer_probe={}
    probe,bins,chosen=copy_records(k,interactive,isolated or bool(pages and cards and pages["sw"]==turns))
    if observed_link and len(probe)==1 and len(bins)==2 and cross:
        head=re.fullmatch(r"PKX-BAND test warm=(\d{1,2}) skip=(\d{1,6}) stop=([0-3])",probe[0])
        samples=[]
        for i,row in enumerate(bins):
            match=re.fullmatch(r"PKX-BAND copy method=([01]) n=(\d{1,3}) us=(\d{1,12}) "
                r"upper=(\d{1,9}) peak=(\d{1,9}) slow=(\d{1,3}) cross=(\d{1,3})",row)
            if not match: break
            method,n,total,upper,peak,slow,overlap=map(int,match.groups())
            if (method!=i or n>512 or not n or not peak<=total<=n*peak or
                    not 0<upper<=peak+24 or max(slow,overlap)>n or
                    bool(slow)!=(peak>=1600) or total>300000000 or
                    (upper<=2100 and upper%25)): break
            samples.append(dict(frames=n,total_us=total,mean_us=round(total/n,2),
                                p95_us_upper=upper,peak_us=peak,at_least_1600_us=slow,
                                crossed=overlap))
        if head and len(samples)==2:
            warm,skipped,stop=map(int,head.groups())
            a,b=samples
            n=a["frames"]+b["frames"]
            if (warm==96 and warm+skipped+n<=pages["n"] and a["frames"]==2*(n//4)+int(n%4!=0)
                    and a["crossed"]+b["crossed"]<=pages["rise"] and
                    (stop==2)==bool(b["crossed"] or b["peak_us"]>=2100) and
                    (stop!=3 or (a["frames"]==b["frames"] and a["frames"]>=32 and
                                  b["total_us"]*100>a["total_us"]*115))):
                transfer_probe=dict(warm=warm,excluded=skipped,stop=stop,
                    baseline=a,prefetch=b,paired=bool(n==1024 and not stop),
                    complete=bool(n==1024 and not stop and observed_idle))
                # Re-evaluate the firmware's choice with unrounded totals.
                # Diagnostic-only results never qualify an entire visit.
                if len(chosen)==1:
                    match=re.fullmatch(r"PKX-BAND chosen how=([012]) n=(\d{1,6}) us=(\d{1,12}) "
                        r"peak=(\d{1,9}) slow=(\d{1,6}) stop=([012])",chosen[0])
                    if match:
                        which,count,usec,peak,slow,halt=map(int,match.groups())
                        faster=(not a["crossed"] and not b["crossed"] and b["peak_us"]<1800
                            and b["at_least_1600_us"]<=a["at_least_1600_us"]
                            and b["total_us"]*100<=a["total_us"]*98
                            and b["peak_us"]<=a["peak_us"] and b["p95_us_upper"]<=a["p95_us_upper"])
                        expected=1 if stop else (1+int(faster)) if n==1024 else 0
                        valid_default=which==1 and not any((count,usec,peak,slow,halt))
                        valid_fast=(which==2 and 0<count<=pages["n"]-warm-skipped-n and
                            peak>0 and peak<=usec<=min(count*peak,300000000) and slow<=count
                            and bool(slow)==(peak>=1600) and (halt==2 or peak<1800) and
                            (halt!=2 or peak>=1800 or pages["rise"]>0))
                        if which==expected and (valid_default or valid_fast):
                            transfer_probe["selection"]=dict(method="prefetch" if which==2 else "original",
                                frames=count,mean_us=round(usec/count,2) if count else None,
                                peak_us=peak,at_least_1600_us=slow,stop=halt)
                            transfer_probe["adaptive_ok"]=bool(transfer_probe["complete"] and not halt)
    touch=only("PKX-PERF presses=","presses moving first_sum first_max")
    user_drag=only("PKX-PERF drag ","n us p50 p95 max l25 l50 q w g c")
    physical={}
    # A lost UI heartbeat or an overlap invalidates the acceptance run.
    # Keep independently matched hardware timings for diagnosis only, never
    # as a second path to a passing display, Home or drag measurement.
    diagnostic={}
    def one_line(prefix):
        return sum(s.startswith(prefix) for s in k.splitlines())==1
    # The manual cadence kernel runs a chart-capable root. Preserve measured
    # physical samples for diagnosis without certifying a chart-free run.
    manual=bool(cadence and pages and late and not pages["sw"] and not late["sw"] and
                one_line("PKX-WALL turns ") and "PKX-WALL turns 0,0,0,0,0,0,0,0,0" in k.splitlines() and
                one_line("cmdline: ") and re.findall(r"\bpagani_swipe=(\S+)",k)==["0"])
    # Manual chart-free runs omit UIKit's refresh probe. Preserve independently
    # checked timing diagnostics only, without certifying the UI refresh rate.
    diagnostic_only=manual and panel_counters and "PKX-WALL fps=" not in k
    drag_ok=bool((interactive or manual) and (observed_link or diagnostic_only) and user_drag and
            all(one_line(s) for s in ("PKX-PERF drag ","PKX-WALL pages ","PKX-WALL late ")) and
            0<user_drag["n"]<pages["n"] and 0<user_drag["max"]<=user_drag["us"]<=300000000 and
            0<user_drag["p50"]<=user_drag["p95"]<=101 and
            user_drag["us"]<=user_drag["max"]*user_drag["n"] and
            user_drag["max"]>=1000*(user_drag["p95"]-1) and
            0<=user_drag["l50"]<=user_drag["l25"]<=user_drag["n"])
    press_ok=bool(touch and one_line("PKX-PERF presses=") and
            0<touch["moving"]<=touch["presses"] and
            0<touch["first_max"]<=touch["first_sum"]<=300000000)
    # The last press count may not fit the journal. Only diagnostics may
    # retain a series without it. Never manufacture a gesture count.
    if drag_ok and (press_ok or (manual and "PKX-PERF presses=" not in k)):
        physical={"input":touch,"moving_intervals":user_drag,
                  "screen_updates_per_second":round(user_drag["n"]*1e6/user_drag["us"],2),
                  "worst_ms":round(user_drag["max"]/1000,3)}
        split=only("PKX-PERF touchwait ","n sync lock done cache")
        if split and len([s for s in k.splitlines() if s.startswith("PKX-PERF touchwait ")])==1:
            total=user_drag["g"]
            rest=total-split["lock"]-split["done"]-split["cache"]
            if (0<=split["sync"]<=split["n"]==user_drag["n"] and
                    (split["sync"] or not split["cache"]) and rest>=0 and
                    total<=user_drag["max"] and total*user_drag["n"]<=user_drag["us"]):
                physical["surface_wait"]=dict(samples=split["n"],synced=split["sync"],
                    lock_us=split["lock"],completion_us=split["done"],cache_us=split["cache"],
                    other_us=rest,total_us=total)
                rows_chip=[s for s in k.splitlines() if s.startswith(("PKX-PERF finger ","PKX-BAND finger "))]
                if manual and len(rows_chip)==1:
                    rows_chip[0]=rows_chip[0].removesuffix(" extra=0,0,0,0")
                if len(rows_chip)==1 and not jobs and not measurements:
                    sample=re.fullmatch(r"PKX-(?:PERF|BAND) finger n=(\d{1,3}) mean=(\d{1,8}) "
                                        r"peak=(\d{1,8}) over=(\d{1,3})",rows_chip[0])
                    if sample:
                        chip=match_batch(min(split["n"],512),*map(int,sample.groups()))
                        if chip:
                            physical["gpu_batch"]=dict(**chip,all_intervals=split["n"]<=512)
                        elif manual and 0<int(sample[1])<min(split["n"],512):
                            partial=match_batch(int(sample[1]),*map(int,sample.groups()))
                            if partial:
                                physical["partial_gpu_sample"]=dict(**partial,
                                    capture_limit=min(split["n"],512),all_intervals=False)
        pk=only("PKX-BAND touchpeak ","n worst q setup wait window copy")
        if (pk and one_line("PKX-BAND touchpeak ") and pk["n"]==user_drag["n"] and
                pk["worst"]==user_drag["max"] and max(pk.values())<=300000000 and
                pk["copy"] and pk["wait"]):
            active=sum(pk[x] for x in ("setup","wait","window","copy"))
            physical["peak_interval"]=dict(total_us=pk["worst"],queued_us=pk["q"],
                setup_us=pk["setup"],surface_wait_us=pk["wait"],ready_to_copy_us=pk["window"],
                copy_us=pk["copy"],remaining_us=max(0,pk["worst"]-active))
        if manual or not qualified or not observed_idle:
            diagnostic=dict(eligible=False,ui_300s=bool(stable),
                copy_window_confirmed=observed_idle,presses=touch.get("presses"),
                moving=touch.get("moving"),intervals=user_drag["n"],total_us=user_drag["us"],
                peak_us=user_drag["max"],p95_ms_bucket=user_drag["p95"],
                copy_crossings=pages["cross"],copy_count=pages["n"],
                **{key:physical[key] for key in ("surface_wait","gpu_batch","partial_gpu_sample","peak_interval") if key in physical})
            physical={}
    # This measures a reversible edge transition. Inspect the independent
    # final preview to identify the sheet. A clock or luminance statistic
    # alone cannot establish that UIKit opened Control Center.
    pulls=only("PKX-WALL pull ","n f open back mask bad rep jump last")
    sheet=only("PKX-CHART sheet ","n us p95 max a b")
    edges_ok=bool(pulls and sheet and qualified and dock_ok and repeat.get("dock_no_dropouts")
                  and follow_ok and pulls["n"]==7 and pulls["mask"]==127
                  and pulls["open"]==4 and pulls["back"]==3 and 28<=pulls["f"]<=1600
                  and not pulls["bad"] and not pulls["rep"] and 0<pulls["jump"]<=92
                  and 230<=pulls["last"]<=1152 and 20<=sheet["n"]<pulls["f"]
                  and 0<sheet["max"]<=sheet["us"]<=3000000 and 0<sheet["p95"]<=101
                  and 0<sheet["a"]<=293760 and 0<sheet["b"]<=293760)
    edge_report={"transitions":pulls,"timing":sheet,"open_return_observed":edges_ok}
    cc=only("PKX-FX cc ","n d e r l f kb all big lk max sync")
    if (cc and 10<=cc["n"]<=5000 and 0<cc["d"] and
            max(cc["all"],cc["big"],cc["lk"])<=cc["n"] and
            cc["r"]+cc["l"]<=cc["e"]+1 and cc["e"]+cc["f"]<=cc["max"]
            and cc["sync"]<=cc["max"]):
        edge_report["submit_profile"]=cc
    def vectors(marker, fields):
        records=list(items(marker))
        if len(records)!=1 or any(not re.fullmatch(r"\d+(,\d+){6}",records[0].get(f,""))
                                  for f in fields): return {}
        return {f:[int(x) for x in records[0][f].split(",")] for f in fields}
    times=vectors("PKX-PERF pulls ",("n","ms"))
    parts=vectors("PKX-CHART pulls ",("gpu","top"))
    lift_markers=[key for key in ("PKX-CHART lift ","PKX-FX lift ","PKX-WALL lift ") if key in k]
    lift=vectors(lift_markers[0],("us",)) if len(lift_markers)==1 else {}
    if edges_ok and lift and all(0<=v<=1600000 for v in lift["us"]):
        edge_report["across_lift_us"]=[v or None for v in lift["us"]]
    longest=only("PKX-PERF worst ","i k at gpu wait")
    if (pulls and sheet and times and parts and longest and 1<=longest["i"]<=7
            and sum(times["n"])==sheet["n"] and 0<=sheet["us"]-sum(times["ms"])*1000<7000
            and max(parts["top"])==sheet["max"]//1000==parts["top"][longest["i"]-1]
            and 1<=longest["k"]<=times["n"][longest["i"]-1]
            and 0<=longest["gpu"]<=longest["at"]<1600000 and longest["wait"]<1600000
            and all(0<=a<=b<=1600 and c<=1600 for a,b,c in zip(parts["top"],times["ms"],parts["gpu"]))):
        edge_report.update(worst=longest,gestures=[
            {"action":"open" if not i%2 else "close","intervals":n,"elapsed_ms_floor":ms,
             "gpu_wait_ms_floor":parts["gpu"][i],"worst_ms_floor":parts["top"][i],
             "updates_per_second_approx":round(1000*n/ms,1) if ms and n else None}
            for i,(n,ms) in enumerate(zip(times["n"],times["ms"]))])
    if edges_ok:
        edge_report.update(moving_fences_per_second=round(sheet["n"]*1e6/sheet["us"],2),
                           neighbor_detail_ratio=round(sheet["b"]/sheet["a"],3))
    cpu=[]
    raw_cpu=[line for line in k.splitlines() if line.startswith("PKX-FX cpu ")]
    for line in raw_cpu:
        m=re.fullmatch(r"PKX-FX cpu i=([0-2]) s=([0-9,]+) p=([0-9,]+) f=([0-9,]+)",line)
        if not m or int(m[1])!=len(cpu): break
        row={}
        for field,vector in zip(("specialization","pipeline_build","commit"),m.groups()[1:]):
            if not re.fullmatch(r"[0-9]{1,10}(,[0-9]{1,10}){2}",vector): break
            count,total,peak=map(int,vector.split(","))
            if not (0<=count<=100000 and 0<=peak<=total<=count*peak and peak<=30000000): break
            row[field]=dict(count=count,thread_sum_us=total,peak_us=peak)
        if len(row)!=3: break
        cpu.append(row)
    if edges_ok and len(cpu)==len(raw_cpu)==3 and sum(r["commit"]["count"] for r in cpu)>0:
        # These windows are absolute guest times. Never infer non-overlap,
        # gesture boundaries, GPU work or a cache-miss reason from a sum.
        edge_report["cpu_windows"]=[dict(start_ms=a,end_ms=b,**r)
                                    for r,a,b in zip(cpu,(270000,270450,271500),(270450,271500,283000))]
    constants={}
    stages={}
    raw_constants=[s for s in k.splitlines() if s.startswith("PKX-FX const ")]
    if len(raw_constants)==1 and stable and hardware:
        values=re.fullmatch(r"PKX-FX const l=(\d{1,12}) h=(\d{1,12}) c=(\d{1,12}) "
                            r"b=(\d{1,18}) f=(\d{1,12})(?: n=(\d{1,12}) s=(\d{1,12})"
                            r"(?: v=(\d{1,12}) p=(\d{1,12}))?)?",raw_constants[0])
        if values:
            small,heap,closed,size,failed=map(int,values.groups()[:5])
            checked,flat,vert,frag=map(int,values.groups("0")[5:])
            total=small+heap
            if (vert+frag<=flat<=checked and vert<=checked//2 and closed<=total and
                    small+257*heap<=size<=256*small+4294967295*heap):
                constants=dict(inline=small,heap=heap,closed=closed,bytes=size,failed=failed,
                               outstanding=total-closed,exercised=total>0,
                               balanced=bool(total and closed==total and not failed))
                if values[6] is not None:
                    stages=dict(checked=checked,skipped=flat,scanned=checked-flat,
                                exercised=flat>0)
                    if values[8] is not None:
                        stages.update(direct_vertex=vert,direct_fragment=frag,
                                      normal_bindings=checked-vert-frag)
    return {"stable":stable,"hardware_compositor":hardware,"startup":start,"lines":lines,
            "constant_uploads":constants,"plane_stages":stages,
            "counter_window":end,"rates":link,"ui_max_hz":ui.get("fps"),"link_120":link_ok,
            "display_120_confirmed":qualified,"motion":results,
            "two_filtered_runs":filtered,"dock_motion":bar,"dock_no_dropouts":dock_ok,
            "moving_edge":tracks,"two_tracking_runs":follow_ok,"quiet_copy":synchronized,
            "navigation_probe":nav,"both_navigation_contrasts":nav_ok,
            "interactive_profile":interactive,"quiet_link":quiet_link,
            "isolated_launch":isolated,
            "physical_drag":physical,"touch_diagnostics":diagnostic,"transfer_probe":transfer_probe,
            "edge_gestures":edge_report,
            "every_copy_in_window":observed_idle,
            "peak_phases":peaks,"transfer_overlap":cross,"surface_wait":waits,
            "gpu_batches":gpu_jobs,"texture_windows":texture_windows,
            "copy_window":gap,"entry_guard":guard,"wake":wake,"notifications":beat,
            "texture_caps":list(items("PKX-FX caps=")),
            "retained_surface":list(items("PKX-FX held=")),
            "poster_device":bool(metal),"poster_draw":producer,"margin_samples":edges,
            "colored_background":margin_evidence,"poster_and_background":collection or
                (producer and margin_evidence and not replaces and not stills),
            "wallpaper":{"stock":originals,"replicas":snapshots,"assignments":replaces,
                         "native_layers":layers,"native_collection":collection,
                         "opening":opening,
                         "native_home":home_collection,
                         "window":stills,"via":via,
                         "static_restored":restored,"source":{1:"heic",2:"jpeg"}.get(restore["src"]) if restore else None},
            "encoder_api":list(items("PKX-FX api t=")),
            "cost":list(items("PKX-WALL cost ")),"pages":page_report,"repeat":repeat,
            "governor":speed,"temperature_memory":timestamps,"heat":heat,
            "home_votes":votes if (votes and speed and page_report["complete"] and
                votes["n"]==pages["f"] and 0<votes["lo"]<=votes["avg"]<=votes["hi"]<=speed["peak"]
                and 0<votes["min"]<=votes["max"]<650) else {}}


def storage_intervals(log):
    """Group physical drag/release intervals by system-wide read completions."""
    rows=[line for line in log.splitlines() if line.startswith('PKX-ART warm io ')]
    if len(rows)!=1 or not re.fullmatch(r'PKX-ART warm io \d{1,9}(,\d{1,9}){6}',rows[0]):
        return {}
    reads,hits,expanded,fast,slow,io_fast,io_slow=map(int,rows[0].split()[-1].split(','))
    if not reads or expanded>reads or io_fast+io_slow>reads:
        return {}
    result=dict(read_completions=reads,cache_hits=hits,expanded_reads=expanded)
    totals=[]
    for phase in ('drag','release'):
        prefix='PKX-PERF '+phase+' '
        lines=[line for line in log.splitlines() if line.startswith(prefix)]
        if len(lines)!=1:
            return result
        match=re.fullmatch(r'n=(\d{1,7}) .*? l25=(\d{1,7}) .*',lines[0][len(prefix):])
        if not match or int(match[2])>int(match[1]):
            return result
        totals.append(tuple(map(int,match.groups())))
    if tuple(map(sum,zip(*totals)))!=(fast+slow+io_fast+io_slow,slow+io_slow):
        return result
    for key,a,b in [('with_completion',io_fast,io_slow),('without_completion',fast,slow)]:
        result[key]=dict(intervals=a+b,ge_25_ms=b,late_percent=round(100*b/(a+b),2) if a+b else None)
    return result


def preferences_activation(log):
    """Match the Preferences observer to first activation in the same process."""
    loads = {}
    samples = []
    for line in log.splitlines():
        match = re.fullmatch(r"PKX-ART (load|active) ([1-9]\d{0,5}) (1 )?(\d{1,6})", line)
        if not match:
            continue
        kind, pid, first, tick = match.groups()
        ms = int(tick)
        if kind == "load" and not first:
            loads[pid] = ms if pid not in loads else None
        elif kind == "active" and first:
            start = loads.pop(pid, None)
            if start is not None and 0 < start <= ms <= 300000:
                samples.append(dict(pid=int(pid), load_ms=start, first_active_ms=ms,
                                    load_to_active_ms=ms-start))
    return samples


def preview_flow(log):
    """Per-process samples, never a main-thread attribution or a frame count."""
    if set(re.findall(r'^PAGANI-TRIAL (.+)$',log,re.M)) not in ({'pkx-flow-128'},{'pkx-signal-128'},{'pkx-pulse-128'},{'pkx-tempo-128'},{'pkx-glide-128'},{'pkx-dawn-128'}):
        return []
    keys=('pid','ms','entered','submit_end','event_calls','in_event',
          'at_commit_lock','in_completion_wait','selected','full')
    samples=[]
    for line in log.splitlines():
        if not line.startswith('PKX-WALL flow '):
            continue
        fields=line.split()[2:]
        if len(fields)!=len(keys) or not all(re.fullmatch('[0-9]{1,10}',x) for x in fields):
            continue
        row=dict(zip(keys,map(int,fields)))
        if (not row['pid'] or not 0<row['ms']<=360000 or
                max(row.values())>0xffffffff or not row['entered']):
            continue
        samples.append(row)
    return samples


def resource_reads(log):
    """Only summarize reported ranges. The protected log may omit later groups."""
    groups = ("lock", "icons", "wallpaper", "catalogs")
    # The independent Data trial reads home wallpaper before the icon catalogs.
    independent = any(f"PAGANI-TRIAL pkx-{stage}-128" in log
                      for stage in ("resources", "latency", "fair", "account", "same", "queue", "deadline", "gallery", "early", "stride", "handoff", "relay", "frames", "flow", "signal", "pulse", "tempo", "glide", "dawn"))
    gallery = any(f"PAGANI-TRIAL pkx-{tag}-128" in log for tag in ("gallery", "early", "stride", "handoff", "relay", "frames", "flow", "signal", "pulse", "tempo", "glide", "dawn"))
    order = (0, 2, 1, 3) if independent else (0, 1, 2, 3)
    result = {}
    start = None
    total = elapsed = 0
    for match in re.finditer(r"^PKX-ART warm ([0-3]) (\d{1,3})/(\d{1,3}) bytes=(\d{1,8}) "
                             r"start=(\d{1,10}) ms=(\d{1,8})$", log, re.M):
        stage, ok, count, size, stamp, ms = map(int, match.groups())
        if gallery and stage == 1:
            if ("icons" in result or not 0 < count <= 80 or ok > count or
                    not 0 <= size <= 20*1024*1024-total or (ok and not size) or
                    (start is not None and stamp < start)):
                return {}
            result["icons"] = dict(completed_ranges=ok, planned_ranges=count,
                                   bytes_read=size, elapsed_ms=ms, start_ms=stamp)
            continue
        if (len(result) >= len(order) or stage != order[len(result)] or not 0 < count <= 128 or ok > count or
                not total <= size <= 40*1024*1024 or (ok and total == size) or
                ms < elapsed or start not in (None, stamp)):
            return {}
        result[groups[stage]] = dict(completed_ranges=ok, planned_ranges=count,
                                    bytes_read=size-total, elapsed_ms=ms, start_ms=stamp)
        start, total, elapsed = stamp, size, ms
    return result


def evaluate(folder):
    from pagani_result import summary
    s=summary(folder)
    events=(folder/"events.log").read_text()
    if events.count("full read-only APFS SHA-256 matches")!=2: raise ValueError("storage verification missing")
    log=(folder/"verified.txt").read_text(errors="replace")
    hardware=bool(s["gpu_evidence"]["native_compositor_verified"] and not s["gpu_evidence"]["metal_errors"])
    from pagani_gx import FLICK,TURN,GRID,LAUNCH_ONLY,FIRST_PAGE,CHAIN
    profile=json.loads((folder/"manifest.json").read_bytes()).get("gx_profile")
    rapid=profile in FLICK
    g=inspect(log,s["stable_ui_300s"],hardware,s.get("materials",{}).get("measurements",[]),
              rapid=rapid,launch_only=profile in LAUNCH_ONLY,cadence=profile in ("cadence","prefetch","demand","adaptive"))
    if profile in ("cadence","prefetch","demand","adaptive"):
        g["preferences_activation"]=preferences_activation(log)
    if profile in ("demand","adaptive"):
        g["storage_intervals"]=storage_intervals(log)
    if profile=="prefetch":
        g["resource_reads"]=resource_reads(log)
    if rapid:
        from pagani_reversal import reversals
        g["rapid"]=reversals(log,g,26 if profile in FIRST_PAGE else 32,profile in CHAIN)
    if profile in TURN:
        from pagani_reversal import interrupted
        g["interrupted"]=interrupted(log,26 if profile in FIRST_PAGE else 32 if profile in GRID else 16,
                                     profile in CHAIN)
    missing={}
    for name in ("backboardd","SpringBoard"):
        task=s[name]
        if len(task["pids"])==1:
            seen=task["main_queue_s"].get(task["pids"][0],[])
            absent=sorted({10,45,90,135,180,225,270}.difference(seen))
            if absent:
                missing[name]=absent
    g["missing_main_queue_s"]=missing
    gpu=s["gpu_evidence"]
    desktop=bool(hardware and gpu["desktop_hardware_rendering_verified"])
    links=[{key:record[key] for key in ("frame","commit","time_us","sid","fence","draws",
                                        "textured","glass_mask","direct_glass_mask")}
           for record in gpu["linked_compositor_frames"]
           if record["frame"] in gpu.get("frames_during_home_observations",[])]
    g.update(desktop_gpu=desktop,desktop_links=links,
             desktop_glass_shader=bool(desktop and gpu.get("glass_on_display_during_home")),
             boot_checks={"slot":s["recovered_android_slot"],"boot_and_gpt":s["backup_verified"],
                          "dsu_disabled":not s["dsu_enabled"],"apfs_verified_twice":True,
                          "io":s.get("dsu",{})})
    g.update(profile=json.loads((folder/"manifest.json").read_text())["gx_profile"],
             trial=s["trial"],log_sha256=s["log_sha256"])
    (folder/"graphics.json").write_text(json.dumps(g,indent=2)+"\n")
    return g


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("folders",nargs="+",type=Path)
    for folder in parser.parse_args().folders:
        g=evaluate(folder)
        print(g["profile"],"stable",g["stable"],"hardware compositor",g["hardware_compositor"],
              "display",g["rates"],"reported limit Hz",g["ui_max_hz"],
              "120 Hz confirmed",g["display_120_confirmed"],"peak MHz",g["governor"].get("peak"))
        print("Home GPU",g["desktop_gpu"],"Home glass",g["desktop_glass_shader"],
              "native wallpaper",g["wallpaper"]["native_home"],
              "all copies in window",g["every_copy_in_window"])
        if not g["interactive_profile"]:
            print("Home drag new frames/s (first and repeat)",
                  [g[k].get("new_fences_per_second") for k in ("pages","repeat")],
                  "first drag mean ms",g["pages"].get("mean_interval_ms"),
                  "dock",g["dock_no_dropouts"],"repeat dock",g["repeat"].get("dock_no_dropouts"))
            print("Blur chart changes/s",[m.get("changes_per_sec") for m in g["motion"]],
                  "filtered",g["two_filtered_runs"],"tracking",g["two_tracking_runs"])
