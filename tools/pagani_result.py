"""Summarise CRC-recovered PKX110 trials without extrapolating device support."""
from pathlib import Path
import argparse
import hashlib
import json
import re


def check(ok, message):
    if not ok:
        raise ValueError(message)


def metal_evidence(lines, klog, valid):
    """Join one draw process to its own ordered submissions and completions."""
    begin=[(i,int(m[1]),m[2]) for i,s in enumerate(lines)
           if (m:=re.fullmatch(r"draw pid=(\d+) start path=(plugin|system)",s))]
    devices=sorted(set(m[1] for s in lines if (m:=re.fullmatch(
        r"Metal (\S+) client=1 backend=Adreno \(TM\) 830 ready=1",s))))
    irqs=[int(m[1]) for s in lines if (m:=re.fullmatch(r"final HFI interrupts=(\d+)",s))]
    samples=[dict(frame=int(m[1]),layer=int(m[2]),sid=int(m[3]),fence=int(m[4]),
                  sample=int(m[5]),client=m[6],pid=int(m[7]),
                  writable=None if m[8] is None else m[8]=="1",
                  size=m[9],time_us=int(m[10]) if m[10] else None,
                  native=None if m[11] is None else m[11]=="1") for s in lines if
             (m:=re.fullmatch(r"present frame=(\d+) layer=(\d+) sid=(\d+) fence=(\d+) "
                              r"sample=(\d+) client=(\S+) pid=(\d+)(?: write=([01]))?"
                              r"(?: size=(\d+x\d+) us=(\d+))?(?: native=([01]))?",s))]
    targets=[dict(client=m[1],pid=int(m[2]),commit=int(m[3]),sid=int(m[4]),size=m[5],
                  draws=int(m[6]),sample=int(m[7]),fence=int(m[11]),index=i,
                  textured=int(m[8]) if m[8] else None,glass_mask=int(m[9]) if m[9] else None,
                  direct_glass_mask=int(m[10]) if m[10] else None) for i,s in enumerate(lines)
             if (m:=re.fullmatch(r"render client=(\S+) pid=(\d+) commit=(\d+) sid=(\d+) "
                                 r"size=(\d+x\d+) draws=(\d+) sample=(\d+)"
                                 r"(?: tex=(\d+) g=([0-3]) d=([0-3]))? fence=(\d+)",s))]
    promoted=any(s.startswith("accelerator metal=1 HakiosMetal AnnibaleMetalDevice ") for s in lines)
    system_frames=[p for p in samples if p["fence"] and p["sid"] and p["client"] in devices and
                   p["client"] in ("SpringBoard","backboardd") and
                   f'PAGANI-APP {p["client"]} pid={p["pid"]} loaded ' in klog]
    writes=[p for p in system_frames if p["writable"]]
    # Match the kernel fence of the retained Gallium submission to the exact
    # Metal color attachment and the layer consumed by the display worker.
    linked=[]
    for p in writes:
        if p["layer"]!=0 or not p["time_us"] or p["client"]!="backboardd": continue
        match=[t for t in targets if t["draws"] and t["commit"] and t["sample"]
               and all(t[k]==p[k] for k in ("client","pid","fence","sid","size"))]
        if len(match)!=1: continue
        t=match[0]
        tag=f'present frame={p["frame"]} layer=0 sid={p["sid"]} fence={p["fence"]} '
        order=[i for i,s in enumerate(lines) if s.startswith(tag)]
        if len(order)!=1 or order[0]<=t["index"]: continue
        if t["textured"] is not None and (t["textured"]>t["draws"] or
            (t["direct_glass_mask"] & ~t["glass_mask"])): continue
        linked.append(dict(**p,**{key:t[key] for key in ("commit","draws","textured","glass_mask","direct_glass_mask")}))
    def consecutive(frames):
        return len(frames)>=2 and all(p["frame"] and p["sample"] and p["pid"] for p in frames) and all(
            a["frame"]<b["frame"] and a["sample"]<b["sample"] and a["fence"]!=b["fence"]
            for a,b in zip(frames,frames[1:]))
    record=dict(graphics_readback_verified=False, system_device_readback_verified=False,
                path=None, gpu_clients=devices, accelerator_published=promoted,
                final_hfi_interrupts=irqs[0] if len(irqs)==1 else None,
                readbacks=[],present_samples=samples,native_surface_readbacks=[],
                system_surface_fences_verified=bool(valid and promoted and consecutive(system_frames)),
                system_writable_surfaces_verified=bool(valid and promoted and consecutive(writes)),
                metal_display_targets=targets, linked_compositor_frames=linked,
                compositor_draws_verified=bool(valid and promoted and consecutive(linked) and
                    len(irqs)==1 and irqs[0]>0 and len({p["pid"] for p in linked})==1 and
                    all(a["commit"]<b["commit"] and a["time_us"]<b["time_us"] and a["fence"]<b["fence"]
                        for a,b in zip(linked,linked[1:]))),
                metal_errors=re.findall(r"PAGANI-MTL [^\r\n]+",klog),
                native_surface_readback_verified=False,
                texture_readback_verified=False,texture_readback=None,
                color_readback_verified=False,color_readback=None,
                setup_pages=re.findall(r"PAGANI-UI Setup \+\d+ top=([\w.]+)",klog),
                desktop_hardware_rendering_verified=False)
    record["native_compositor_verified"]=bool(record["compositor_draws_verified"] and
        len([p for p in linked if p["native"] and p["size"]=="1216x2640"])>=2)
    native=[p for p in linked if p["native"] and p["size"]=="1216x2640"]
    record["native_link_span_us"]=native[-1]["time_us"]-native[0]["time_us"] if len(native)>1 else None
    record["sustained_native_samples"]=bool(record["native_compositor_verified"] and
        len(native)>=3 and record["native_link_span_us"]>=90_000_000)
    if len(begin)!=1: return record
    start,pid,path=begin[0]
    record.update(path=path,draw_pid=pid)
    prefix=f"draw pid={pid} "
    events=[(i,s[len(prefix):]) for i,s in enumerate(lines) if s.startswith(prefix)]
    if (len(events)<9 or events[0][0]!=start or [e for _,e in events[1:5]]!=[
        "device class=AnnibaleMetalDevice","loaded clearVertex clearFragment20","pipeline ready","commit pass=1"]
        or events[6][1]!="commit pass=2" or events[-1][1]!="exit=0"
        or len(events) not in (9,14,16,18)
        or any(not e.startswith("bgra ") for _,e in events[8:min(13,len(events)-1)])
        or (len(events)>=16 and any(not e.startswith("texture ") for _,e in events[13:15]))
        or (len(events)==18 and any(not e.startswith("color ") for _,e in events[15:17]))):
        return record
    if "Metal pkx_draw client=1 backend=Adreno (TM) 830 ready=1" not in lines[start:events[1][0]]:
        return record
    used=set()
    owned={int(m[1]) for s in lines if
           (m:=re.match(rf"submit client=pkx_draw pid={pid} fence=(\d+)\b",s))}
    def submission(index, sid=None):
        between=lines[events[index][0]+1:events[index+1][0]]
        pending={}
        completed=[]
        targets={}
        auxiliary=[]
        for s in between:
            if m:=re.fullmatch(rf"write client=pkx_draw pid={pid} fence=(\d+) sid=(\d+)",s):
                fence,write_sid=map(int,m.groups())
                if not sid or sid!=write_sid or fence in targets or fence in used: return None
                if auxiliary and fence<=auxiliary[-1]["fence"]: return None
                targets[fence]=write_sid
            if m:=re.fullmatch(rf"submit client=pkx_draw pid={pid} fence=(\d+) seq=(\d+) ib=(\d+) surface=(\d+)",s):
                fence,seq,ib,surfaces=map(int,m.groups())
                if not fence or not ib or seq!=len(used)+1 or fence in used: return None
                if auxiliary and fence<=auxiliary[-1]["fence"]: return None
                if (fence in targets and not surfaces) or (not sid and surfaces): return None
                used.add(fence)
                pending[fence]=surfaces
            if m:=re.fullmatch(rf"done client=pkx_draw pid={pid} fence=(\d+) irq=(\d+)",s):
                fence,irq=map(int,m.groups())
                if len(irqs)==1 and irq>irqs[0]: return None
                # The wait log names the waiter. Only accept an unowned prefix
                # wait strictly between two probe submissions. Never use it
                # to satisfy the required completion for this render target.
                if fence not in pending:
                    if (index not in (13,15) or not sid or not irq or pending or targets or
                        fence in owned or fence<=max(used,default=0) or
                        (auxiliary and fence<=auxiliary[-1]["fence"])): return None
                    auxiliary.append(dict(fence=fence,irq=irq))
                    continue
                if any(fence==f for f,_ in completed): return None
                completed.append((fence,irq))
        if not completed or completed[-1][0]!=next(reversed(pending)): return None
        if sid and (not targets or not targets.keys()<=pending.keys()): return None
        out=dict(submitted_fences=list(pending),completion_fence=completed[-1][0],
                 interrupts_at_completion=completed[-1][1])
        if sid: out.update(write_fences=list(targets))
        if auxiliary: out.update(unattributed_waits=auxiliary)
        return out
    for p,index in ((1,4),(2,6)):
        # Independently recompute the four low-order sample bytes of buffer 14.
        expected=int.from_bytes(bytes((i*7+13+(p-1)*31)&255 for i in range(16,20)),"little")
        edge=hex(expected) if p==1 else "0"
        coverage=512 if p==1 else 19*8
        if events[index+1][1]!=(
            f"pass={p} pixels=512 covered={coverage} wrong=0 sample={expected:#x} edge={edge} expected={expected:#x}"):
            return record
        proof=submission(index)
        if not proof: return record
        record["readbacks"].append(dict(pass_number=p,pixels=512,covered=coverage,wrong=0,
            expected=hex(expected),**proof))
    verified=bool(valid and len(irqs)==1 and irqs[0]>0 and
                  f"final HFI interrupts={irqs[0]}" in lines[events[-1][0]+1:])
    record.update(graphics_readback_verified=verified,
                  system_device_readback_verified=verified and path=="system" and promoted)
    if len(events)<14 or not record["system_device_readback_verified"]: return record
    shape=re.fullmatch(r"bgra sid=([1-9]\d*) row=4864 size=1216x2640",events[8][1])
    if not shape: return record
    sid=int(shape[1])
    for p,index,first,last,covered in ((1,9,"0xffff0000","0xff000000",941*1337),
                                       (2,11,"0xff000000","0xff00ffff",1169*1961)):
        if events[index][1]!=f"bgra commit={p}" or events[index+1][1]!=(
            f"bgra pass={p} sid={sid} pixels={1216*2640} wrong=0 first={first} last={last}"): return record
        proof=submission(index,sid)
        if not proof: return record
        record["native_surface_readbacks"].append(dict(pass_number=p,sid=sid,pixels=1216*2640,
            covered=covered,wrong=0,first=first,last=last,**proof))
    record["native_surface_readback_verified"]=True
    if len(events)>=16:
        shape=re.fullmatch(r"texture commit sid=([1-9]\d*)",events[13][1])
        if not shape or int(shape[1])==sid: return record
        texture_sid=int(shape[1])
        result=re.fullmatch(rf"texture sid={texture_sid} pixels=2048 mixed=644 wrong=0 "
                            r"max=([01]) hash=(0x[0-9a-f]{1,8})",events[14][1])
        if not result: return record
        error=int(result[1])
        exact=result[2]=="0x8ad4af04"
        if exact!=(error==0): return record
        proof=submission(13,texture_sid)
        if not proof or proof["completion_fence"] not in proof["write_fences"]: return record
        record.update(texture_readback_verified=True,
                      texture_readback=dict(pixels=2048,blended=644,wrong=0,sid=texture_sid,
                                            max_error=error,exact=exact,hash=result[2],**proof))
        if len(events)==18 and events[15][1]==f"color commit sid={texture_sid}":
            result=re.fullmatch(rf"color sid={texture_sid} pixels=2048 wrong=0 max=([0-2]) "
                                r"dark=(\d+) light=(\d+) over=(\d+),(\d+)",events[16][1])
            if not result: return record
            error,*actual=map(int,result.groups())
            expected=[50,236,205,248]
            if any(abs(a-b)>error for a,b in zip(actual,expected)): return record
            proof=submission(15,texture_sid)
            if not proof or proof["completion_fence"] not in proof["write_fences"]: return record
            record.update(color_readback_verified=True,
                          color_readback=dict(pixels=2048,sid=texture_sid,max_error=error,wrong=0,
                                              expected=expected,actual=actual,**proof))
    return record


