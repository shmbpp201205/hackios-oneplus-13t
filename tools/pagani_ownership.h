/* Internal AIR ownership of a copy kept for a Metal no-copy buffer. Run
 * under the AIR lock, never on the caller's pages. Once exposed or aliased
 * this BO cannot become exclusive again, even after the alias is gone. */
#pragma once
#include <stdbool.h>
enum pkx_owner { PKX_UNKNOWN, PKX_UNUSED, PKX_SOLE, PKX_SHARED };
static inline void pkx_owner_observe(unsigned char *state,bool created)
{
    *state=created && *state==PKX_UNKNOWN ? PKX_UNUSED : PKX_SHARED;
}
static inline void pkx_owner_attach(unsigned char *state)
{
    *state=*state==PKX_UNUSED ? PKX_SOLE : PKX_SHARED;
}
static inline bool pkx_owner_sole(unsigned char state,bool backing,bool readable)
{
    return state==PKX_SOLE && backing && readable;
}
