#include <assert.h>
#include <stdio.h>
#include "pagani_governor.h"

int main(void)
{
    unsigned cases = 0;
    for (uint32_t asked = 1; asked <= 14; asked++)
    for (uint32_t current = 1; current <= asked; current++)
    for (uint32_t floor = 0; floor <= 16; floor++)
    for (uint32_t thermal = 0; thermal <= asked; thermal++)
    for (uint32_t battery = 1; battery <= asked; battery++)
    for (unsigned hint = 0; hint < 4; hint++) {
        bool touch = (hint & 1) != 0, focal = (hint & 2) != 0;
        bool interactive = touch || focal;
        uint32_t target = touch ? asked : floor < 3 ? 3 : floor;
        if (!interactive) target = 0;
        if (target > asked) target = asked;
        if (thermal && target > thermal) target = thermal;
        if (target > battery) target = battery;
        bool due = pkx_governor_boost_due(current, asked, floor, thermal,
                                         battery, touch, interactive);
        assert(due == (target > current));
        if (due) {
            assert(current < asked && current < battery);
            assert(!thermal || current < thermal);
        }
        ++cases;
    }
    assert(!pkx_governor_boost_due(0, 6, 1, 6, 6, true, true));
    assert(!pkx_governor_boost_due(7, 6, 1, 6, 6, true, true));
    assert(!pkx_governor_boost_due(2, 6, 1, 7, 6, true, true));
    assert(!pkx_governor_boost_due(2, 6, 1, 6, 0, true, true));
    assert(!pkx_governor_boost_due(2, 6, 1, 6, 7, true, true));
    assert(pkx_governor_boost_step(6, 1, false, true) == 3);
    assert(pkx_governor_boost_step(6, 1, true, true) == 6);
    printf("PASS %u interactive GPU admission/cap combinations and invalid states\n", cases);
    return 0;
}
