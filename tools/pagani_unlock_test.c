#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "pagani_unlock.h"
static uint8_t pixels[4864*2640];
static struct pkx_unlock empty(void)
{
    struct pkx_unlock s;
    memset(&s,0,sizeof(s));
    return s;
}
static void marker(uint32_t code)
{
    memset(pixels,100,sizeof(pixels));
    for (unsigned i=0;i<32;i++) for (unsigned j=0;j<2;j++) {
        uint8_t *p=pixels+4864u*(213+6*j)+4u*(38+6*i);
        memset(p,code&(1u<<i) ? 255 : 0,3);
    }
}
static struct pkx_unlock run(unsigned home,unsigned cancelled)
{
    struct pkx_unlock s=empty();
    uint64_t down=81000000,up=down+270000;
    pkx_unlock_sample(&s,80000000,0,0,0,0,1,1,1);
    pkx_unlock_sample(&s,down,down,0,1,0,1,1,1);
    assert(!s.frames && !s.n); /* Old output after input is not a new frame. */
    for (unsigned i=1;i<=40;i++) {
        uint64_t now=down+5000+(i-1)*8300;
        unsigned mode=home && i>=36 ? 2 : 0;
        pkx_unlock_sample(&s,now,down,now>=up?up:0,now>=up?31:10,
                          cancelled && i==20,i+1,mode,1);
    }
    return s;
}
int main(void)
{
    marker(PKX_UNLOCK_LOCK);
    assert(pkx_unlock_marker(pixels,sizeof(pixels))==1);
    assert(!pkx_unlock_marker(NULL,sizeof(pixels)));
    assert(!pkx_unlock_marker(pixels,sizeof(pixels)-1));
    marker(PKX_UNLOCK_HOME);
    assert(pkx_unlock_marker(pixels,sizeof(pixels))==2);
    pixels[4864*219+4*38]=100;
    assert(!pkx_unlock_marker(pixels,sizeof(pixels)));
    marker(PKX_UNLOCK_HOME^1);
    assert(!pkx_unlock_marker(pixels,sizeof(pixels)));
    struct pkx_unlock s=run(1,0);
    assert(s.complete && !s.stop && s.frames==39 && s.n==38 &&
           s.delay==5000 && s.peak==8300 && pkx_unlock_p95(&s)==9000);
    struct pkx_unlock stationary=s;
    pkx_unlock_sample(&s,82000000,81000000,81270000,31,1,99,0,1);
    assert(!memcmp(&s,&stationary,sizeof(s))); /* Later use is another scenario. */
    s=run(0,0);
    assert(!s.complete && !s.stop);
    pkx_unlock_sample(&s,87000000,81000000,81270000,31,0,42,0,1);
    assert(!s.complete && s.stop==4);
    s=run(1,1);
    assert(s.stop==5 && !s.complete);
    for (unsigned mode=0;mode<=2;mode+=2) {
        struct pkx_unlock wrong=empty();
        pkx_unlock_sample(&wrong,80000000,0,0,0,0,1,mode,1);
        pkx_unlock_sample(&wrong,81000000,81000000,0,1,0,2,mode,1);
        assert(wrong.stop==1 && !wrong.complete);
    }
    struct pkx_unlock reversed=empty();
    pkx_unlock_sample(&reversed,80000000,0,0,0,0,1,1,1);
    pkx_unlock_sample(&reversed,79999999,0,0,0,0,2,1,1);
    assert(reversed.stop==2);
    struct pkx_unlock untrusted=empty();
    pkx_unlock_sample(&untrusted,80000000,0,0,0,0,1,1,1);
    pkx_unlock_sample(&untrusted,81000000,81000000,0,1,0,2,2,0);
    assert(untrusted.stop==6);
    struct pkx_unlock duplicate=empty();
    pkx_unlock_sample(&duplicate,80000000,0,0,0,0,1,1,1);
    pkx_unlock_sample(&duplicate,81005000,81000000,0,1,0,2,0,1);
    pkx_unlock_sample(&duplicate,81015000,81000000,0,1,0,2,0,1);
    assert(duplicate.frames==1 && !duplicate.n);
    pkx_unlock_sample(&duplicate,81025000,81000000,0,1,0,2,2,1);
    assert(duplicate.stop==6);
    puts("PASS first auto unlock needs rendered lock, real input times and stable rendered Home");
}
