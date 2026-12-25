"""Fast horizontal reversals in the dual-Home-marker RAM test.

The ordinary six-swipe test and the interactive guest are unchanged.
Use the control-center log slots for three measurements on the stock grid.
"""
import shutil
import subprocess


def region(file,edit,start,end,replacement):
    body=file.read_text()
    if body.count(start)!=1 or body.count(end)!=1:
        raise ValueError("review burst profile anchors "+start+" "+end)
    offset=body.index(start)
    edit(file,body[offset:body.index(end,offset)],replacement)


def configure(root,tree,out,edit):
    kit=tree/"iokit/Kernel"
    test=out/"flick-test"
    subprocess.run(["cc","-std=c11","-Wall","-Wextra","-Werror","-O2",
                    root/"tools/pagani_flick_test.c","-o",test],check=True)
    subprocess.run([test],check=True)
    shutil.copyfile(root/"tools/pagani_flick.h",tree/"pagani_flick.h")
    shutil.copyfile(root/"tools/pagani_icons.h",kit/"pagani_icons.h")
    touch=tree/"pagani_touch.c"
    region(touch,edit,'#include "pagani_pull.h"','static void pkx_post_lab(',
           '#include "pagani_flick.h"\n')
    region(touch,edit,"    if (s->late.pass==6 &&","    struct pkx_motion *m=s->round",
           "    int e=pkx_flick_tick(s,now,card,physical,healthy);\n")
    edit(touch,'!pkx_pulls.stop && pkx_pulls.index<7','motion.late.pass<PKX_FLICKS')
    edit(kit/"pagani_dock.h","z->gestures>=6","z->gestures>=24")
    # Emit neither the idle control-center CPU windows nor a bogus set of
    # zero duration pulls. Leave all existing error and crash records intact.
    edit(tree/"loader_return.c",'    if (!__builtin_strncmp(line,"PKX-FX cc ",10)) return false;',
         '''    if (!__builtin_strncmp(line,"PKX-FX cc ",10) ||
        !__builtin_strncmp(line,"PKX-FX cpu ",11)) return false;''')
    fb=kit/"MiniIOMobileFramebuffer.cpp"
    region(fb,edit,"#define PKX_LIFT_TIMING 1","static pkx_pacing pkx_late;",r'''#include "pagani_icons.h"
static pkx_tile_sample pkx_grids[3];
static pkx_run_gap pkx_runs[2];
''')
    region(fb,edit,'    adreno8_say("PKX-WALL pull n=', '    pkx_write_times("pages",&pkx_lab.drag);',
           r'''    for (unsigned k=0;k<2;k++) {
        const pkx_run_gap &g=pkx_runs[k];
        adreno8_say("PKX-PERF rush %u %u,%u,%u,%u,%u,%u\n",k,g.n,
            (unsigned)(g.last-g.start),g.worst,g.over25,g.over50,g.repeats);
        if (pkx_grids[k].ms)
            adreno8_say("PKX-FX tiles %u %u %s\n",k,pkx_grids[k].ms,pkx_grids[k].text);
    }
    if (pkx_grids[2].ms)
        adreno8_say("PKX-WALL tiles 2 %u %s\n",pkx_grids[2].ms,pkx_grids[2].text);
''')
    region(fb,edit,'                if (sample>=212000000 && sample<295000000',
           '                static const unsigned marks[]={58,118,211};',r'''                if (sample>99000000 && sample<241000000 &&
                    !strcmp(pkx_waited[0].who,"backboardd") && pkx_waited[0].fence &&
                    pkx_waited[0].fence==__atomic_load_n(&s->drawn,__ATOMIC_ACQUIRE)) {
                    uint64_t marker=__atomic_load_n(&pkx_card_clock,__ATOMIC_ACQUIRE);
                    uint64_t down=__atomic_load_n(&pkx_lab_press,__ATOMIC_ACQUIRE);
                    unsigned done=__atomic_load_n(&pkx_late_swipes,__ATOMIC_ACQUIRE);
                    if (down && sample>=down && sample-down<550000)
                        pkx_run_gap_add(&pkx_runs[down>175000000],sample,down,pkx_waited[0].fence,
                            down>175000000 ? done : __atomic_load_n(&pkx_swipe_count,__ATOMIC_ACQUIRE));
                    unsigned which=3;
                    if (marker>=99000000 && sample>=marker+7400000 && sample<marker+8400000)
                        which=marker>=175000000;
                    if (done==24 && sample>=215000000) which=2;
                    if (which<3 && !pkx_grids[which].ms && !pkx_marked(s->pixels()))
                        pkx_tiles(&pkx_grids[which],s->pixels(),(size_t)fRowBytes*fPanelHeight,sample);
                }
''')


