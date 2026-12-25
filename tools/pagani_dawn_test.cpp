#include <cassert>
#include <cstdint>
#include "pagani_frame_timing.h"
#include "pagani_dawn.h"

int main()
{
    static uint8_t p[2640][4864]={};
    pkx_dawn m={};
    pkx_dawn_observe(&m,47999999,*p);
    pkx_dawn_observe(&m,48000000,nullptr);
    assert(!m.n);
    pkx_dawn_observe(&m,48000000,*p);
    pkx_dawn_observe(&m,48030000,*p);
    assert(m.n==1 && m.seen==1 && m.dark==1 && !m.color && !m.first_ms);
    for (unsigned y=0;y<2640;y++) for (unsigned x=0;x<1216;x++) {
        p[y][4*x+1]=y%144+60;
        p[y][4*x+2]=120;
    }
    pkx_dawn_observe(&m,48111100,*p);
    pkx_dawn_observe(&m,62123100,*p);
    pkx_dawn_observe(&m,95999999,*p);
    pkx_dawn_observe(&m,96049999,*p);
    assert(m.n==4 && m.color==((1ULL<<47)|(1ULL<<14)|1));
    assert(m.first_ms==48111 && m.last_ms==95999 && m.dark==1 && m.seen==m.color);
}
