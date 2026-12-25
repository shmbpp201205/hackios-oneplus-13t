/* Only the single Metal completion thread removes work. Detach under
 * rw_completion_lock, before processing any fences or invoking callbacks.
 * Producers own the original empty queue again as soon as the lock drops. */
#pragma once
static inline struct rw_completion *
pkx_completion_take(struct rw_completion **head,struct rw_completion ***tail)
{
    struct rw_completion *pending=*head;
    *head=NULL;
    *tail=head;
    return pending;
}