def turn(root,tree,out,edit,stress=False):
    kit=tree/"iokit/Kernel"
    test=out/"turn-test"
    flags=["-DPKX_GRID_STRESS"] if stress else []
    subprocess.run(["cc","-std=c11","-Wall","-Wextra","-Werror","-O2",*flags,
                    root/"tools/pagani_turn_test.c","-o",test],check=True)
    subprocess.run([test],check=True)
    shutil.copyfile(root/"tools/pagani_turn.h",tree/"pagani_turn.h")
    if stress:
        edit(tree/"pagani_turn.h","#pragma once","#pragma once\n#define PKX_GRID_STRESS 1")
    shutil.copyfile(root/"tools/pagani_target.h",kit/"pagani_target.h")
    touch=tree/"pagani_touch.c"
    edit(touch,'#include "pagani_flick.h"',r'''#include "pagani_flick.h"
#include "pagani_turn.h"
uint64_t pkx_feedback;
static struct pkx_turn pkx_action;
static unsigned pkx_summary[9];
unsigned pkx_turn_stat(unsigned i);
unsigned pkx_turn_stat(unsigned i)
{
    return i<9 ? __atomic_load_n(&pkx_summary[i],__ATOMIC_ACQUIRE):0;
}
static void pkx_post_turn(uint64_t now,uint64_t card,int physical,int healthy)
{
    struct pkx_turn *p=&pkx_action;
    unsigned turns=p->turns,stop=p->stop;
    uint64_t seen=__atomic_load_n(&pkx_feedback,__ATOMIC_ACQUIRE);
    int e=pkx_turn_tick(p,now,card,seen,physical,healthy);
    if (e || turns!=p->turns || stop!=p->stop) {
        unsigned values[]={p->taps,p->swipes,p->turns,p->stop,p->first,p->maxfirst,p->maxback,p->back,p->waited};
        for(unsigned i=0;i<9;i++) __atomic_store_n(&pkx_summary[i],values[i],__ATOMIC_RELEASE);
    }
    if (e==PKX_NONE) return;
    hakios_touch_post(e==PKX_PRESS?HAKIOS_TOUCH_DOWN:
        e==PKX_LIFT?HAKIOS_TOUCH_UP:HAKIOS_TOUCH_MOVE,9,p->x,p->y);
}''')
    a="    int e=pkx_flick_tick(s,now,card,physical,healthy);"
    edit(touch,a,'''    if (s->late.pass==PKX_FLICKS && !s->late.stopped && !s->first.stopped) {
        pkx_post_turn(now,card,physical,healthy);
        return;
    }
'''+a)
    edit(touch,"motion.late.pass<PKX_FLICKS)",
         "!pkx_action.stop && pkx_action.turns<PKX_TURNS)")
    fb=kit/"MiniIOMobileFramebuffer.cpp"
    region(fb,edit,'#include "pagani_icons.h"','static pkx_run_gap pkx_runs[2];',r'''#include "pagani_icons.h"
#include "pagani_target.h"
static pkx_target pkx_turn_view;
extern "C" unsigned pkx_turn_stat(unsigned);
extern "C" uint64_t pkx_feedback;
extern "C" unsigned pkx_stock_jobs[4];
''')
    region(fb,edit,'        if (pkx_grids[k].ms)','    pkx_write_times("pages",&pkx_lab.drag);',
           r'''    }
    adreno8_say("PKX-WALL turns %u,%u,%u,%u,%u,%u,%u,%u,%u\n",
        pkx_turn_stat(0),pkx_turn_stat(1),pkx_turn_stat(2),pkx_turn_stat(3),pkx_turn_stat(4),
        pkx_turn_stat(5),pkx_turn_stat(6),pkx_turn_stat(7),pkx_turn_stat(8));
    adreno8_say("PKX-WALL icon %u,%u,%u,%u,%u,%u,%u,%u,%u,%u\n",
        pkx_turn_view.seeded,pkx_turn_view.n,pkx_turn_view.markers,pkx_turn_view.away,
        pkx_turn_view.black,pkx_turn_view.peak,__atomic_load_n(&pkx_stock_jobs[0],__ATOMIC_ACQUIRE),
        __atomic_load_n(&pkx_stock_jobs[1],__ATOMIC_ACQUIRE),
        __atomic_load_n(&pkx_stock_jobs[2],__ATOMIC_ACQUIRE),
        __atomic_load_n(&pkx_stock_jobs[3],__ATOMIC_ACQUIRE));
''')
    edit(fb,'                if (sample>99000000 && sample<241000000 &&\n'
            '                    !strcmp(pkx_waited[0].who,"backboardd") && pkx_waited[0].fence &&\n'
            '                    pkx_waited[0].fence==__atomic_load_n(&s->drawn,__ATOMIC_ACQUIRE)) {\n'
            '                    uint64_t marker=__atomic_load_n(&pkx_card_clock,__ATOMIC_ACQUIRE);',
        '''                if (sample>99000000 && sample<286000000 &&
                    !strcmp(pkx_waited[0].who,"backboardd") && pkx_waited[0].fence &&
                    pkx_waited[0].fence==__atomic_load_n(&s->drawn,__ATOMIC_ACQUIRE)) {''')
    region(fb,edit,'                    unsigned which=3;', '                static const unsigned marks[]={58,118,211};',
           r'''                    if (sample>=213000000 && done==24) {
                        uint64_t state=pkx_target_frame(&pkx_turn_view,s->pixels(),(size_t)fRowBytes*fPanelHeight,
                            sample,pkx_waited[0].fence);
                        __atomic_store_n(&pkx_feedback,state,__ATOMIC_RELEASE);
                    }
                }
''')
    edit(kit/"AnnibaleGPU.cpp",'#include "AnnibaleGPUSubmit.inc"',
         'extern "C" { unsigned pkx_stock_jobs[4]; }\n#include "AnnibaleGPUSubmit.inc"')
    file=kit/"AnnibaleGPUSubmit.inc"
    tag='        if (fSubmits<4 || !(fSubmits & 255) || !strcmp(who,"pkx_draw")) {'
    edit(file,tag,'''        if (!fSubmits) {
            unsigned k=!strcmp(who,"Preferences")?0:!strcmp(who,"SpringBoard")?1:
                !strncmp(who,"iconservicesage",15)?2:!strcmp(who,"backboardd")?3:4;
            if (k<4) __atomic_fetch_add(&pkx_stock_jobs[k],1u,__ATOMIC_RELAXED);
        }
'''+tag)


