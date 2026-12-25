/* Only the disposable guest with its matching Home marker and a verified
 * moving test card can issue these events. A real touch permanently
 * disarms this boot. Only a fresh, stable Home authorizes another tap. */
#pragma once
#define PKX_FIRST_PAGE 1
#define PKX_CUT_EARLY 1
#define PKX_FIXED_CUT 1
#define PKX_CHAIN 1
#define PKX_GRID_STRESS 1
#define PKX_STUDIO 1
#include "pagani_motion.h"
#ifdef PKX_GRID_STRESS
#ifdef PKX_FIRST_PAGE
#include "pagani_first_page.h"
#ifdef PKX_CUT_EARLY
enum { PKX_TURNS=2*PKX_FIRST_COUNT, PKX_SETTLE_US=42000, PKX_FLICK_US=104000 };
#else
enum { PKX_TURNS=2*PKX_FIRST_COUNT, PKX_SETTLE_US=115000 };
#endif
#else
enum { PKX_TURNS=32, PKX_SETTLE_US=54000 };
#endif
#else
enum { PKX_TURNS=16, PKX_SETTLE_US=110000 };
#endif
enum { PKX_APP_WAIT, PKX_APP_TAP, PKX_APP_OPEN, PKX_APP_UP, PKX_APP_RETURN };
struct pkx_turn {
    uint64_t last,start,due,opened,returned;
    unsigned state,x,y,taps,swipes,turns,stop;
    unsigned first,maxfirst,back,maxback,waited;
#ifdef PKX_CUT_EARLY
    unsigned cut[PKX_TURNS];
#endif
#ifdef PKX_FIXED_CUT
    uint64_t released;
#endif
#ifdef PKX_CHAIN
    unsigned moved,early_motion;
#endif
#ifdef PKX_STUDIO
    unsigned warm,latest,slow,early,late;
    uint64_t stationary;
#endif
};
static inline int pkx_cancel_turn(struct pkx_turn *s,unsigned cause)
{
    int lift=s->state==PKX_APP_TAP || s->state==PKX_APP_UP;
    s->stop=cause;
    s->state=PKX_APP_WAIT;
    return lift ? PKX_LIFT : PKX_NONE;
}
static inline int pkx_turn_tick(struct pkx_turn *s,uint64_t now,uint64_t mark,
                                 uint64_t frame,int contact,int healthy)
{
    if (s->stop || s->turns>=PKX_TURNS) return PKX_NONE;
    if (contact || !healthy) return pkx_cancel_turn(s,1);
    if (now<s->last || (s->last && s->state!=PKX_APP_WAIT &&
        now-s->last>80000)) return pkx_cancel_turn(s,2);
    if (now<217000000) return PKX_NONE;
    if (now>=285000000 || mark<175000000 || mark>212000000 || now<mark)
        return pkx_cancel_turn(s,3);
    s->last=now;
    uint64_t stamp=frame>>2;
    int valid=stamp>=216000000 && stamp<=now && now-stamp<=170000;
    int home=valid && (frame&3)==1,away=valid && (frame&3)==2;
    if (s->state==PKX_APP_WAIT) {
        if (!home) { s->returned=0; return PKX_NONE; }
        if (!s->returned) s->returned=stamp;
        if (stamp<s->returned || stamp-s->returned<(s->turns?PKX_SETTLE_US:420000u)) return PKX_NONE;
        s->state=PKX_APP_TAP;
        s->start=now;
#ifdef PKX_CUT_EARLY
        s->due=now+36000;
#else
        s->due=now+56000;
#endif
#ifdef PKX_FIRST_PAGE
        unsigned slot=pkx_first_slot(s->turns);
        s->x=pkx_first_x2(slot)*3u*65535u/(2u*1216u);
        s->y=pkx_first_y2(slot)*3u*65535u/(2u*2640u);
#else
        s->x=25081; /* center of the confirmed Settings tile at 155,630 pt */
        s->y=46918;
#endif
        return PKX_PRESS;
    }
    if (s->state==PKX_APP_TAP) {
        if (now<s->due) return PKX_NONE;
        s->state=PKX_APP_OPEN;
        s->start=now;
        s->opened=0;
        s->returned=0;
#ifdef PKX_FIXED_CUT
        s->released=now;
#endif
        s->taps++;
        return PKX_LIFT;
    }
#ifdef PKX_FIXED_CUT
    /* A cold app may present *after* the user's Home gesture has begun.
     * Keep the visual timeline distinct from the input timeline. */
    if (!s->opened && s->released && away && stamp>s->released) {
        s->opened=stamp;
#ifdef PKX_CHAIN
        if (s->taps && s->taps<=PKX_TURNS) {
            s->moved|=1u<<(s->taps-1);
            if (s->state==PKX_APP_OPEN) s->early_motion|=1u<<(s->taps-1);
        }
#endif
        unsigned us=(unsigned)(stamp-s->released);
        if (s->taps==1) s->first=us;
        if (us>s->maxfirst) s->maxfirst=us;
        if (s->taps>1) {
            s->warm+=us;
            if (us>s->latest) s->latest=us;
            if (us>=250000) ++s->slow;
        }
    }
    if (s->state==PKX_APP_OPEN) {
        /* Cold grid first, then an even shorter warm pass. Each verified
         * tap permits exactly one bottom-edge gesture, never an app tap. */
#ifdef PKX_CHAIN
        const unsigned delay=s->taps<=PKX_FIRST_COUNT?148000u:96000u;
#else
        const unsigned delay=s->taps<=PKX_FIRST_COUNT?112000u:72000u;
#endif
#else
    if (s->state==PKX_APP_OPEN) {
        if (now-s->start>=5300000) return pkx_cancel_turn(s,4);
#ifdef PKX_STUDIO
        /* First launch only. For a stationary app we can observe the same
         * unchanged departure fence after the frame timer goes idle. Never
         * use this exception to issue a tap or validate a return to Home. */
        if (s->taps==1 && s->stationary && s->stationary==frame && stamp<=now &&
            (frame&3)==2 && now-stamp<=2400000 && stamp>s->start) away=1;
#endif
        if (!away || stamp<=s->start) return PKX_NONE;
        if (!s->opened) {
            s->opened=stamp;
            unsigned us=(unsigned)(stamp-s->start);
            if (s->taps==1) s->first=us;
            if (us>s->maxfirst) s->maxfirst=us;
#ifdef PKX_STUDIO
            if (s->taps>1) {
                s->warm+=us;
                if (us>s->latest) s->latest=us;
                if (us>=250000) ++s->slow;
            }
#endif
        }
        /* A quiet app can stop producing frames. Do not wait for a fresh
         * sample seconds later, or accept stale input as proof of a launch. */
#ifdef PKX_CUT_EARLY
        /* Never wait for the app to finish opening, even on its cold launch.
         * A departure frame is still required after releasing each tap. */
        const unsigned delay=32000u;
#else
        unsigned delay=s->taps<=4?210000u:(s->taps<=8?155000u:(s->taps<=16?92000u:45000u));
#ifdef PKX_STUDIO
        if (s->taps==1) {
            s->stationary=frame;
#ifdef PKX_FIRST_PAGE
            delay=500000;
#else
            delay=2250000;
#endif
        }
#endif
#endif
#endif
        if (now-s->start<delay) return PKX_NONE;
#ifdef PKX_CUT_EARLY
        if (!s->taps || s->taps>PKX_TURNS) return pkx_cancel_turn(s,4);
        s->cut[s->taps-1]=(unsigned)(now-s->start);
#endif
#ifdef PKX_STUDIO
        if (s->taps>1 && now-s->start<=160000) s->early++;
        if (s->taps>1 && now-s->start>=300000) s->late++;
#endif
        if (now-s->start>=delay+80000) s->waited++;
        s->state=PKX_APP_UP;
        s->start=now;
        s->due=now+8000;
        s->x=32768;
        s->y=65207;
        return PKX_PRESS;
    }
    if (s->state==PKX_APP_UP) {
        if (now<s->due) return PKX_NONE;
        uint64_t t=now-s->start;
#ifdef PKX_CUT_EARLY
        const unsigned duration=PKX_FLICK_US;
#else
        const unsigned duration=168000;
#endif
        if (t>duration) t=duration;
        s->y=65207u-(unsigned)(34300ull*t/duration);
        s->due=now+8000;
        if (t<duration) return PKX_DRAG;
        ++s->swipes;
        s->state=PKX_APP_RETURN;
        s->start=now;
        return PKX_LIFT;
    }
    if (now-s->start>4800000) return pkx_cancel_turn(s,5);
#ifdef PKX_CHAIN
    /* Home may cancel a pending zoom before it draws. Never count that
     * as visible motion. A pre-gesture frame or a brief Home flash cannot
     * authorize the next tap. Wait for another frame in APP_WAIT too. */
    if (!home || stamp<=s->opened || stamp<s->start+88000u) {
        s->returned=0;
        return PKX_NONE;
    }
    if (!s->returned) s->returned=stamp;
    if (stamp<s->returned || stamp-s->returned<32000u) return PKX_NONE;
#elif defined(PKX_FIXED_CUT)
    if (!s->opened || stamp<=s->opened) return PKX_NONE;
#endif
    if (home && stamp>s->start) {
        ++s->turns;
        unsigned us=(unsigned)(stamp-s->start);
        if (us>s->maxback) s->maxback=us;
        s->back+=us;
        s->state=PKX_APP_WAIT;
        s->returned=stamp;
    }
    return PKX_NONE;
}
