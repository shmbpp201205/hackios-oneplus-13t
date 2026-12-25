/* Admission for an early interactive vote. Frequency, voltage, DDR, drain and
 * ACK handling stay in the HFI driver; this helper never programs hardware. */
#ifndef PAGANI_GOVERNOR_H
#define PAGANI_GOVERNOR_H
#include <stdbool.h>
#include <stdint.h>

static inline uint32_t
pkx_governor_boost_step(uint32_t asked, uint32_t floor, bool touch, bool interactive)
{
    if (!asked || !interactive) return 0;
    if (touch) return asked;
    if (floor < 3) floor = 3;
    return floor < asked ? floor : asked;
}

static inline bool
pkx_governor_boost_due(uint32_t current, uint32_t asked, uint32_t floor,
    uint32_t thermal, uint32_t battery, bool touch, bool interactive)
{
    uint32_t target = pkx_governor_boost_step(asked, floor, touch, interactive);
    /* Zero is the driver's not-yet-initialized thermal cap. A zero battery cap
     * is invalid; fail closed instead of raising a request from bad state. */
    if (!current || current > asked || !battery || battery > asked ||
        thermal > asked) return false;
    if (thermal && target > thermal) target = thermal;
    if (target > battery) target = battery;
    return target > current;
}
#endif
