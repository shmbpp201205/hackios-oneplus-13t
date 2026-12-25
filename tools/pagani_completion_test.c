#include <assert.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <sched.h>
struct rw_completion {
    struct rw_completion *next;
    unsigned commit;
    uint64_t fence;
};
#include "pagani_completion.h"
static struct rw_completion *first,**tail=&first;
static pthread_mutex_t lock=PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t more=PTHREAD_COND_INITIALIZER;
enum { PRODUCERS=4, PER_THREAD=32000 };
static unsigned committed;
static void *produce(void *arg)
{
    (void)arg;
    for (unsigned i=0;i<PER_THREAD;i++) {
        struct rw_completion *n=calloc(1,sizeof *n);
        assert(n);
        pthread_mutex_lock(&lock);
        n->commit=++committed;
        n->fence=(uint64_t)n->commit*1000003;
        *tail=n;
        tail=&n->next;
        pthread_cond_signal(&more);
        pthread_mutex_unlock(&lock);
    }
    return NULL;
}
int main(void)
{
    assert(!pkx_completion_take(&first,&tail) && tail==&first);
    pthread_t producers[PRODUCERS];
    for (unsigned i=0;i<PRODUCERS;i++) assert(!pthread_create(producers+i,NULL,produce,NULL));
    unsigned done=0;
    while (done<PER_THREAD*PRODUCERS) {
        pthread_mutex_lock(&lock);
        while (!first) pthread_cond_wait(&more,&lock);
        struct rw_completion *q=pkx_completion_take(&first,&tail);
        assert(tail==&first && !first);
        pthread_mutex_unlock(&lock);
        while (q) {
            struct rw_completion *next=q->next;
            assert(q->commit==++done && q->fence==(uint64_t)done*1000003);
            if (!(done%83)) sched_yield();
            free(q);
            q=next;
        }
    }
    for (unsigned i=0;i<PRODUCERS;i++) assert(!pthread_join(producers[i],NULL));
    assert(!first && tail==&first && done==committed);
    printf("PASS %u FIFO completions and fence associations with concurrent submissions\n",done);
}