def first_page(root,tree,out,edit):
    test=out/"first-test"
    subprocess.run(["cc","-std=c11","-Wall","-Wextra","-Werror","-O2","-DPKX_GRID_STRESS",
                    "-DPKX_STUDIO","-DPKX_FIRST_PAGE",root/"tools/pagani_turn_test.c","-o",test],check=True)
    subprocess.run([test],check=True)
    kit=tree/"iokit/Kernel"
    for folder,header in ((kit,"pagani_target.h"),(tree,"pagani_turn.h")):
        shutil.copyfile(root/"tools/pagani_first_page.h",folder/"pagani_first_page.h")
        edit(folder/header,"#pragma once","#pragma once\n#define PKX_FIRST_PAGE 1")


def cut_early(root,tree,out,edit,fixed=False,chain=False):
    """Compare the visual trigger with direct tap-to-swipe timing."""
    test=out/"cut-test"
    subprocess.run(["cc","-std=c11","-Wall","-Wextra","-Werror","-O2","-DPKX_GRID_STRESS",
                    "-DPKX_STUDIO","-DPKX_FIRST_PAGE","-DPKX_CUT_EARLY",
                    *(["-DPKX_FIXED_CUT"] if fixed else []),
                    *(["-DPKX_CHAIN"] if chain else []),
                    root/"tools/pagani_turn_test.c","-o",test],check=True)
    subprocess.run([test],check=True)
    kit=tree/"iokit/Kernel"
    for header in (kit/"pagani_target.h",tree/"pagani_turn.h"):
        edit(header,"#define PKX_FIRST_PAGE 1","#define PKX_FIRST_PAGE 1\n#define PKX_CUT_EARLY 1")
        if fixed:
            edit(header,"#define PKX_CUT_EARLY 1","#define PKX_CUT_EARLY 1\n#define PKX_FIXED_CUT 1")
        if chain:
            edit(header,"#define PKX_FIXED_CUT 1","#define PKX_FIXED_CUT 1\n#define PKX_CHAIN 1")
    touch=tree/"pagani_touch.c"
    edit(touch,"unsigned pkx_summary[14];","unsigned pkx_summary[14+PKX_TURNS];")
    edit(touch,"return i<14 ? __atomic_load_n","return i<14+PKX_TURNS ? __atomic_load_n")
    a="        unsigned values[]={p->taps,"
    edit(touch,a,'''        if (p->state==PKX_APP_UP && e==PKX_PRESS && p->taps && p->taps<=PKX_TURNS)
            __atomic_store_n(&pkx_summary[13+p->taps],p->cut[p->taps-1],__ATOMIC_RELEASE);
'''+a)
    fb=kit/"MiniIOMobileFramebuffer.cpp"
    edit(fb,"pkx_turn_stat(2)==32","pkx_turn_stat(2)==2*PKX_FIRST_COUNT")
    a='    adreno8_say("PKX-WALL turns '
    edit(fb,a,r'''    // Each pair encodes a 2 ms upper bound, 0 denotes an absent gesture.
    char cut[4*PKX_FIRST_COUNT+1]={};
    static const char code[]="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_";
    for (unsigned i=0;i<2*PKX_FIRST_COUNT;++i) {
        unsigned q=(pkx_turn_stat(14+i)+1999u)/2000u;
        cut[2*i]=code[(q>>6)&63u];
        cut[2*i+1]=code[q&63u];
    }
    adreno8_say("PKX-ART cuts %s\n",cut);
'''+a)
    if fixed:
        edit(fb,"PKX-ART cuts %s","PKX-ART timed %s")
    if chain:
        edit(touch,"unsigned pkx_summary[14+PKX_TURNS];","unsigned pkx_summary[16+PKX_TURNS];")
        edit(touch,"return i<14+PKX_TURNS ?","return i<16+PKX_TURNS ?")
        edit(touch,"        unsigned values[]={p->taps,",'''        __atomic_store_n(&pkx_summary[14+PKX_TURNS],p->moved,__ATOMIC_RELEASE);
        __atomic_store_n(&pkx_summary[15+PKX_TURNS],p->early_motion,__ATOMIC_RELEASE);
        unsigned values[]={p->taps,''')
        edit(fb,'    adreno8_say("PKX-ART timed %s\\n",cut);',
             r'''    adreno8_say("PKX-ART chain %s %x,%x\n",cut,pkx_turn_stat(14+2*PKX_FIRST_COUNT),
                pkx_turn_stat(15+2*PKX_FIRST_COUNT));''')
    # Keep the new observations bounded. These two diagnostic lines never
    # describe a fault, exit, app lifetime or verification condition.
    a="    pkx_trace_request(line);"
    edit(tree/"loader_return.c",a,'''    if (!__builtin_strncmp(line,"PKX-ART request ",16) ||
        !__builtin_strncmp(line,"PKX-ART layer ",14)) return false;
'''+a)