def gpu_evidence(text):
    """Keep CP memory writes separate from graphics or Metal rendering proof."""
    klog = text.partition("== PAGANI XNU LOG ==")[2].partition("== END PAGANI XNU LOG ==")[0]
    lines = [s.partition("pagani: A830 ")[2].strip() for s in klog.splitlines()
             if "pagani: A830 " in s]
    passed = sorted({int(m[1]) for s in lines if (m := re.fullmatch(r"step=(\d+) passed",s))})
    started = sorted({int(m[1]) for s in lines if (m := re.fullmatch(r"starting step=(\d+)",s))})
    done = {tuple(map(int,m)) for m in re.findall(r"pagani: A830 completed=(\d+) requested=(\d+)", klog)}
    def has(prefix):
        return any(s.startswith(prefix) for s in lines)
    timestamps = sorted({tuple(int(n,0) for n in row) for row in re.findall(
        r"pagani: A830 context (\d+) pass (\d+): SOP/EOP (\d+) result (0x[0-9a-f]+);", klog)})
    ib = (len(timestamps)==2 and timestamps[0][0]==timestamps[1][0] and
          [row[1:] for row in timestamps]==[(1,1,0x22c00001),(2,2,0x22c00002)])
    panic = [line.strip() for line in klog.splitlines() if re.search(r"panic\(cpu |panic:",line)]
    complete=(not panic and "pagani: panic marker count=" not in klog and
              "pagani: GPU journal incomplete" not in klog and
              done=={(23,23)} and ib and 23 in passed and has("AnnibaleGPU registered")
              and has("ready for iOS clients") and has("HWSCHED acknowledged=1 state=4 lost=0")
              and has("zap: PAS 13 authentication succeeded") and has("GMU translation off=1")
              and has("reset retained=1 cb0=1 cb3=1 xfer=4 lost=0") and "35 checks, 0 failed" in klog
              and "== END PAGANI XNU LOG ==" in text and "OpenDuet: reset asked" in text
              and "<unverified block omitted>" not in text.partition("OpenDuet: reset asked")[0])
    return dict(last_started=max(started,default=None), passed=passed, kernel_panics=panic,
                explicitly_completed=next(iter(done)) if len(done)==1 else None,
                hwsched=(14 in passed or complete) and has("HWSCHED acknowledged=1 state=4 lost=0"),
                gx_on=(17 in passed or complete) and "OOB ack=1 GX status=0" in lines,
                cp_init=(17 in passed or complete) and has("GPU CP initialization acknowledged and idle"),
                zap_authenticated=(18 in passed or complete) and has("zap: PAS 13 authentication succeeded"),
                scratch_write=(20 in passed or complete) and has("GPU CP wrote 0x600dc0de to scratch;"),
                context_timestamps=timestamps, standard_submission=22 in passed and ib,
                service=23 in passed and has("AnnibaleGPU registered"),
                **metal_evidence(lines,klog,complete))


