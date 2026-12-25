#pragma once
/* Only from a one-shot entry. A normal reset must boot Android. */
struct pkx_choice { unsigned released, pressed; };
static inline int pkx_choose(struct pkx_choice *s, uint32_t cfg, uint32_t input)
{
    if ((cfg & 0x23c) || input == UINT32_MAX) return -1;
    if (input & 1) {
        if (s->released < 5) ++s->released;
        s->pressed=0;
    } else if (s->released < 5) s->released=0;
    else if (++s->pressed == 40) return 1;
    return 0;
}
static inline int pkx_cdb(int ready, unsigned lun, const uint8_t *cmd, unsigned n, uint64_t bytes)
{
    if (!ready || lun || n!=10 || cmd[0]!=0x2a || cmd[1] || cmd[6] || cmd[9]) return 0;
    uint64_t first=((uint64_t)cmd[2]<<24) | ((unsigned)cmd[3]<<16) | ((unsigned)cmd[4]<<8) | cmd[5];
    unsigned blocks=((unsigned)cmd[7]<<8) | cmd[8];
    return blocks && bytes==blocks*4096ULL && first>=96923392ULL && first+blocks<=124178176ULL;
}
