#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "pagani_target.h"
#include "pagani_turn.h"
static unsigned char frame[4864*2640];
#ifdef PKX_FIRST_PAGE
#define PKX_TEST_MARK PKX_FIRST_MARK
#else
#define PKX_TEST_MARK 0xb2d5
#endif
static void mark(unsigned pattern)
{
    for (unsigned k=0;k<16;k++) for (unsigned j=0;j<2;j++) {
        unsigned x=327+18*k+4*j-2,y=2077+4*j;
        memset(frame+4864*y+4*x,pattern&(1u<<k)?255:0,3);
    }
}
int main(void)
{
#ifdef PKX_FIRST_PAGE
    char ids[]="LFECDGHMIXJKAB";
    assert(pkx_first_permit(ids,0x2fff));
    for (unsigned i=0;i<14;i++) {
        assert(!pkx_first_permit(ids,0x2fff^(1u<<i)));
        ids[i]^=1;
        assert(!pkx_first_permit(ids,0x2fff));
        ids[i]^=1;
    }
    assert(!pkx_first_permit(NULL,0x2fff));
    mark(0xb2d5);
    assert(!pkx_target_marker(frame));
    memset(frame,0,sizeof frame);
#endif
    struct pkx_target t={0};
    unsigned long long now=213000000;
    assert(!pkx_target_frame(&t,frame,sizeof frame,now,1) && t.black==1 && !t.seeded);
    memset(frame,188,sizeof frame);
    for (unsigned i=0;i<160;i++) {
        unsigned x=182+(i%4)*284+((i/4)%5)*26-52;
        unsigned y=970+(i/80)*304+((i/20)%4)*34-51;
        if (i%4==0 || i%4==3) frame[4864*y+4*x+2]=12;
    }
    mark(0);
    assert(!pkx_target_frame(&t,frame,sizeof frame,now+1000,2) && t.seeded);
    now=220000000;
    for (unsigned k=0;k<16;k++) {
        mark(PKX_TEST_MARK^(1u<<k));
        assert(!(pkx_target_frame(&t,frame,sizeof frame,now+k,3+k)&3));
    }
    mark(PKX_TEST_MARK);
    assert((pkx_target_frame(&t,frame,sizeof frame,now+40,40)&3)==1);
    assert(!pkx_target_frame(&t,frame,sizeof frame-1,now+45,41));
#ifdef PKX_CUT_EARLY
    /* A missing marker or a single highlighted icon is insufficient. */
    mark(0);
    for (unsigned i=0;i<2;++i) {
        for (unsigned j=0;j<3;++j) {
            unsigned x=182+284*i+26*j-52,y=970-51;
            frame[4864*y+4*x+1]=120;
        }
        uint64_t f=pkx_target_frame(&t,frame,sizeof frame,now+1000+i,41+i);
        assert((f&3)==(i?2:0));
        assert(!pkx_target_frame(&t,frame,sizeof frame,now+1000+i,41+i));
    }
    mark(PKX_TEST_MARK);
    assert((pkx_target_frame(&t,frame,sizeof frame,now+2000,43)&3)==1);
    now+=3000;
#ifdef PKX_FIXED_CUT
    memset(frame,0,sizeof frame);
    assert(!(pkx_target_frame(&t,frame,sizeof frame,now,44)&3));
    for (unsigned i=0;i<5;++i) frame[4864*220+4*(52+i*54)+1]=150;
    assert((pkx_target_frame(&t,frame,sizeof frame,now+1,45)&3)==2);
    assert(t.black==2);
#endif
#endif
#ifdef PKX_NEAR_TILE
    mark(0);
    /* Touch highlighting and a single corrupted frame cannot start a swipe. */
    for (unsigned y=1794;y<1986;y++) memset(frame+4864*y+4*369,24,4*192);
    for (unsigned k=0;k<2;k++)
        assert(!(pkx_target_frame(&t,frame,sizeof frame,now+100+k,42+k)&3));
    for (unsigned y=1680;y<=2040;y++) memset(frame+4864*y+4*297,236,4*337);
    assert(!(pkx_target_frame(&t,frame,sizeof frame,now+500,44)&3));
    assert(!pkx_target_frame(&t,frame,sizeof frame,now+8500,44));
    assert(!(pkx_target_frame(&t,frame,sizeof frame,now+52000,45)&3));
    assert((pkx_target_frame(&t,frame,sizeof frame,now+61000,46)&3)==2);
    mark(0xb2d5);
    assert((pkx_target_frame(&t,frame,sizeof frame,now+62000,47)&3)==1);
    mark(0);
    assert(!(pkx_target_frame(&t,frame,sizeof frame,now+63000,48)&3));
    now+=70000;
#endif
    memset(frame,230,sizeof frame);
    assert((pkx_target_frame(&t,frame,sizeof frame,now+50,42)&3)==2);
    struct pkx_turn s={0};
    uint64_t when=179000000;
    unsigned pressed=0,lifts=0;
    for (uint64_t tick=225000000;tick<280000000 && s.turns<PKX_TURNS;tick+=4000) {
        int tag=s.state==PKX_APP_OPEN || s.state==PKX_APP_UP?2:1;
        int v=pkx_turn_tick(&s,tick,when,(tick<<2)|tag,0,1);
        if (v==PKX_PRESS) {
            assert(lifts==pressed);
#ifdef PKX_FIRST_PAGE
            if (!(pressed&1)) {
                unsigned i=pressed/2%13;
                unsigned slot=i<12?i:13;
                assert(tag==1 && pkx_first_slot(s.turns)==slot);
                assert(s.x*1216u/65535u/284u==slot%4);
                assert(s.y*2640u/65535u/304u==3+slot/4);
            }
#else
            if (!(pressed&1)) assert(s.x==25081 && s.y==46918 && tag==1);
#endif
            else assert(s.x==32768 && s.y==65207 && tag==2);
            pressed++;
        }
        if (v==PKX_LIFT) { ++lifts; assert(lifts==pressed); }
    }
    assert(!s.stop && s.turns==PKX_TURNS && s.swipes==PKX_TURNS && s.taps==PKX_TURNS);
    assert(pressed==2*PKX_TURNS && lifts==2*PKX_TURNS);
#ifdef PKX_CHAIN
    assert(s.moved==((1u<<PKX_TURNS)-1) && s.early_motion==s.moved);
    for (unsigned i=0;i<PKX_TURNS;i++) assert(s.cut[i]==(i<13?148000u:96000u));
    struct pkx_turn cold={.state=PKX_APP_RETURN,.start=225000000,.released=224740000,.taps=1,.swipes=1};
    for (uint64_t dt=0;dt<120000;dt+=4000)
        assert(!pkx_turn_tick(&cold,225000000+dt,when,((225000000+dt)<<2)|1,0,1));
    assert(!cold.turns && !cold.opened && !cold.moved);
    assert(!pkx_turn_tick(&cold,225120000,when,(225120000ull<<2)|1,0,1));
    assert(cold.turns==1 && !cold.moved && !cold.early_motion);
    assert(!pkx_turn_tick(&cold,225168000,when,(225120000ull<<2)|1,0,1));
    assert(!pkx_turn_tick(&cold,225180000,when,(225180000ull<<2)|2,0,1));
    assert(!pkx_turn_tick(&cold,225200000,when,(225200000ull<<2)|1,0,1));
    assert(pkx_turn_tick(&cold,225250000,when,(225250000ull<<2)|1,0,1)==PKX_PRESS);
    assert(pkx_turn_tick(&cold,225254000,when,0,1,1)==PKX_LIFT && cold.stop==1);
#elif defined(PKX_FIXED_CUT)
    for (unsigned i=0;i<PKX_TURNS;i++) assert(s.cut[i]==(i<13?112000u:72000u));
    /* The first response is late. Swipe anyway, but do not tap through it. */
    struct pkx_turn cold={.state=PKX_APP_OPEN,.start=225000000,.released=225000000,.taps=1};
    for (uint64_t dt=0;dt<=112000;dt+=4000)
        assert(pkx_turn_tick(&cold,225000000+dt,when,0,0,1)==(dt==112000?PKX_PRESS:PKX_NONE));
    assert(!cold.first && cold.cut[0]==112000);
    for (uint64_t dt=120000;dt<216000;dt+=8000)
        assert(pkx_turn_tick(&cold,225000000+dt,when,0,0,1)==PKX_DRAG);
    assert(pkx_turn_tick(&cold,225216000,when,0,0,1)==PKX_LIFT);
    for (uint64_t dt=220000;dt<400000;dt+=4000)
        assert(!pkx_turn_tick(&cold,225000000+dt,when,((225000000+dt)<<2)|1,0,1));
    assert(!cold.turns && !cold.opened && cold.swipes==1);
    assert(!pkx_turn_tick(&cold,225400000,when,(225380000ull<<2)|2,0,1));
    assert(cold.first==380000 && cold.turns==0);
    assert(!pkx_turn_tick(&cold,225420000,when,(225401000ull<<2)|1,0,1));
    assert(cold.turns==1 && cold.taps==1);
    assert(!pkx_turn_tick(&cold,225450000,when,(225449000ull<<2)|1,1,1) && cold.stop==1);
#else
#ifdef PKX_CUT_EARLY
    for (unsigned i=0;i<PKX_TURNS;i++) assert(s.cut[i]==32000);
    struct pkx_turn paused={.state=PKX_APP_OPEN,.start=225000000,.taps=1};
    assert(!pkx_turn_tick(&paused,225040000,when,(224999000ull<<2)|2,0,1));
    assert(!pkx_turn_tick(&paused,225060000,when,(225050000ull<<2)|1,0,1));
    assert(pkx_turn_tick(&paused,225068000,when,(225065000ull<<2)|2,0,1)==PKX_PRESS);
    assert(paused.cut[0]==68000 && paused.y==65207);
    for (uint64_t i=8000;i<104000;i+=8000)
        assert(pkx_turn_tick(&paused,225068000+i,when,0,0,1)==PKX_DRAG);
    assert(pkx_turn_tick(&paused,225172000,when,0,0,1)==PKX_LIFT);
    assert(paused.swipes==1 && !paused.turns && paused.y==30907);
    assert(pkx_turn_tick(&paused,225180000,when,(225174000ull<<2)|2,0,1)==PKX_NONE);
    assert(paused.turns==0);
#endif
    /* One frame on a cold launch 876 ms after releasing the first tap. */
    struct pkx_turn cold={.state=PKX_APP_OPEN,.start=225000000,.taps=1};
    for (uint64_t tick=225000000;tick<225876000;tick+=4000)
        assert(pkx_turn_tick(&cold,tick,when,0,0,1)==PKX_NONE);
    uint64_t received=225876000;
#if defined(PKX_STUDIO) && !defined(PKX_FIRST_PAGE)
    for (;received<227250000;received+=4000)
        assert(pkx_turn_tick(&cold,received,when,(225876000ull<<2)|2,0,1)==PKX_NONE);
#endif
    assert(pkx_turn_tick(&cold,received,when,(225876000ull<<2)|2,0,1)==PKX_PRESS);
#if defined(PKX_STUDIO) && !defined(PKX_FIRST_PAGE)
    assert(cold.first==876000 && !cold.waited && cold.y==65207);
#else
    assert(cold.first==876000 && cold.waited==1 && cold.y==65207);
#endif
    assert(pkx_turn_tick(&cold,received+4000,when,0,1,1)==PKX_LIFT && cold.stop==1);
#endif
    for (unsigned i=0;i<6;i++) {
        struct pkx_turn q={0};
        for (uint64_t tick=225000000;tick<235000000;tick+=4000) {
            uint64_t frame_time=(i==1?tick-200000:tick);
            int e=pkx_turn_tick(&q,tick,i?when:0,(frame_time<<2)|(i==2?2:1),
                            i==3 && tick>=225430000,i!=4);
            if (i<3 || i==4) assert(e==PKX_NONE);
        }
        if (i==3) assert(q.stop==1 && !q.taps);
#ifdef PKX_CHAIN
        if (i==5) assert(q.taps>5 && q.swipes>=q.turns && !q.moved);
#elif defined(PKX_FIXED_CUT)
        if (i==5) assert(q.stop==5 && q.taps==1 && q.swipes==1 && !q.turns);
#else
        if (i==5) assert(q.stop==4 && q.taps==1 && !q.swipes);
#endif
    }
    printf("PASS Home-only target, %u interrupted opens, no retry after missing visual return or contact\n",PKX_TURNS);
}