def home_evidence(report,text):
    """Use timestamps on the same Mach clock, with separate signals for
    displayed frames, visible views, process stability and human inspection."""
    k=text.partition("== PAGANI XNU LOG ==")[2].partition("== END PAGANI XNU LOG ==")[0]
    def rows(pattern,names):
        return [dict(zip(names.split(),map(int,fields))) for fields in re.findall(pattern,k)]
    def one(pattern,names):
        matches=rows(pattern,names)
        return matches[0] if len(matches)==1 else None
    home=rows(r"PAGANI-HOME pid=(\d+) t=(\d+) w=(\d+) root=(\d+) icons=(\d+) dock=(\d+) "
              r"in=(\d+) cover=(\d+) glass=(\d+) fx=(\d+) limit=(\d+)\n",
              "pid time_ms windows roots icons dock dock_icons cover glass material limit")
    total=one(r"pagani: UI total sb=(\d+) bb=(\d+) exits=(\d+) metal_errors=(\d+) dropped=(\d+) home=(\d+)\n",
              "sb bb exits metal_errors dropped home")
    display=one(r"pagani: A830 display shown=(\d+) native=(\d+) lost=(\d+) restore=(\d+) "
                r"first=(\d+) last=(\d+) sum=(\d+) max=(\d+)\n",
                "shown native lost restored first_us last_us native_total_us native_max_us")
    report["physical_key_polls"]=[
        dict(polls=int(n),valid=int(v,16),armed=int(a,16),held=int(h,16),edges=int(e),errors=int(errors))
        for n,v,a,h,e,errors in re.findall(r"PAGANI-HID keys polls=(\d+) valid=([a-f0-9]+) armed=([a-f0-9]+) "
                                          r"held=([a-f0-9]+) edges=(\d+) errors=(\d+)\n",k)]
    report["key_events"]=rows(r"PAGANI-HID button n=(\d+) id=([1-4]) down=([01]) accepted=([01])\n",
                               "ordinal id down accepted")
    report["key_pairs"]=[]
    pending={}
    for i,event in enumerate(report["key_events"],1):
        if event["ordinal"]!=i: break
        code=event["id"]
        if event["down"]:
            pending[code]=event["accepted"] and code not in pending
        elif pending.pop(code,False) and event["accepted"]:
            report["key_pairs"].append(("power","volume_up","volume_down","plus_home")[code-1])
    report["frame_intervals"]={}
    for kind in ("drag","release"):
        sample=one(r"PKX-PERF "+kind+r" n=(\d+) us=(\d+) p50=(\d+) p95=(\d+) max=(\d+) l25=(\d+) "
                   r"l50=(\d+) q=(\d+) w=(\d+) g=(\d+) c=(\d+)\n",
                   "n total_us p50_ms_upper p95_ms_upper max_us at_least_25ms at_least_50ms queue_us stale_us gpu_wait_us copy_us")
        if not sample: continue
        n=sample["n"]
        elapsed=sample["total_us"]
        if not (n>=sample["at_least_25ms"]>=sample["at_least_50ms"] and
                0<=sample["p50_ms_upper"]<=sample["p95_ms_upper"]<=101 and
                (n==elapsed==sample["max_us"]==0 or n>0 and 0<sample["max_us"]<=elapsed<=n*sample["max_us"])): continue
        sample["framebuffer_fps"]=round(1e6*n/elapsed,2) if elapsed else None
        report["frame_intervals"][kind]=sample
    report["gpu_clocks"]=one(r"PKX-PERF mhz=(\d+) peak=(\d+) changes=(\d+) touch=(\d+) limit=(\d+) drain=(\d+) errors=(\d+)\n",
                             "last_vote_mhz peak_vote_mhz changes touch_changes limited drain_busy failures")
    report["vm_stats"]=rows(r"PKX-PERF sec=(\d+) min_free=(\d+) at=(\d+) max_wire=(\d+) active=(\d+) tsens=(\d+)\n",
                            "sample minimum_free_pages minimum_at maximum_wired_pages active_pages peak_tenths_c")
    report["view_counts"]=rows(r"PKX-VIEWS t=(\d+) before=(\d+) all=(\d+) h=(\d+) list=(\d+) images=(\d+) hosts=(\d+)\n",
                               "time_ms public_windows all_windows home_windows pages icon_images hosts")
    report["ui_exits"]=[dict(app=app,pid=int(pid),status=int(status),signal=int(signal),
                              namespace=int(ns),code=int(code,0))
        for app,pid,status,signal,ns,code in re.findall(
            r"PKX-EXIT (SpringBoard|backboardd|Setup) pid=(\d+) status=(-?\d+) signal=(\d+) ns=(\d+) code=(\w+)",k)]
    report.update(ui_totals=total,display=display,home_observations=home,
                  home_seed_loaded="stage0dsu: HakiOS SETUP=0 disposable RAM seed present" in k)
    report["setup_flow_requests"]=[dict(pid=int(pid),reason=int(reason),selected=int(selected or reason))
        for pid,reason,selected in re.findall(
            r"PAGANI-UI request pid=(\d+) flow=(-?\d+)(?: selected=(-?\d+))?\n",k)]
    report["desktop_mode_ready"]=bool(re.search(r"PAGANI-UI mode try=\d+ class=1 args=3 types=(?:BQ|v[qQiI]) ready=1\n",k))
    report["offline_shell_enabled"]=("stage0dsu: PKX110 offline UI test 24B119" in k and
        "PAGANI-UI PKX110 ram guest=1" in k and "PAGANI-UI PKX110 ram guest=0" not in k)
    report["setup_preferences"]=one(r"PAGANI-UI seed v=(\d+) done=(\d+) all=(\d+) standardOff=(\d+) sameBuild=(\d+)\n",
                                    "version done all no_standard_intro current_build")
    names=("SpringBoard","backboardd")
    report["ui_restarts"]={name:max(0,len(report[name]["pids"])-1) for name in names}
    for name,label in zip(names,("sb","bb")):
        if total:
            report["ui_restarts"][name]=max(report["ui_restarts"][name],total[label]-1)
    responsive=all(len(report[name]["pids"])==1 and not report[name]["terminated"] and
        {10,45,90,135,180,225,270}<=set(report[name]["main_queue_s"][report[name]["pids"][0]]) for name in names)
    gpu=report["gpu_evidence"]
    steady=bool(total and total["sb"]==total["bb"]==1 and not total["exits"] and not report["ui_exits"]
        and report["ui_crash_lines"]=={"SpringBoard":0,"backboardd":0,"Setup":0}
        and responsive and report["return_timer_seen"] and report["planned_seconds"]>=300
        and report["panel_geometry"] and not report["omission_before_reset"] and report["log_end_seen"]
        and not report["dsu"]["errors"] and not report["dsu"]["writes"] and report["dsu"]["reads"]>0
        and "pagani: GPU journal complete bytes=" in k and "GPU journal incomplete" not in k
        and "panic marker count=" not in k and not gpu["kernel_panics"] and "OpenDuet: reset asked" in text)
    report["stable_ui_300s"]=steady
    views=[h for h in home if h["pid"] in report["SpringBoard"]["pids"] and h["windows"] and h["roots"]
           and h["icons"]>=h["dock_icons"]>=1 and h["dock"] and not h["cover"] and not h["limit"]]
    report["uncovered_home_samples"]=len(views)
    report["dock_glass_view_observed"]=any(h["glass"] for h in views)
    report["liquid_glass_visual_verified"]=False
    # Do not infer Home from process existence or from a Dock underneath another window.
    # The frame must fall within an interval bracketed by two visible Home inspections.
    matches=[p for p in gpu["linked_compositor_frames"] if p["native"] and p["size"]=="1216x2640" and
        p["pid"] in report["backboardd"]["pids"] and any(
            a in views and b in views and a["pid"]==b["pid"] and 0<b["time_ms"]-a["time_ms"]<=60000
            and a["time_ms"]*1000<=p["time_us"]<=b["time_ms"]*1000 for a,b in zip(home,home[1:]))]
    gpu["frames_during_home_observations"]=[f["frame"] for f in matches]
    gpu["glass_commits_during_home"]=[f["commit"] for f in matches if f["glass_mask"]]
    gpu["glass_on_display_during_home"]=[f["frame"] for f in matches if f["direct_glass_mask"]]
    gpu["desktop_hardware_rendering_verified"]=bool(steady and report["home_seed_loaded"] and
        ("PKX110 frame timing and color probes" not in k or gpu["color_readback_verified"]) and
        ("PKX110 24B119 disposable desktop" not in k or gpu["texture_readback_verified"]) and
        not gpu["setup_pages"] and total["home"]==len(home) and not total["metal_errors"] and
        not total["dropped"] and not gpu["metal_errors"] and gpu["native_surface_readback_verified"] and
        display and display["shown"]>=display["native"]>=len(matches)>=2 and not display["lost"] and
        display["first_us"]<=matches[0]["time_us"]<matches[-1]["time_us"]<=display["last_us"] and
        matches[-1]["frame"]<=display["shown"] and gpu["sustained_native_samples"])
    if "PKX110 UIKit blur probe" in k:
        report["materials"]=material_evidence(k,steady,gpu)


