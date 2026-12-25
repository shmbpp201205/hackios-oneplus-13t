#include <assert.h>
#include <stdio.h>
struct air_varying { const char *name; unsigned slot,components; };
#include "pagani_varying.h"
int main(void)
{
    struct air_varying v[32]={{"TEXCOORD0",32,2},{"COLOR0",33,4},{"TEXCOORD4",34,2}};
    struct air_varying f[32]={{"user(COLOR0)",32,4},{"user(TEXCOORD4)",33,2}};
    unsigned char m[32]={0};
    assert(pkx_varying_map(v,3,f,2,32,m)==2 && m[0]==1 && m[1]==2);
    f[1].name="TEXCOORD0";
    assert(pkx_varying_map(v,3,f,2,32,m)==2 && m[0]==1 && m[1]==0);
    f[1].name="unknown";
    assert(pkx_varying_map(v,3,f,2,32,m)==2 && m[0]==1 && m[1]==3);
    f[1].name="COLOR0";
    assert(pkx_varying_map(v,3,f,2,32,m)<0);
    f[1].name="user(TEXCOORD0)";
    f[1].slot=31;
    assert(pkx_varying_map(v,3,f,2,32,m)<0);
    assert(pkx_varying_map(v,33,f,2,32,m)<0);
    assert(pkx_varying_map(v,3,f,2,33,m)<0);
    assert(!pkx_semantic_equal(NULL,NULL) && !pkx_semantic_equal("",""));
    assert(!pkx_semantic_equal("TEXCOORD0","TEXCOORD01"));
    char names[32][18];
    for (unsigned j=0;j<32;j++) {
        snprintf(names[j],sizeof names[j],"COLOR%u",j);
        v[j]=(struct air_varying){names[j],32+j,4};
    }
    for (unsigned k=0;k<32;k++) for (unsigned n=1;n<=32;n++) {
        for (unsigned j=0;j<n;j++)
            f[j]=(struct air_varying){names[(j+k)%32],32+j,4};
        assert(pkx_varying_map(v,32,f,n,32,m)==(int)(k?n:0));
        for (unsigned j=0;j<n;j++) assert(m[j]==(j+k)%32);
    }
    puts("PASS AIR semantic linking, 1024 sparse and rotated tables, collisions, bounds and invalid metadata");
}
