/* One shared parent feeds UFS VCCQ and both radio RFA2 inputs on PKX110.
 * Only accept already-regulated, stable samples within the shared range. */
#ifndef PAGANI_WIRELESS_GUARD_H
#define PAGANI_WIRELESS_GUARD_H
static inline int pagani_s7i_ready(unsigned before,unsigned now,unsigned status,
                                   unsigned enable,unsigned mode)
{
    return before==now && now>=1312 && now<=1340 && status!=255 &&
        (status&0x80u) && enable==0x80 && mode==7;
}
#endif
