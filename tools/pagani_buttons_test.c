#include <stdint.h>
#include <stdio.h>
#include <assert.h>
#include "input.h"
static unsigned held, events;
static void hakios_touch_post(unsigned type,unsigned id,unsigned x,unsigned y)
{
    assert(id>=1 && id<=4 && x==0 && y==0);
    assert(type==HAKIOS_BUTTON_DOWN || type==HAKIOS_BUTTON_UP);
    unsigned bit=1u<<id;
    assert((type==HAKIOS_BUTTON_UP)==!!(held&bit));
    held^=bit;
    ++events;
}
#include "pagani_buttons.h"
static uint64_t ms;
static void feed(struct pkx_buttons *b,unsigned mask,unsigned valid,unsigned n)
{
    for (unsigned i=0;i<n;++i,ms+=8)
        pkx_key_sample(b,valid,((mask&2)?128:0)|((mask&4)?64:0),
                       !(mask&8),!(mask&16),ms);
}
int main(void)
{
    for (unsigned keys=0;keys<=30;keys+=2) {
        struct pkx_buttons b={0};
        unsigned start=events;
        feed(&b,keys,30,20);
        assert(events==start);
        feed(&b,0,30,20);
        assert(b.armed==30 && !held);
        for (int i=0;i<10;i++) {
            feed(&b,keys,30,1); feed(&b,0,30,1);
        }
        assert(events==start);
        feed(&b,keys,30,20);
        assert(held==keys);
        feed(&b,keys,30,125);
        assert(events-start==(unsigned)__builtin_popcount(keys));
        feed(&b,keys,24,1);
        assert(held==(keys&24));
        feed(&b,keys,30,20);
        assert(held==(keys&24));
        feed(&b,keys,0,1);
        feed(&b,keys,30,60);
        assert(!held);
        feed(&b,0,30,20);
        feed(&b,keys,30,20);
        assert(held==keys);
        feed(&b,0,30,10);
        assert(!held && events-start==4u*__builtin_popcount(keys));
    }
    printf("PASS 16 combinations, %u transitions, startup hold, bounce, hold, loss and re-arm\n",events);
}
