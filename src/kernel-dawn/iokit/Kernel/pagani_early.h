/* Require a different surface and a strictly newer submission, without
 * guessing across a fence wrap. Completion is still checked by the presenter. */
static inline int pkx_newer_slot(uint32_t sid, uint32_t last, uint32_t next,
                                 uint32_t previous, uint32_t submitted)
{
    return sid && last && next && previous && sid!=next &&
        submitted>previous && submitted>last;
}