def near_tile(root,tree,out,edit):
    test=out/"near-tile-test"
    subprocess.run(["cc","-std=c11","-Wall","-Wextra","-Werror","-O2","-DPKX_GRID_STRESS",
                    "-DPKX_STUDIO","-DPKX_NEAR_TILE",root/"tools/pagani_turn_test.c","-o",test],check=True)
    subprocess.run([test],check=True)
    edit(tree/"iokit/Kernel/pagani_target.h","#pragma once",
         "#pragma once\n#define PKX_NEAR_TILE 1")


def measure_launch(root,tree,out,edit):
    """Diagnostic only. Samples never authorize the next tap."""
    test=out/"launch-frame-test"
    subprocess.run(["cc","-std=c11","-Wall","-Wextra","-Werror","-O2",
                    root/"tools/pagani_launch_frames_test.c","-o",test],check=True)
    subprocess.run([test],check=True)
    touch=tree/"pagani_touch.c"
    edit(touch,"uint64_t pkx_feedback;","uint64_t pkx_feedback,pkx_phase_at;")
    a="    if (e || turns!=p->turns || stop!=p->stop) {"
    edit(touch,a,a+r'''
        /* Keep the timestamp of the first finger-down throughout return. */
        uint64_t phase=0;
        if (!p->stop && p->state==PKX_APP_OPEN) phase=(p->start<<8)|p->taps;
        if (!p->stop && p->state==PKX_APP_UP) phase=(p->start<<8)|64u|p->taps;
        if (!p->stop && p->state==PKX_APP_RETURN) phase=__atomic_load_n(&pkx_phase_at,__ATOMIC_RELAXED);
        __atomic_store_n(&pkx_phase_at,phase,__ATOMIC_RELEASE);''')
    kit=tree/"iokit/Kernel"
    shutil.copyfile(root/"tools/pagani_launch_frames.h",kit/"pagani_launch_frames.h")
    fb=kit/"MiniIOMobileFramebuffer.cpp"
    a="static pkx_tile_sample pkx_studio_tiles;"
    edit(fb,a,a+r'''
#include "pagani_launch_frames.h"
extern "C" uint64_t pkx_phase_at;
static pkx_launch_window pkx_launch_series[2];
static pkx_launch_window pkx_launch_cold[2];
static pkx_tile_sample pkx_end_tiles;''')
    a="                        if (state) __atomic_store_n(&pkx_feedback,state,__ATOMIC_RELEASE);"
    edit(fb,a,a+r'''
                        if (state) {
                            uint64_t phase=__atomic_load_n(&pkx_phase_at,__ATOMIC_ACQUIRE);
                            if (phase) pkx_launch_sample(&pkx_launch_series[(phase>>6)&1],
                                &pkx_launch_cold[(phase>>6)&1],
                                (unsigned)(phase&63),phase>>8,sample,pkx_waited[0].fence);
                            if ((state&3)==1 && !phase && !pkx_end_tiles.ms && pkx_turn_stat(2)==32)
                                pkx_tiles(&pkx_end_tiles,s->pixels(),(size_t)fRowBytes*fPanelHeight,sample);
                        }''')
    a='    adreno8_say("PKX-WALL turns '
    edit(fb,a,r'''    for (unsigned k=0;k<2;k++) {
        const auto &f=pkx_launch_series[k];
        adreno8_say("PKX-ART frames %u %u,%u,%u,%u,%u,%u,%u\n",k,f.runs,f.count,f.elapsed,
                    pkx_launch_p95(&f),f.peak,f.late,f.severe);
        const auto &c=pkx_launch_cold[k];
        adreno8_say("PKX-ART cold %u %u,%u,%u,%u,%u,%u,%u,%u,%u,%u\n",k,
                    c.runs,c.count,c.elapsed,pkx_launch_p95(&c),c.peak,c.late,c.severe,
                    c.first_total,c.first_peak,c.timed_runs);
        adreno8_say("PKX-ART starts %u %u,%u,%u,%u\n",k,f.runs,
                    f.first_total,f.first_peak,f.timed_runs);
    }
    if (pkx_end_tiles.ms) {
        char line[31]={};
        const unsigned indices[]={13,10,9,11,3};
        for (unsigned i=0;i<5;i++)
            memcpy(line+6*i,pkx_end_tiles.text+indices[i]*6,6);
        adreno8_say("PKX-ART final %u %s\n",pkx_end_tiles.ms,line);
    }
'''+a)


