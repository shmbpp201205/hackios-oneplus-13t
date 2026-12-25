/* Disposable 24B119 Home screen only. Physical contact always cancels.
 * X is Games, A is unknown. Never tap the unidentified tile or the Dock. */
#pragma once
#include <stdint.h>
enum { PKX_FIRST_MARK=0x4e29, PKX_FIRST_COUNT=13 };
static inline unsigned pkx_first_slot(unsigned turn)
{
    return turn%PKX_FIRST_COUNT==12 ? 13 : turn%PKX_FIRST_COUNT;
}
/* Twice the intended point coordinate. The compositor has a width of
 * 1216 pixels at scale 3. Use the same centers for UIKit and the digitizer. */
static inline unsigned pkx_first_x2(unsigned i) { return 122u+189u*(i%4); }
static inline unsigned pkx_first_y2(unsigned i) { return 646u+203u*(i/4); }
static inline int pkx_first_permit(const char *kind,unsigned hits)
{
    return kind && hits==0x2fffu && !__builtin_memcmp(kind,"LFECDGHMIXJKAB",14);
}