def material_evidence(k,steady,gpu):
    """Only infer spatial filtering from the card's own high-contrast edges.
    Tint, opacity, a compiled shader or a static translucent region are insufficient."""
    def rows(pattern,fields):
        return [dict(zip(fields.split(),map(int,m.groups()))) for m in re.finditer(pattern+r"\n",k)]
    cards=rows(r"PKX-CHART id=(\d+) ms=(\d+) sw=(\d+) sh=(\d+) glass=([01]) reduce=([01]) contrast=([01])",
               "ordinal ms screen_w screen_h glass reduce contrast")
    bands=rows(r"PKX-BAND i=(\d+) r=(\d+) s=(\d+) a=(\d+) b=(\d+) w=(\d+) m=(\d+) x=(\d+)",
               "ordinal row stripe low high transition_px center reversals")
    runs=rows(r"PKX-CARD i=(\d+) t=(\d+) f=(\d+) seen=(\d+) n=(\d+) move=(\d+) us=(\d+) p=(\d+),(\d+) l=(\d+),(\d+) g=(\d+) q=(\d+)",
              "ordinal us fence seen intervals changes total_us p50_ms_upper p95_ms_upper late very_late gpu_wait_us queue_us")
    windows=rows(r"PKX-FX t=(\d+) n=(\d+) d=(\d+) e=(\d+) f=(\d+) l=(\d+) p=(\d+),(\d+),(\d+),(\d+),(\d+),(\d+),(\d+)",
                 "sec frames draws encode_us flush_us over_budget background foreground narrow variable downsample upsample compute")
    stages=re.findall(r"PKX-FX k=[1-6] [^\n]+",k)
    confirmed=[]
    for t in runs:
        n=t["intervals"]
        t["bands"]={}
        t["timing_valid"]=bool(1_800_000<=t["total_us"]<=3_600_000 and t["seen"]>n>=t["changes"]>=8
            and 0<=t["very_late"]<=t["late"]<=n and 0<t["p50_ms_upper"]<=t["p95_ms_upper"]<=101)
        if t["timing_valid"]:
            t["presentation_rate"]=round(1e6*n/t["total_us"],2)
            t["pattern_change_rate"]=round(1e6*t["changes"]/t["total_us"],2)
        match=[c for c in cards if 0<=t["us"]-1000*c["ms"]<=2_000_000]
        t["chart_match"]=len(match)==1 and bool(t["fence"]) and t["seen"]>=2
        found=[b for b in bands if b["ordinal"]==t["ordinal"]]
        if not t["chart_match"] or [b["row"] for b in found]!=[0,1,2,3]: continue
        ref=found[0]
        t["control_ok"]=bool(ref["stripe"]>=180 and ref["low"]<=40 and ref["high"]>=215 and
            ref["transition_px"]<=4 and ref["reversals"]<=2)
        for b,name in zip(found,("raw","light","dark","glass")):
            if name=="glass" and not match[0]["glass"]: continue
            contrast=b["high"]-b["low"]
            b["range"]=contrast
            b["edge_softened"]=bool(t["control_ok"] and name!="raw" and contrast>=16 and
                b["low"]+2<b["center"]<b["high"]-2 and 8<=b["transition_px"]<=270 and
                b["reversals"]<=4 and b["stripe"]*5<contrast*4 and
                all(0<=b[key]<=255 for key in ("stripe","low","high","center")))
            t["bands"][name]=b
        if steady and gpu["native_compositor_verified"] and not gpu["metal_errors"] and not match[0]["reduce"]:
            confirmed.append([name for name,b in t["bands"].items() if b["edge_softened"]])
    return dict(cards=cards,measurements=runs,shaders=stages,windows=windows,
                repeatable_softening=[name for name in ("light","dark","glass")
                    if len(confirmed)==2 and [c["ordinal"] for c in cards]==[1,2]
                    and len(runs)==2 and runs[1]["us"]>runs[0]["us"]+20_000_000
                    and runs[1]["fence"]>runs[0]["fence"] and runs[0]["ordinal"]==1 and runs[1]["ordinal"]==2
                    and all(name in names for names in confirmed)])


