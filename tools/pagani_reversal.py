"""Analyze fast gesture series without treating them as regular page turns."""
import re
import base64


def launch_extensions(text):
    """Optional v2 samples; legacy warm frame records remain unchanged.

    first_output measures the first completed compositor output after input,
    not proof that the new application's contents are already visible.
    """
    def pair(prefix, fields):
        rows=[line for line in text.splitlines() if line.startswith(prefix)]
        result={}
        for i,name in enumerate(("open","return")):
            matches=[re.fullmatch(re.escape(prefix)+str(i)+r" ([0-9]{1,9}(?:,[0-9]{1,9}){"+
                                 str(fields-1)+r"})",line) for line in rows]
            matches=[m for m in matches if m]
            if len(matches)!=1: return {}
            result[name]=tuple(map(int,matches[0][1].split(",")))
        return result if len(rows)==2 else {}

    first={}
    for name,(runs,total,peak,timed) in pair("PKX-ART starts ",4).items():
        if not (0<=runs<=31 and 0<=timed<=runs and peak<=total<=runs*peak and
                peak<=5400000 and (runs or not any((total,peak,timed)))):
            first={}
            break
        first[name]=dict(gestures=runs,total_us=total,max_us=peak,timed_gestures=timed)
    cold={}
    for name,row in pair("PKX-ART cold ",10).items():
        runs,n,total,p95,peak,late,severe,delay,delay_peak,timed=row
        if not (0<=timed<=runs<=1 and timed<=n and 0<=severe<=late<=n and
                peak<=total<=min(5400000,n*peak) and delay==delay_peak<=5400000 and
                ((not n and not any((total,p95,peak,late,severe,timed))) or
                 (n>0 and runs==timed==1 and 0<p95<=peak+999 and
                  (p95%1000==0 or p95==peak>=127001) and
                  (peak>=25000)==bool(late) and (peak>=50000)==bool(severe) and
                  25000*(late+severe)<=total)) and
                (runs or not delay)):
            cold={}
            break
        cold[name]=dict(gestures=runs,intervals=n,elapsed_us=total,
            observed_hz=round(1e6*n/total,2) if total else None,
            p95_upper_us=p95,max_us=peak,ge_25_ms=late,ge_50_ms=severe,
            first_output_us=delay,timed_gestures=timed)
    return dict(first_output=first,cold_animation_intervals=cold)


