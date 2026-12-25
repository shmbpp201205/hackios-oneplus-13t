#include <cassert>
#include <cstdint>
#include <cstdio>
#include "pagani_peak.h"
int main()
{
    pkx_peak z={};
    pkx_pacing p={};
    pkx_sample_peak(&z,&p,2,10000,1,100,0,0,10,11,8);
    assert(!z.elapsed);
    pkx_sample_peak(&z,&p,120,50000,1,40100,0,2,4100,300,900);
    assert(z.elapsed==40000 && z.queue==900 && z.gpu==4100 && z.window==120);
    pkx_sample_peak(&z,&p,2,52000,1,51200,0,0,22,16,5);
    pkx_sample_peak(&z,&p,3,121000,1,57000,61000,0,24,12,2);
    assert(z.copy==300 && z.setup==2 && z.elapsed==40000);
    pkx_sample_peak(&z,&p,2,210000,200000,202000,61000,0,49,11,10);
    pkx_sample_peak(&z,&p,1,289000,200000,286000,61000,3,18000,350,2100);
    assert(z.elapsed==79000 && z.queue==2100 && z.gpu==18000 && z.window==1);
    puts("PASS peak interval, first frame and release exclusion, independent phase attribution");
}
