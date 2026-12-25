/* Only the wait for a newer submission. The actual GPU fence still has
 * to pass the normal completion and cache synchronization checks. */
static inline unsigned pkx_poll_us(uint64_t elapsed_us, unsigned polls, unsigned budget_us)
{
    if (elapsed_us >= budget_us || polls >= (budget_us + 199u)/200u) return 0;
    unsigned left = budget_us - (unsigned)elapsed_us;
    return left < 200u ? left : 200u;
}
