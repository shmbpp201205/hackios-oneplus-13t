#include "pagani_wireless_guard.h"
#include <assert.h>
#include <stdio.h>
int main(void)
{
    for (unsigned mv=0;mv<=2000;mv++) {
        assert(pagani_s7i_ready(mv,mv,0x87,0x80,7)==(mv>=1312 && mv<=1340));
        assert(!pagani_s7i_ready(mv+1,mv,0x87,0x80,7));
        assert(!pagani_s7i_ready(mv,mv,0x07,0x80,7));
        assert(!pagani_s7i_ready(mv,mv,0x87,0,7));
        assert(!pagani_s7i_ready(mv,mv,0xff,0x80,7));
        assert(!pagani_s7i_ready(mv,mv,0x87,0x80,3));
    }
    assert(!pagani_s7i_ready(1256,1256,0x87,0x80,7));
    puts("PASS: preflight rejects measured 1256 mV, fluctuations, missing regulation, low power, disabled and invalid readings");
}
