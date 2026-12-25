/* PKX110 input adapter. Buttons.h is the board kit's debounce filter.
 * Require a stable release at boot and again after a failed sample.
 * The fourth HakiOS HID consumer usage is Menu (Home). */
#ifndef PKX110_KEY_BRIDGE
#define PKX110_KEY_BRIDGE
#include "Buttons.h"
struct pkx_buttons {
    struct pagani_button_filter filter;
    uint8_t armed, sent;
    unsigned transitions;
};

static inline void pkx_key_sample(struct pkx_buttons *s, uint8_t valid,
    uint8_t pon, uint8_t pin, uint32_t plus, uint64_t ms)
{
    static const uint8_t ids[]={HAKIOS_BUTTON_LOCK, HAKIOS_BUTTON_VOLUME_UP,
                                HAKIOS_BUTTON_VOLUME_DOWN, HAKIOS_BUTTON_HOME};
    uint8_t raw=pagani_buttons(pon,pin,plus);
    uint8_t stable=pagani_buttons_filter(&s->filter,valid,raw,ms);
    s->armed=(s->armed | (uint8_t)~stable) & s->filter.known & valid;
    uint8_t next=stable & s->armed;
    for (unsigned i=0;i<4;++i) {
        uint8_t bit=(uint8_t)(2u<<i);
        if (!((s->sent^next)&bit)) continue;
        hakios_touch_post((next&bit)?HAKIOS_BUTTON_DOWN:HAKIOS_BUTTON_UP,ids[i],0,0);
        ++s->transitions;
    }
    s->sent=next;
}
#endif
