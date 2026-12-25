/* K90-style top-edge pulls. Only called for native 1216x2640 BGRA
 * compositor frames with an observed completion fence. Export aggregate
 * contrast, transitions and timing. Never infer the UI from clocks alone. */
#pragma once
#include <stdint.h>
#include "pagani_frame_timing.h"
#include "pagani_chart.h"
#include "pagani_dock.h"
enum { PKX_GRID=24*48 };
struct pkx_sheet {
    uint8_t home[PKX_GRID],prev[PKX_GRID];
    unsigned ref,index,moved,seen,bad,repeat,fence,peak,settled,far,back;
    unsigned distance,first_detail,last_detail,success,mask;
    uint64_t last;
    pkx_times drag;
    unsigned intervals[7],total[7],gpu[7],stall[7];
    unsigned peak_number,peak_wait,peak_window,peak_start,peak_move;
#ifdef PKX_LIFT_TIMING
    unsigned across[7];
#endif
};
static inline bool pkx_home_matches(const pkx_dock *b,const uint8_t *p)
{
    if (b->gestures!=6 || b->motion!=6 || b->black || b->white || b->flash ||
        b->flat || b->n<48 || b->repeat) return false;
    unsigned diff=0;
    for (unsigned i=0;i<256;i++) {
        unsigned xx=78+(i%16)*71,yy=322+(i/16)*107;
        diff+=pkx_delta8(pkx_y8(p+yy*4864+xx*4),b->page[i])>=24;
    }
    return diff<32;
}

/* index 0 records the idle desktop. A later transition is authorised
 * only after two observations of the preceding overlay / desktop. */
static inline unsigned pkx_sheet_sample(pkx_sheet *s,const pkx_dock *dock,const uint8_t *p,
                                        uint64_t now,unsigned fence,unsigned index,
                                        uint64_t down,uint64_t lift,
                                        unsigned gpu_wait=0,unsigned display_wait=0)
{
    if (!p || !fence || !s || index>7 || now<=s->last) return 0;
    if (!index) {
        if (s->ref || s->index || !dock || !pkx_home_matches(dock,p)) return 0;
    } else if (!s->ref || !down || now<down || index<s->index || index>s->index+1 ||
               now-down>1600000) return 0;
    if (s->fence==fence) { ++s->repeat; return 0; }
    s->fence=fence;
    bool next=index!=s->index;
#ifdef PKX_LIFT_TIMING
    /* Count a release interval once, separately from the drag distribution.
     * Zero means there was no observed presentation on both sides of lift. */
    if (index && !next && lift>down && s->last<lift && now>=lift &&
        s->last>=down && !s->across[index-1])
        s->across[index-1]=(unsigned)(now-s->last);
#endif
    if (next) {
        s->index=index;
        s->settled=s->moved=0;
    }
    unsigned change=0,dist=0,lo=255,hi=0,fine=0,sum=0;
    for (unsigned i=0;i<PKX_GRID;i++) {
        unsigned x=48+(i%24)*48,y=150+(i/24)*49;
        const uint8_t *a=p+y*4864+x*4;
        unsigned v=pkx_y8(a);
        fine+=pkx_delta8(v,pkx_y8(a+48));
        if (!index) s->home[i]=s->prev[i]=(uint8_t)v;
        change+=pkx_delta8(v,s->prev[i]);
        dist+=pkx_delta8(v,s->home[i])>=24;
        s->prev[i]=(uint8_t)v;
        sum+=v;
        if (lo>v) lo=v;
        if (hi<v) hi=v;
    }
    unsigned jump=(change+PKX_GRID/2)/PKX_GRID;
    bool invalid=hi-lo<24 || sum<PKX_GRID*12 || sum>PKX_GRID*243;
    if (!index) {
        if (invalid) return 0;
        s->first_detail=fine;
        s->last=now;
        s->ref=1;
        return 1;
    }
    if (!next && lift<down && now-down>16000) {
        unsigned us=(unsigned)(now-s->last);
        unsigned i=index-1;
        if (us>s->drag.worst) {
            s->peak_number=index;
            s->peak_move=s->intervals[i]+1;
            s->peak_wait=gpu_wait;
            s->peak_window=display_wait;
            s->peak_start=(unsigned)(now-down);
        }
        ++s->intervals[i];
        s->total[i]+=us;
        s->gpu[i]+=gpu_wait;
        if (us>s->stall[i]) s->stall[i]=us;
        pkx_add_interval(&s->drag,now-s->last,0,0,0,0);
    }
    if (jump>0 && ++s->moved>=4) s->mask|=1u<<(index-1);
    s->last=now;
    s->seen++;
    s->distance=dist;
    if (jump>s->peak) s->peak=jump;
    if (invalid || jump>92) { ++s->bad; s->settled=0; return 0; }
    if (lift<=down || now<lift+140000 || s->success>=index) return 0;
    bool opened=index&1u;
    if ((opened && dist>=PKX_GRID/5) || (!opened && dist<=PKX_GRID/18)) {
        if (++s->settled==2) {
            s->success=index;
            if (opened) {
                ++s->far;
                s->last_detail=fine;
            } else ++s->back;
            return index+1;
        }
    } else s->settled=0;
    return 0;
}
