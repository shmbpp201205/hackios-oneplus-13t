#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
static unsigned pkx_layers,pkx_seen_offsets;
static bool keep(const char *s)
{
    #include "pagani_layer_log.inc"
    return true;
}
int main(void)
{
    const char *offsets[]={"ca t=2 r=5","ca t=12 r=3","ca t=59 r=3"};
    for (unsigned i=0;i<3;i++) {
        for (unsigned j=0;j<3;j++) {
            pkx_layers=pkx_seen_offsets=0;
            assert(!keep("ca t=20 r=3") && !keep("ca t=12") && !keep("ca "));
            assert(keep("metal CollectionsPoster hw=1") && keep("edge s=118"));
            assert(keep(offsets[i]));
            for (unsigned k=0;k<1024;k++) assert(!keep(offsets[i]));
            assert(pkx_layers==1 && pkx_seen_offsets==(1u<<i));
            assert(keep(offsets[j])==(i!=j));
            if (i!=j) {
                assert(pkx_layers==2 && pkx_seen_offsets==((1u<<i)|(1u<<j)));
                for (unsigned k=0;k<3;k++) assert(!keep(offsets[k]));
            }
            assert(keep("ca_error") && keep("error"));
        }
    }
    puts("PASS paired wallpaper layer offsets, duplicate launches and retained errors");
}
