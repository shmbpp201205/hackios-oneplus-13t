/* Exercise the production helper with queue creation and QoS failures. */
#include <assert.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
typedef void *dispatch_queue_t;
typedef void *dispatch_queue_attr_t;
#define DISPATCH_QUEUE_SERIAL NULL
#define QOS_CLASS_USER_INTERACTIVE 33
static const char *program;
static unsigned attributes, elevated, ordinary, threads;
static int failure;
static const char *getprogname(void) { return program; }
static dispatch_queue_attr_t dispatch_queue_attr_make_with_qos_class(
    dispatch_queue_attr_t attr, unsigned qos, int priority)
{
    assert(attr == DISPATCH_QUEUE_SERIAL);
    assert(qos == QOS_CLASS_USER_INTERACTIVE && priority == 0);
    ++attributes;
    return failure == 1 ? NULL : (void *)1;
}
static dispatch_queue_t dispatch_queue_create(const char *label, dispatch_queue_attr_t attr)
{
    assert(!strcmp(label, "annibale.metal.handlers"));
    if (attr) {
        ++elevated;
        return failure == 2 ? NULL : (void *)2;
    }
    ++ordinary;
    return (void *)3;
}
static int pthread_set_qos_class_self_np(unsigned qos, int priority)
{
    assert(qos == QOS_CLASS_USER_INTERACTIVE && priority == 0);
    ++threads;
    return failure == 3 ? -1 : 0;
}
#include "pagani_qos.h"

int main(void)
{
    const char *names[] = {
        NULL, "", "backboardd", "SpringBoard", "Preferences", "CollectionsPoster",
        "WidgetRenderer_Default", "backboardd-helper", "springboard", "SomeApp"
    };
    unsigned checked = 0;
    for (unsigned i = 0; i < sizeof(names) / sizeof(names[0]); ++i) {
        for (failure = 0; failure <= 3; ++failure) {
            program = names[i];
            attributes = elevated = ordinary = threads = 0;
            bool ui = i == 2 || i == 3;
            assert(pkx_ui_compositor() == ui);
            dispatch_queue_t queue = pkx_ui_serial("annibale.metal.handlers");
            pkx_ui_completion_qos();
            assert(attributes == (unsigned)ui && threads == (unsigned)ui);
            assert(elevated == (unsigned)(ui && failure != 1));
            bool boosted = ui && failure != 1 && failure != 2;
            assert(queue == (boosted ? (void *)2 : (void *)3));
            assert(ordinary == (unsigned)!boosted);
            ++checked;
        }
    }
    printf("qos: %u process and failure combinations passed\n", checked);
    return 0;
}