def interrupted(text, expected, chain_required=False):
    """Keep visual returns separate from a confirmed, uninterrupted process lifetime."""
    def values(prefix, length):
        rows=[s for s in text.splitlines() if s.startswith(prefix)]
        pattern=prefix+r"([0-9]{1,9}(?:,[0-9]{1,9}){"+str(length-1)+"})"
        if len(rows)!=1 or not (m:=re.fullmatch(pattern,rows[0])):
            return None
        return tuple(map(int,m[1].split(",")))

    t=values("PKX-WALL turns ",9)
    a=values("PKX-WALL icon ",10)
    if not t or not a or expected not in (16,26,32):
        return {}
    taps,swipes,n,stop,first,longest,back,total,waited=t
    seed,frames,marked,away,black,peak,prefs,sb,icons,bb=a
    if not (seed<=1 and marked+away<=frames and black+away<=frames and
            frames<10000 and 0<=peak<=73_000_000 and stop<=5 and
            n<=swipes<=taps<=expected and taps-n<=1 and waited<=swipes and
            first<=longest<=5_300_000 and back<=total<=n*back and back<=4_800_000):
        return {}
    # A duplicate grid confirmation can be a second SpringBoard instance.
    # A prior sample can be absent if the marker is late in a slow boot.
    armed=[]
    for line in text.splitlines():
        if not line.startswith("PKX-FX grid "): continue
        m=re.fullmatch(r"PKX-FX grid ([0-9]{5,6}) (\d{1,2}),(\d{1,2}),(\d{1,2}),([01]),([01])"
                       r" ([.A-Za]{14})(?: [a-zA-Z0-9_.-]{14}){3}",line)
        if not m: return {}
        when,views,known,images,hit,mark=map(int,m.groups()[:6])
        kinds=m[7]
        if (views!=14-kinds.count(".") or known!=views-kinds.count("A") or
                images>known or not 99000<=when<253000): return {}
        if mark:
            if when<216000 or not hit or views<10 or kinds[13]!="B": return {}
            if expected==26 and kinds!="LFECDGHMIXJKAB": return {}
            armed.append(when)
    ok=bool(seed and len(armed)==1 and not stop and not black and
            n==expected and marked>n and away>=n and first and back and
            sb==bb==1)
    detail={}
    series={}
    for index,name in enumerate(("open","return")):
        frame=values(f"PKX-ART frames {index} ",7)
        if frame is None: continue
        runs,count,elapsed,p95,worst,late,severe=frame
        if (0<runs<=taps-1 and 0<count<=frames-runs and 0<worst<=elapsed<=min(69000000,count*worst)
                and 0<p95<=worst+999 and (p95%1000==0 or p95==worst>=127001)
                and 0<=severe<=late<=count and 25000*(late+severe)<=elapsed
                and (worst>=25000)==bool(late) and (worst>=50000)==bool(severe)):
            series[name]=dict(gestures=runs,intervals=count,elapsed_us=elapsed,
                     observed_hz=round(1e6*count/elapsed,2),p95_upper_us=p95,max_us=worst,
                     ge_25_ms=late,ge_50_ms=severe)
    if (len(series)==2 and text.count("PKX-ART frames ")==2 and
        sum(f["intervals"]+f["gestures"] for f in series.values())<=frames and
        sum(f["elapsed_us"] for f in series.values())<=69000000):
        detail["animation_intervals"]=series
    extension=launch_extensions(text)
    cold=extension["cold_animation_intervals"]
    if (cold and sum(f["intervals"]+f["gestures"] for f in cold.values())+
            sum(f["intervals"]+f["gestures"] for f in series.values())<=frames and
            all(f["gestures"]<=taps for f in cold.values())):
        detail["cold_animation_intervals"]=cold
    first_output=extension["first_output"]
    if first_output and "animation_intervals" in detail and all(
            first_output[name]["gestures"]==series[name]["gestures"] and
            first_output[name]["timed_gestures"]<=min(series[name]["gestures"],series[name]["intervals"])
            for name in ("open","return")):
        detail["first_output"]=first_output
    warm=values("PKX-ART warm ",5)
    if warm and n>1 and n==swipes==taps:
        elapsed,worst,slow,fast,late=warm
        if (0<worst<=elapsed<=(n-1)*worst and worst<=longest and
                slow<=n-1 and fast+late<=n-1 and (worst>=250000)==bool(slow)):
            detail["subsequent"]=dict(count=n-1,mean_departure_us=round(elapsed/(n-1),1),
                    max_departure_us=worst,ge_250_ms=slow,interrupted_by_160_ms=fast,
                    interrupted_after_300_ms=late)
    loads=re.findall(r"^PKX-ART load (\d{1,6}) (\d{6})$",text,re.M)
    active=re.findall(r"^PKX-ART active (\d{1,6}) (\d{1,2}) (\d{6})$",text,re.M)
    first_active=bool(armed and loads and active and loads[0][0]==active[0][0] and
                      active[0][1]=="1" and armed[0]<int(loads[0][1])<=int(active[0][2])<=300000)
    if first_active:
        detail["first_load_to_active_ms"]=int(active[0][2])-int(loads[0][1])
    if loads:
        pulses=[]
        for line in text.splitlines():
            if not line.startswith("PKX-ART stack m"): continue
            m=re.fullmatch(r"PKX-ART stack m([1-9]\d{0,5}),([59]),([0-8]),([0-9]|1[0-5]),0,((?:[a-zA-Z0-9_-]{6}){1,14})",line)
            if not m or m[1] not in {p for p,_ in loads} or int(m[3])>int(m[2]):
                pulses=[]
                break
            if m[1]==loads[0][0]:
                pulses.append((int(m[2]),int(m[3]),int(m[4]),m[5]))
        if (len(pulses)==2 and [p[0] for p in pulses]==[5,9] and
                pulses[0][1]<=pulses[1][1] and pulses[0][2]&pulses[1][2]==pulses[0][2]):
            a,b=pulses
            detail["main_queue"]=dict(pulses_at_5s=a[1],pulses_at_9s=b[1],
                background_observed=bool(b[2]&4),same_trace=a[3]==b[3],
                progressed=b[1]>a[1],all_eight_delivered=b[1]==8)
    detail["controller_offline_reply"]="PKX-ART ctl unavailable" in text.splitlines()
    if len(loads)==1:
        pid,started=loads[0]
        active=[(int(i),int(t)) for p,i,t in active if pid==p]
        if (armed and armed[0]<int(started)<286000 and active and active[0][0]==1 and
                int(started)<=active[0][1] and active[-1][1]<=300000 and
                all(a[0]<b[0] and a[1]<b[1] for a,b in zip(active,active[1:]))):
            detail["settings"]=dict(loaded_ms=int(started),first_active_ms=active[0][1],
                load_to_active_ms=active[0][1]-int(started),active_notifications_at_least=active[-1][0])
    exits={}
    malformed=False
    for row in text.splitlines():
        if not row.startswith("PKX-ART exit "): continue
        m=re.fullmatch(r"PKX-ART exit ([13]),([1-9]\d{0,5}),(-?\d{1,3}),(\d{1,3}),(\d{1,5}),(0x[0-9a-fA-F]{1,16}|0)",row)
        if not m:
            malformed=True
            continue
        kind,pid,status,signal,namespace=map(int,m.groups()[:5])
        code=int(m[6],16)
        record=dict(process="Preferences" if kind==3 else "iconservicesagent",pid=pid,
                    status=status,signal=signal,namespace=namespace,code=hex(code),
                    watchdog=namespace==10 and code==0x8badf00d)
        if exits.setdefault((kind,pid),record)!=record:
            malformed=True
    detail["process_exits"]=list(exits.values())
    detail["settings_loads"]=len(loads)
    detail["lifecycle_observed"]=first_active
    if expected==26:
        detail["first_page"]=dict(verified_tiles=13,skipped_index=12,
                                   complete_passes=n//13,remaining_in_next_pass=n%13)
        cuts=re.findall(r"^PKX-ART (cuts|timed|chain) ([A-Za-z0-9_-]{52})"
                        r"(?: ([0-9a-f]{1,7}),([0-9a-f]{1,7}))?$",text,re.M)
        chain_required=chain_required or "PKX-ART chain" in text
        if len(cuts)==sum(text.count(f"PKX-ART {r} ") for r in ("cuts","timed","chain"))==1:
            trigger,pairs,moved,early=cuts[0]
            alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
            delays=[2*(64*alphabet.index(a)+alphabet.index(b))
                    for a,b in zip(pairs[::2],pairs[1::2])]
            # Started swipes may exceed completed ones if physical touch
            # cancelled the gesture. Never infer unseen launches from gaps.
            count=sum(bool(v) for v in delays)
            contiguous=(swipes<=count<=taps and count>0 and not any(delays[count:]) and
                        sum(delays)<=69000+2*count)
            valid=(trigger=="cuts" and first and first<=1000*delays[0] and
                   all(32<=v<=5300 for v in delays[:count]))
            if trigger in ("timed","chain"):
                cold,recent=(148,96) if trigger=="chain" else (112,72)
                valid=all((cold if i<13 else recent)<=v<=(cold if i<13 else recent)+80
                          for i,v in enumerate(delays[:count]))
            if trigger=="chain":
                observed=int(moved or "0",16)
                ahead=int(early or "0",16)
                valid=bool(valid and contiguous and moved and early and observed<1<<taps and
                           not (ahead & ~observed) and observed.bit_count()<=away and
                           bool(observed&1)==bool(first) and
                           (not (ahead&1) or first<=delays[0]*1000))
                if valid:
                    detail["first_page"].update(
                        motion_turns=[i+1 for i in range(taps) if observed&(1<<i)],
                        before_swipe=[i+1 for i in range(taps) if ahead&(1<<i)],
                        no_observed_motion=n-(observed&((1<<n)-1)).bit_count(),
                        input_cycles=bool(n==expected and not stop and len(armed)==1 and seed and
                                          taps==swipes==count==n and marked>n))
                # Each turn must have its own visible evidence. Many
                # presents on just one launch are insufficient.
                ok=bool(ok and valid and observed==(1<<expected)-1)
                if not valid or observed!=(1<<n)-1:
                    detail.pop("subsequent",None)
            elif moved or early:
                valid=False
            if contiguous and valid and (not chain_required or trigger=="chain"):
                detail["first_page"]["swipe_start"]=dict(
                    trigger=trigger,delay_upper_ms=delays[:count],bin_ms=2,
                    by_100_ms=sum(v<=100 for v in delays[:count]),
                    by_160_ms=sum(v<=160 for v in delays[:count]),
                    over_300_ms=sum(v>300 for v in delays[:count]))
        if chain_required and "swipe_start" not in detail["first_page"]:
            detail.pop("subsequent",None)
            ok=False
    # A background notification can occur without a new foreground event.
    # Associate only a strictly increasing series from one observed Settings.
    queues=re.findall(r"^PKX-ART queue (\d{1,6})$",text,re.M)
    events=re.findall(r"^PKX-ART bg (\d{1,6}) (1|8|16|32) (\d{6})$",text,re.M)
    if (len(loads)==len(queues)==1 and loads[0][0]==queues[0] and
        len(events)==text.count("PKX-ART bg ") and events and
        all(p==queues[0] and int(loads[0][1])<=int(t)<=300000 for p,i,t in events) and
        [int(i) for p,i,t in events]==[1,8,16,32][:len(events)] and
        all(l[2]<r[2] for l,r in zip(events,events[1:]))):
        detail["offline_background_callbacks_at_least"]=int(events[-1][1])
    consistent=(len(loads)==text.count("PKX-ART load ")==1 and
                len(active)==text.count("PKX-ART active ") and not malformed)
    healthy=bool(consistent and "settings" in detail and not exits and icons<=1 and
                 "PKX-ART fault " not in text and "PKX-EXIT " not in text and
                 not re.search(r"^hakios: crash (SpringBoard|backboardd)\[",text,re.M))
    return dict(expected=expected,completed=ok and healthy,transitions_complete=ok,
                watchdog_terminations=sum(r["watchdog"] for r in exits.values()),
                process_stable=healthy,confirmed=armed,taps=taps,
                swipes=swipes,returns=n,stop=stop,first_departure_us=first,
                max_departure_us=longest,max_return_us=back,
                mean_return_us=round(total/n,1) if n else None,
                late_starts=waited,frames=frames,marked=marked,away=away,
                dark_samples=black,peak_changed_frame_gap_us=peak,
                first_gpu_submissions=dict(Preferences=prefs,SpringBoard=sb,
                    iconservicesagent=icons,backboardd=bb),**detail)


def tile_values(text):
    if not re.fullmatch(r"[a-zA-Z0-9_-]{84}",text):
        raise ValueError("invalid tile sample")
    out=[]
    for i in range(14):
        raw=base64.b64decode(text[i*6:i*6+6]+"AA",altchars=b"-_",validate=True)
        out.append(dict(row=i//4+1,column=i%4+1,rgb=list(raw[:3]),spread=raw[3],
                        pale_15=raw[4]>>4))
    return out


def stock_artwork(text,grids,expected_turns=32,chain_required=False):
    """24B119 light grid, raw samples before the first gesture only.

    Bound the color and dynamic range independently of the fallback's
    own checks. This cannot verify every pixel or the other icon styles.
    """
    initial=[g for g in grids if g["index"]==0]
    if len(initial)!=1: return {}
    sample=initial[0]
    layout=re.findall(r"^PKX-FX grid (\d+) \d+,\d+,\d+,1,0 ([A-Za-z.]{14})"
                      r"(?: [a-zA-Z0-9_.-]{14}){3}$",text,re.M)
    if len(layout)!=1 or not 99000<=int(layout[0][0])<sample["time_ms"]<=int(layout[0][0])+11000:
        return {}
    # Reference summaries of the installed 120 px light artwork. The
    # final tile is at 3x with the normal SpringBoard mask and lighting.
    expected=[("Preferences",13,"B",(177,177,180),114,7),
              ("Health",10,"J",(247,207,215),134,13),
              ("Games",9,"X",(254,111,110),165,5),
              ("Passbook",11,"K",(143,127,111),170,3),
              ("MobileMail",3,"C",(132,198,255),185,7)]
    source={}
    for row in text.splitlines():
        if not row.startswith("PKX-ART icon "): continue
        m=re.fullmatch(r"PKX-ART icon ([1-5]),([01]),(\d{1,3}),(\d{1,3}),(\d{1,3}),(\d{1,3}),(\d{1,2})",row)
        if not m: return {}
        k,use,r,g,b,spread,pale=map(int,m.groups())
        if k in source or max(r,g,b,spread)>255 or pale>15: return {}
        source[k]=dict(bundle_art=bool(use),rgb=[r,g,b],spread=spread,pale_15=pale)
    result={}
    for k,(app,index,letter,ref,min_spread,max_pale) in enumerate(expected,1):
        if layout[0][1][index]!=letter: continue
        tile=sample["tiles"][index]
        delta=[abs(v-base) for v,base in zip(tile["rgb"],ref)]
        ok=max(delta)<=26 and sum(delta)<=55 and tile["spread"]>=min_spread and tile["pale_15"]<=max_pale
        result[app]=dict(sample=tile,source=source.get(k),rgb_error=sum(delta),color_in_range=ok)
    detail=dict(time_ms=sample["time_ms"],icons=result,
                all_five_in_range=len(result)==5 and all(v["color_in_range"] for v in result.values()))
    final=re.findall(r"^PKX-ART final (\d{6}) ([A-Za-z0-9_-]{30})$",text,re.M)
    if len(result)==5 and len(final)==text.count("PKX-ART final ")==1:
        t=int(final[0][0])
        end=tile_values(final[0][1]+"A"*54)[:5]
        check=interrupted(text,expected_turns,chain_required)
        if ((check.get("transitions_complete") or check.get("first_page",{}).get("input_cycles")) and
                check["confirmed"][0]<t<286000):
            scores={}
            for tile,(app,idx,_,ref,spread,pale) in zip(end,expected):
                old=result[app]["sample"]
                tile.update(row=idx//4+1,column=idx%4+1)
                change=max(abs(x-y) for x,y in zip(old["rgb"],tile["rgb"]))
                diff=[abs(x-y) for x,y in zip(tile["rgb"],ref)]
                scores[app]=dict(sample=tile,largest_channel_change=change,
                    in_range=max(diff)<=26 and sum(diff)<=55 and
                    tile["spread"]>=spread and tile["pale_15"]<=pale and change<=10)
            detail["after_returns"]=dict(time_ms=t,icons=scores,
                consistent=detail["all_five_in_range"] and all(tile["in_range"] for tile in scores.values()))
    return detail


def reversals(text,g,expected_turns=32,chain_required=False):
    gap=[]
    grids=[]
    lines=text.splitlines()
    bursts=[l for l in lines if l.startswith("PKX-PERF rush ")]
    if len(bursts)==2:
        for i,line in enumerate(bursts):
            m=re.fullmatch(fr"PKX-PERF rush {i} ([0-9]{{1,8}}(?:,[0-9]{{1,8}}){{5}})",line)
            if not m: break
            n,total,worst,over25,over50,repeated=map(int,m[1].split(","))
            if not (23<=n<=1100 and 0<worst<=total<=8_000_000 and
                    0<=over50<=over25<=n and over50*25000+over25*25000<=total and
                    total<=n*worst and (worst>=25000)==bool(over25) and
                    (worst>=50000)==bool(over50) and n*1000000<=total*130):
                break
            gap.append(dict(intervals=n,elapsed_us=total,worst_us=worst,ge_25_ms=over25,
                        ge_50_ms=over50,repeat=repeated,observed_hz=round(n*1e6/total,2)))
    if len(gap)!=2: gap=[]
    for i,(pool,lo,hi) in enumerate((("FX",106000,145000),("FX",182000,221000),
                                     ("WALL",215000,241000))):
        if i in (0,2) and any(s.startswith(f"PKX-ART tiles {i} ") for s in lines):
            if any(s.startswith(f"PKX-{pool} tiles {i} ") for s in lines): continue
            pool="ART"
            if i==2: hi=216000
        prefix=f"PKX-{pool} tiles {i} "
        rows=[l for l in lines if l.startswith(prefix)]
        if len(rows)!=1: continue
        m=re.fullmatch(prefix+r"(\d{6}) ([a-zA-Z0-9_-]{84})",rows[0])
        if not m or not lo<=int(m[1])<hi: continue
        grids.append(dict(index=i,time_ms=int(m[1]),tiles=tile_values(m[2])))
    counts=g["pages"]["counters"]
    late=g["repeat"].get("counters",{})
    complete=bool(gap and g["pages"]["complete"] and g["repeat"].get("votes_complete") and
        all(0<z["intervals"]<c["f"] and not z["repeat"]
            for z,c in zip(gap,(counts,late))))
    return dict(completed=complete,gestures_each=24,series_with_short_pauses=gap,
                first_page=stock_artwork(text,grids,expected_turns,chain_required),
                all_copies_in_window=bool(g.get("every_copy_in_window")),fixed_grid_samples=grids)
