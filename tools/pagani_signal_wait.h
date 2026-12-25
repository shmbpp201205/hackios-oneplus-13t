/* Included in AnnibaleGPU.cpp. The presenter retains the surface for the
 * entire swap. The submitter already holds gGPULock when it updates drawn. */
#pragma once
static unsigned pkx_draw_waiters;

static inline void pkx_draw_publish(MiniIOSurface *s, uint32_t fence)
{
    __atomic_store_n(&s->drawn, fence, __ATOMIC_RELEASE);
    if (pkx_draw_waiters) IOLockWakeup(gGPULock, (void *)&s->drawn, false);
}

bool pkx_wait_submission(MiniIOSurface *, uint32_t, uint64_t);
bool pkx_wait_submission(MiniIOSurface *s, uint32_t old, uint64_t deadline)
{
    if (!gGPULock || !IOLockTryLock(gGPULock)) return false;
    /* Recheck under the publishing lock. Sleep atomically drops that lock
     * after registering the wait. A wakeup is only a hint to the caller. */
    if (__atomic_load_n(&s->drawn, __ATOMIC_ACQUIRE)==old &&
        mach_absolute_time()<deadline) {
        ++pkx_draw_waiters;
        IOLockSleepDeadline(gGPULock, (void *)&s->drawn, deadline, THREAD_UNINT);
        --pkx_draw_waiters;
    }
    IOLockUnlock(gGPULock);
    return true;
}