def launch_only(tree,edit):
    """Isolate the app workload on the first page, without issuing page turns.

    Both charts, a steady pre-marker reference, the Settings hit test, the
    displayed marker and real contact cancellation are all still required.
    Leave the page-turn counters zero and record no swipe performance.
    """
    touch=tree/"pagani_touch.c"
    region(touch,edit,"    if (s->late.pass==PKX_FLICKS &&",
           "}\n#ifdef PAGANI_LANGUAGE",'''    (void)s;
    pkx_post_turn(now,card,physical,healthy);
''')
    kit=tree/"iokit/Kernel"
    edit(kit/"MiniIOMobileFramebuffer.cpp",
         "if (sample>=213000000 && done==24) {",
         "if (sample>=205000000 && done==0 && marker>=175000000 && marker<=212000000 && sample>=marker+9000000) {")
    edit(kit/"pagani_target.h","now<213000000 ||","now<205000000 ||")


def witness(tree,edit):
    """Bounded crash attribution for the icon service, reusing XNU's existing unwind."""
    path=tree/"loader_return.c"
    a='\tsnprintf(line, sizeof(line), "hakios: crash %s[%d] signal %d pc '
    edit(path,a,r'''	/* The first icon service fault only. No payload, path or register dump. */
	static unsigned pkx_reported;
	int pkx_capture = name && !strncmp(name,"iconservicesage",15) &&
	    !__atomic_exchange_n(&pkx_reported,1u,__ATOMIC_RELAXED);
	char pkx_stack[140];
	unsigned pkx_used=0;
	if (pkx_capture) {
		snprintf(line,sizeof(line),"PKX-ART fault %d,%d,%llx,%llx,%llx\n",
		    pid,sig,HK_USER_ADDR(get_saved_state_pc(ss)),HK_USER_ADDR(get_saved_state_lr(ss)),
		    (unsigned long long)task->task_shared_region_slide);
		loader_log_line(line);
	}
'''+a)
    a='\t\tsnprintf(line, sizeof(line), "hakios:   frame %d: %llx'
    edit(path,a,r'''		if (pkx_capture && i<14) {
			if (!pkx_used) pkx_used=(unsigned)snprintf(pkx_stack,sizeof(pkx_stack),"PKX-ART stack %d",i);
			if (pkx_used+18<sizeof(pkx_stack)) {
				pkx_used+=(unsigned)snprintf(pkx_stack+pkx_used,sizeof(pkx_stack)-pkx_used,
				    ",%llx",HK_USER_ADDR(frame[1]));
			}
			if (i==6 || i==13) {
				pkx_stack[pkx_used++]='\n';
				pkx_stack[pkx_used]=0;
				loader_log_line(pkx_stack);
				pkx_used=0;
			}
		}
'''+a)
    a="\t/* and where this project's own libraries were loaded"
    edit(path,a,r'''	if (pkx_used) {
		pkx_stack[pkx_used++]='\n';
		pkx_stack[pkx_used]=0;
		loader_log_line(pkx_stack);
	}
'''+a)
    a='\t\t\t\tsnprintf(line, sizeof(line), "hakios:   frame image '
    edit(path,a,r'''				if (pkx_capture) {
					unsigned k=strnstr(path,"HakiosMetal",sizeof(path))?1:
					    strnstr(path,"libannibaleair",sizeof(path))?2:0;
					if (k) {
						snprintf(line,sizeof(line),"PKX-ART image %u,%llx\n",k,info[0]);
						loader_log_line(line);
					}
				}
'''+a)
    path=tree/"kern_exit.c"
    a='            char line[108];\n            snprintf(line,sizeof line,"PKX-ART exit '
    edit(path,a,'''            static int pkx_prev_pid[2];
            const int pkx_pid=proc_getpid(p);
            if (__atomic_exchange_n(&pkx_prev_pid[!strcmp(app,"Preferences")],pkx_pid,__ATOMIC_RELAXED)!=pkx_pid) {
'''+a)
    a='            loader_log_line(line);\n        }\n        if (app && (!strcmp(app,"SpringBoard")'
    edit(path,a,a.replace('        }\n        if','            }\n        }\n        if'))


