/* PKX110 reporting only. No commands to the charger or battery. */
#ifndef PAGANI_POWER_H
#define PAGANI_POWER_H
struct pagani_cable {
    unsigned seen, connected, gaining;
};
static inline unsigned pagani_power_status(struct pagani_cable *state, int valid,
    unsigned usbin, unsigned stage, int ma, int soc)
{
    /* Require successive valid VBUS samples. A stale positive indication
     * cannot survive a failed read, unplug, or an undervoltage. */
    unsigned plugged=valid && usbin!=255 && (usbin&0x14u)==0x10u;
    state->seen=plugged ? (state->seen<2 ? state->seen+1 : 2) : 0;
    state->connected=state->seen==2;
    unsigned into_cell=plugged && stage>=1 && stage<=4 && ma>50;
    state->gaining=into_cell ? (state->gaining<2 ? state->gaining+1 : 2) : 0;
    if (state->connected && state->gaining==2) return 1;
    if (ma < -50) return 2;
    if (state->connected && soc>=99 && stage==5 && ma<=50) return 4;
    return 3;
}
#endif
