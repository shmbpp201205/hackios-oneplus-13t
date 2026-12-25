#include <assert.h>
#include <stdio.h>
#include <pthread.h>
#include "pagani_scope.h"
static struct pkx_scope s;
static void *writer(void *unused)
{
    (void)unused;
    for (unsigned i=0;i<10000;++i)
        pkx_scope_add(&s,1,270440000,270440000+i);
    return NULL;
}
int main(void)
{
    assert(pkx_scope_bin(269999999)==-1 && pkx_scope_bin(270000000)==0);
    assert(pkx_scope_bin(270449999)==0 && pkx_scope_bin(270450000)==1);
    assert(pkx_scope_bin(271499999)==1 && pkx_scope_bin(271500000)==2);
    assert(pkx_scope_bin(282999999)==2 && pkx_scope_bin(283000000)==-1);
    pkx_scope_add(&s,1,270450000,270445000);
    pkx_scope_add(&s,1,270450000,300000001);
    pkx_scope_add(&s,7,270450000,270455000);
    pkx_scope_add(&s,0,270440000,270480000);
    pkx_scope_add(&s,2,280000000,280023456);
    assert(pkx_scope_get(&s,0,0).total==40000);
    assert(pkx_scope_get(&s,2,2).peak==23456);
    assert(!pkx_scope_get(&s,1,1).count && !pkx_scope_get(&s,3,2).count);
    pthread_t th[4];
    for (unsigned i=0;i<4;i++) assert(!pthread_create(th+i,NULL,writer,NULL));
    for (unsigned i=0;i<4;i++) assert(!pthread_join(th[i],NULL));
    struct pkx_scope_stat t=pkx_scope_get(&s,0,1);
    assert(t.count==40000 && t.peak==9999 && t.total==199980000);
    puts("PASS per-call Metal timing, gesture windows, overlap and concurrent completion");
}