def studio(root,tree,out,edit):
    """Observe one settled launch, then count actual fast interruption delays."""
    test=out/"studio-test"
    subprocess.run(["cc","-std=c11","-Wall","-Wextra","-Werror","-O2","-DPKX_GRID_STRESS",
                    "-DPKX_STUDIO",root/"tools/pagani_turn_test.c","-o",test],check=True)
    subprocess.run([test],check=True)
    edit(tree/"pagani_turn.h","#define PKX_GRID_STRESS 1",
         "#define PKX_GRID_STRESS 1\n#define PKX_STUDIO 1")
    edit(tree/"loader_return.c",'"PAGANI-HOME ", "PKX-EXIT ",',
         '"PAGANI-HOME ", "PKX-ART ", "PKX-EXIT ",')
    a='        if (app && (!strcmp(app,"SpringBoard") || !strcmp(app,"backboardd") || !strcmp(app,"Setup"))) {'
    edit(tree/"kern_exit.c",a,r'''        if (app && (!strcmp(app,"Preferences") || !strncmp(app,"iconservicesage",15))) {
            extern void loader_log_line(const char *);
            char line[108];
            snprintf(line,sizeof line,"PKX-ART exit %u,%d,%d,%d,%u,%#llx\n",
                !strcmp(app,"Preferences")?3u:1u,proc_getpid(p),
                WIFEXITED(rv) ? WEXITSTATUS(rv) : -1,WIFSIGNALED(rv) ? WTERMSIG(rv) : 0,
                exit_reason ? exit_reason->osr_namespace : 0,exit_reason ? exit_reason->osr_code : 0ull);
            loader_log_line(line);
        }
'''+a)
    touch=tree/"pagani_touch.c"
    edit(touch,"unsigned pkx_summary[9];","unsigned pkx_summary[14];")
    edit(touch,"return i<9 ? __atomic_load_n","return i<14 ? __atomic_load_n")
    edit(touch,"p->back,p->waited};","p->back,p->waited,p->warm,p->latest,p->slow,p->early,p->late};")
    edit(touch,"i<9;i++) __atomic_store_n","i<14;i++) __atomic_store_n")
    fb=tree/"iokit/Kernel/MiniIOMobileFramebuffer.cpp"
    edit(fb,"static pkx_target pkx_turn_view;",
         "static pkx_target pkx_turn_view;\nstatic pkx_tile_sample pkx_studio_tiles;")
    a='    adreno8_say("PKX-WALL turns '
    edit(fb,a,r'''    if (pkx_studio_tiles.ms)
        adreno8_say("PKX-ART tiles 0 %u %s\n",pkx_studio_tiles.ms,pkx_studio_tiles.text);
    adreno8_say("PKX-ART warm %u,%u,%u,%u,%u\n",
        pkx_turn_stat(9),pkx_turn_stat(10),pkx_turn_stat(11),pkx_turn_stat(12),pkx_turn_stat(13));
'''+a)
    a="                        __atomic_store_n(&pkx_feedback,state,__ATOMIC_RELEASE);"
    edit(fb,a,"                        if (state) __atomic_store_n(&pkx_feedback,state,__ATOMIC_RELEASE);")
    a="                    if (sample>=213000000 && done==24) {"
    edit(fb,a,'''                    const uint64_t marker=__atomic_load_n(&pkx_card_clock,__ATOMIC_ACQUIRE);
                    if (marker>=99000000 && marker<136000000 &&
                        sample>=marker+7400000 && sample<marker+8400000)
                        pkx_tiles(&pkx_studio_tiles,s->pixels(),(size_t)fRowBytes*fPanelHeight,sample);
'''+a)
