/* Called only when the driver creates a private queue or starts its completion
 * worker. Application-selected completion queues retain their own QoS. */
#pragma once
#include <stdbool.h>
#include <stdlib.h>
#include <string.h>

static inline bool
pkx_ui_compositor(void)
{
    const char *name = getprogname();
    return name && (!strcmp(name, "backboardd") || !strcmp(name, "SpringBoard"));
}

static dispatch_queue_t
pkx_ui_serial(const char *label)
{
    if (pkx_ui_compositor()) {
        dispatch_queue_attr_t attr = dispatch_queue_attr_make_with_qos_class(
            DISPATCH_QUEUE_SERIAL, QOS_CLASS_USER_INTERACTIVE, 0);
        if (attr) {
            dispatch_queue_t queue = dispatch_queue_create(label, attr);
            if (queue) return queue;
        }
    }
    /* Keep the original queue construction if the optional QoS path fails. */
    return dispatch_queue_create(label, DISPATCH_QUEUE_SERIAL);
}

static void
pkx_ui_completion_qos(void)
{
    if (pkx_ui_compositor())
        (void)pthread_set_qos_class_self_np(QOS_CLASS_USER_INTERACTIVE, 0);
}