def rail_report(text, dt):
    """Derive the PMIC channel through the actual DT phandle, never from the donor."""
    answer = {}
    for name in ("io","io12","ant-share","aon","dig","rfa1","rfa2"):
        label="vdd-wlan-"+name
        supply=re.findall(r"(?m)^\s*"+label+r"-supply = <(0x[0-9a-f]+)>;",dt)
        limits=re.findall("qcom,"+label+r"-config = <(0x[0-9a-f]+) (0x[0-9a-f]+) ",dt)
        check(len(supply)==len(limits)==1,"Ambiguous rail "+label)
        ids=re.findall(r"periph-([0-9a-f]+)-supply = <"+supply[0]+">;",dt)
        check(len(ids)==1,"Ambiguous PMIC channel "+label)
        readings=set(re.findall("pagani: rail ppid=0x"+ids[0]+
                    r" rc=0 mv=(\d+) status=(\w+) en=(\w+) mode=(\w+)",text))
        check(len(readings)==1,"Missing or conflicting observations for "+label)
        mv,status,en,mode=map(lambda v:int(v,0),readings.pop())
        lo,hi=[int(x,0)//1000 for x in limits[0]]
        shared="qcom,vccq-parent-supply = <"+supply[0]+">;" in dt
        answer[label]=dict(phandle=supply[0],ppid="0x"+ids[0],requested_mV=[lo,hi],
            observed_setpoint_mV=mv,enabled=bool(en&128),in_regulation=bool(status&128),
            in_requested_range=lo<=mv<=hi,ufs_parent=shared)
    check([name for name,v in answer.items() if v["ufs_parent"]]==["vdd-wlan-rfa2"],
          "Shared UFS parent changed")
    return answer


def summary(folder):
    manifest = json.loads((folder / "manifest.json").read_text())
    trial = manifest["trial_id"]
    events = (folder / "events.log").read_text()
    raw = (folder / "verified.txt").read_bytes()
    text = raw.decode(errors="replace").replace("\r","")
    check(re.fullmatch("[0-9a-f]{12}", trial) and "Matched trial " + trial in events
          and set(re.findall(r"PAGANI-TRIAL (\w+)", text)) == {trial}, "Trial ID mismatch")
    check(manifest["sha256"] in events and manifest["args"] in text, "Image or boot command mismatch")
    check(manifest["entries"]["identity"] ==
          "4ba23a995e9409554bb5bcc9f3f348053318dca9a931ae0a1e53af35ed063a83", "Different identity")
    check("Android _a boot complete" in events and "DSU installed\ndisabled\n[0] hakios27" in events,
          "Recovery not confirmed")
    before = (folder / "before.log").read_bytes()
    after = (folder / "after.log").read_bytes()
    check(before == after and after.count(b" verified ") == 14 and b"GPT copies" in after
          and all(f"{phase}: GPT and 14 boot components match" in events for phase in ("before","after")),
          "Boot components or partition geometry not confirmed")
    report = dict(trial=trial, log_sha256=hashlib.sha256(raw).hexdigest(),
                  recovered_android_slot="_a", backup_verified=True, dsu_enabled=False)
    def tuples(pattern):
        return [tuple(int(n, 0) for n in row) for row in re.findall(pattern, text)]
    def limits(data):
        return [min(data),max(data)] if data else None
    disk = tuples(r"pagani: DSU reads=(\d+) errors=(\d+) bytes=(\d+) writes=(\d+)")
    check(len(disk) == 1 and "matched DSU metadata and three APFS blocks" in text,
          "No unambiguous DSU evidence")
    report["dsu"] = dict(zip(("reads","errors","bytes","writes"),disk[0]))
    report["base_checks"] = "35 checks, 0 failed" in text
    report["planned_seconds"] = int(re.search(r"loader_return_after=(\d+)",manifest["args"])[1])
    report["return_timer_seen"] = "loader_return_after expired" in text
    report["supervised_heartbeats"]=tuples(r"pagani: supervised heartbeat (\d+) at (\d+)s")
    report["usb_reports"]=tuples(r"pagani: USB report pass=(\d+) cable=(\d+) status=(\d+) ma=(-?\d+)")
    if manifest.get("audio_overlay"):
        report["overlay_mounted"]="stage0dsu: PKX110 24B119 overlay 4 ro mounts 7 files verified" in text
        counters=tuples(r"pagani: audio log hal=(\d+) play=(\d+) mixer=(\d+) bt=(\d+) usb=(\d+) alert_fault=(\d+) mix_fault=(\d+)")
        report["audio_log_mentions"]=dict(zip(("hal","playing","mixer_path","bluetooth_audio_path",
            "usb_audio_path","safetyalertsd_faults","audiomxd_faults"),counters[0])) if len(counters)==1 else None
        report["physical_audio_tested"]=False
    report["safetyalertsd_fault_lines_before_cutoff"]=next(iter(re.findall(r"safetyalertsd fault lines=(\d+)",text)),None)
    report["last_display_sample_s"] = max(map(int,re.findall(r"pagani: live (\d+)s lit=",text)),default=None)
    report["panel_geometry"] = "pagani: live end geometry match 1" in text
    report["async_disabled_requested"] = "hakios: caenv: CA_DISABLE_ASYNCHRONOUS=1" in text
    report["unverified_blocks"] = text.count("<unverified block omitted>")
    report["omission_before_reset"] = "<unverified block omitted>" in text.split("OpenDuet: reset asked")[0]
    report["log_end_seen"] = "== END PAGANI XNU LOG ==" in text
    if manifest.get("gx_profile"):
        report["gpu_evidence"] = gpu_evidence(text)
    report["crashes"] = sorted(set(re.findall(r"hakios: crash (\S+\[\d+\] signal \d+)",text)))
    ui=tuples(r"pagani: UI crashes SpringBoard=(\d+) backboardd=(\d+) Setup=(\d+)")
    report["ui_crash_lines"]=dict(zip(("SpringBoard","backboardd","Setup"),ui[0])) if len(ui)==1 else None
    for name in ("SpringBoard","backboardd"):
        loads=sorted(set(map(int,re.findall(rf"PAGANI-APP {name} pid=(\d+) loaded",text))))
        heart=tuples(rf"PAGANI-APP {name} pid=(\d+) main-queue (\d+)")
        report[name] = dict(pids=loads,main_queue_s={pid:sorted(set(sec for p,sec in heart if pid==p))
                                                      for pid in loads},
                            terminated=bool(re.search(rf"{name}\[\d+\] ends by signal|PKX-EXIT {name} pid=",text)))
    if "gpu_evidence" in report: home_evidence(report,text)
    frames=tuples(r"S3910 alive frames=(\d+) touches=(\d+) errors=(\d+)")
    report["touch"] = dict(last_controller_counters=frames[-1] if frames else None,
                           synthetic_completed="S3910 synthetic end 31 events" in text,
                           down_accepted="PAGANI-HID type=1 accepted=1" in text,
                           up_accepted="PAGANI-HID type=3 accepted=1" in text)
    gauge=tuples(r"gauge pass=(\d+) soc=(\d+) mv=(\d+) ma=(-?\d+) temp_centi=(-?\d+)")
    report["gauge"] = {name:limits([row[i] for row in gauge]) for i,name in
                       enumerate(("pass","percent","mV","mA","centi_C"))}
    report["thermal_tenths_C"] = limits([int(x) for x in re.findall(r"TSENS sample \d+ hottest=(-?\d+)",text)])
    report["usb_observer"] = sorted(set(re.findall(r"pagani: USB pass=\d+ (.+)",text)))
    report["s7i_mV"] = sorted(set(map(int,re.findall(r"rail ppid=0x8ad rc=0 mv=(\d+)",text))))
    if report["s7i_mV"]:
        report["wireless_rails"]=rail_report(text,(Path(__file__).resolve().parents[1]/"private/pkx110.dts").read_text())
    report["uart_identified_and_restored"] = ("proto=2 disabled=0 status=0" in text
                                              and "halted=0 restored=0xf10000" in text)
    report["disabled"] = ["legacy_gpu" if key=="gpu" and "adreno8=" in manifest["args"] else key
                          for key in ("gpu","metal","wifi","bt") if key+"=0" in manifest["args"].split()]
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folders", nargs="+", type=Path)
    for path in parser.parse_args().folders:
        result=summary(path)
        (path/"result.json").write_text(json.dumps(result,indent=2)+"\n")
        print(path.name, result["trial"], result["backboardd"], result["crashes"],
              "sensor range",result["thermal_tenths_C"])
