#include <assert.h>
#include <stdio.h>
#include "pagani_static_icon.h"
int main(void)
{
    uint8_t pixels[4096];
    memset(pixels,255,sizeof pixels);
    struct pkx_color_stats one=pkx_icon_stats(pixels);
    assert(one.pixels==676 && one.pale==15 && one.spread==0);
    assert(!pkx_icon_kind(NULL) && !pkx_icon_kind("com.apple.mobiletimer"));
    assert(pkx_icon_kind("com.apple.games")==PKX_GAMES && !pkx_icon_kind("com.apple.games.test"));
    assert(!pkx_icon_damaged(PKX_NO_ART,one));
    assert(!pkx_icon_reference(PKX_SETTINGS,one));
    assert(!pkx_icon_damaged(PKX_MAIL,one));
    assert(pkx_icon_damaged(PKX_MAIL,(struct pkx_color_stats){676,141,200,253,255,8}));
    assert(!pkx_icon_damaged(PKX_MAIL,(struct pkx_color_stats){676,141,200,253,255,6}));
    const struct pkx_color_stats pale[]={{676,251,251,251,101,15},{676,251,249,250,75,15},
          {676,254,248,235,53,8},{676,242,247,219,255,9},{676,164,215,255,255,10}};
    const struct pkx_color_stats art[]={{676,177,177,180,152,4},{676,247,207,215,214,12},
          {676,254,111,110,234,2},{676,143,127,111,255,0},{676,132,198,255,255,4}};
    for (unsigned i=1;i<PKX_ART_END;i++) {
        assert(pkx_icon_damaged(i,pale[i-1]) && !pkx_icon_damaged(i,art[i-1]));
        assert(pkx_icon_reference(i,art[i-1]) && !pkx_icon_reference(i,pale[i-1]));
        for (unsigned k=0;k<4096;k+=4) pixels[k+3]=0;
        assert(!pkx_icon_damaged(i,pkx_icon_stats(pixels)));
        assert(!pkx_icon_reference(i,pkx_icon_stats(NULL)));
    }
    puts("PASS default stock artwork identity, faded source, rejected blank, partial and healthy icon inputs");
}
