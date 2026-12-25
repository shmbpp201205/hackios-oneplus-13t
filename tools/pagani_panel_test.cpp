#include "pagani_panel.h"
#include <cassert>
#include <cstdio>
#include <initializer_list>
int main()
{
    pkx_scan a={111000,UINT32_MAX-12,UINT32_MAX-1,65531};
    pkx_scan b={511000,35,46,43};
    auto d=pkx_elapsed(a,b);
    assert(d.ticks==48 && d.transfers==48 && d.te==48);
    assert(pkx_120_probe(d,330,221,40,true,true));
    assert(!pkx_120_probe(d,330,221,40,true,false));
    assert(!pkx_120_probe(d,330,221,40,false,true));
    assert(!pkx_120_probe(d,330,330,0,true,true));
    assert(!pkx_120_probe(d,330,0,0,true,true));
    for (auto n:{0u,24u,36u,60u,UINT32_MAX}) {
        assert(!pkx_120_probe({400000,n,48,48},330,221,40,true,true));
        assert(!pkx_120_probe({400000,48,n,48},330,221,40,true,true));
        assert(!pkx_120_probe({400000,48,48,n},330,221,40,true,true));
    }
    assert(!pkx_120_rate(0,0) && !pkx_120_rate(60000,7));
    assert(!pkx_120_rate(pkx_elapsed(b,a).us,48));
    assert(pkx_120_rate(300000000,36000));
    assert(pkx_line_wrap(5386,2641) && !pkx_line_wrap(5280,5279) && !pkx_line_wrap(0xffff,0));
    assert(pkx_line_wrap(5387,2640) && !pkx_line_wrap(5387,2639));
    assert(!pkx_line_wrap(2530,70) && !pkx_line_wrap(5386,0));
    assert(pkx_120_command({400100,48,48,0},338,233,46,48,true,true));
    assert(!pkx_120_command({400100,48,48,0},338,233,46,24,true,true));
    assert(!pkx_120_command({400100,48,48,24},338,233,46,48,true,true));
    assert(!pkx_120_command({400100,48,48,0},338,233,24,48,true,true));
    assert(!pkx_120_command({400100,48,48,0},338,233,46,48,false,true));
    assert(pkx_120_confirmed({801001,95,95,0},2,700,495,95,97,true,true));
    assert(pkx_120_confirmed({1202000,144,144,0},2,1060,760,144,145,true,true));
    assert(!pkx_120_confirmed({1202000,144,144,0},1,1060,760,144,145,true,true));
    assert(!pkx_120_confirmed({1202000,144,120,0},2,1060,760,144,145,true,true));
    assert(!pkx_120_confirmed({1202000,144,144,0},2,1060,760,144,130,true,true));
    assert(!pkx_120_confirmed({1202000,144,144,0},2,1060,760,134,145,true,true));
    assert(!pkx_120_confirmed({1202000,144,144,0},2,1060,760,144,145,true,false));
    puts("PASS external TE, frame and transfer counts, 16/32-bit wrap, stalls and 60/90 Hz rejection");
}
