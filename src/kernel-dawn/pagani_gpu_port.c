/* XNU board hooks for the SM8750 driver. No automatic power-up. */
#include <libkern/libkern.h>
#include <dev/board/board.h>
#include <dev/board/kernel.h>
#include <pexpert/pexpert.h>
#include <sys/systm.h>

extern uint64_t hakios_touch_last;
extern void adreno8_init(void);
extern int adreno8_say(const char *, ...);
extern uint32_t adreno8_rpmh_lookup(const char *, uint16_t *, unsigned *, const uint8_t **, unsigned *);
extern bool adreno8_arc_vote(const char *, const char *, uint32_t, uint32_t *);
extern bool pagani_thermal_limit(int32_t *);

/* Read only the branch status registers in the AP clock controller.
 * The peripherals themselves can be power-gated. The offsets below
 * are checked against the 13T vendor GCC source before compilation. */
static void pagani_radio_clocks(void)
{
    const struct hakios_board *b=hakios_board();
    uint32_t diagnostic=0;
    if (!PE_parse_boot_argn("pagani_radio_clocks",&diagnostic,sizeof(diagnostic)) ||
        diagnostic!=1 || b->clocks.gcc!=0x100000) return;
    vm_offset_t gcc=ml_io_map(b->clocks.gcc,0x72000);
    if (!gcc) {
        adreno8_say("pagani: Peach / Ganges clock mapping failed\n");
        return;
    }
#define BRANCH(off) (*(volatile const uint32_t *)(gcc+(off)))
    adreno8_say("pagani: A830 gcc cfg=%#x gemnoc=%#x ddr=%#x\n",
        BRANCH(0x71004), BRANCH(0x71010), BRANCH(0x71150));
    adreno8_say("pagani: Ganges votes gcc0=%#x gcc8=%#x gcc10=%#x core2x=%#x\n",
        BRANCH(0x52000), BRANCH(0x52008), BRANCH(0x52010), BRANCH(0x232b4));
    adreno8_say("pagani: Peach RC0 GCC aux=%#x cfg=%#x mstr=%#x slv=%#x pipe=%#x\n",
        BRANCH(0x6b044), BRANCH(0x6b040), BRANCH(0x6b030), BRANCH(0x6b020), BRANCH(0x6b054));
    adreno8_say("pagani: Ganges SE14 GCC s6=%#x core=%#x m_ahb=%#x s_ahb=%#x\n",
        BRANCH(0x1e76c), BRANCH(0x232a0), BRANCH(0x23298), BRANCH(0x2329c));
#undef BRANCH
    /* CMD DB records are resource identifiers. No regulator or clock
     * request is sent here, even when a selector resolves. */
    static const char *const resources[] = {
        "ldof3","ldof2","ldob8","smpd4","smpf5","smpg3","smpi7","rfclka1","SN4"
    };
    for (unsigned i=0; i<sizeof(resources)/sizeof(resources[0]); ++i) {
        uint32_t addr=adreno8_rpmh_lookup(resources[i],NULL,NULL,NULL,NULL);
        adreno8_say("pagani: Peach DB %s=%#x\n",resources[i],addr);
    }
    uint32_t v=0;
    if (adreno8_arc_vote("cx.lvl","mx.lvl",128,&v))
        adreno8_say("pagani: A830 calculated CX/MX level 128=%#x (not sent)\n",v);
}

bool annibale_platform_is_annibale(void)
{
    const struct hakios_board *b = hakios_board();
    return b && !strcmp(b->name,"pagani") && !strcmp(b->soc,"sm8750");
}

uint64_t annibale_cpufreq_touched(void)
{
    return __atomic_load_n(&hakios_touch_last, __ATOMIC_RELAXED);
}

bool annibale_perfctl_gpu_interactive_active(uint64_t now)
{
    /* No performance-controller boost on this platform. Touch votes are
     * handled independently by the clock governor. */
    (void)now;
    return false;
}

bool annibale_gpu_temperature(int32_t *tenths)
{
    /* Use the hottest on-die sensor as a conservative upper bound.
     * An absent sample must force the driver's lowest speed limit. */
    return tenths && pagani_thermal_limit(tenths);
}

void pagani_adreno_init(void)
{
    uint32_t stage = 0, override = 0;
    if (!annibale_platform_is_annibale()) return;
    if (!PE_parse_boot_argn("adreno8",&stage,sizeof(stage)) || !stage) {
        printf("pagani: A830 linked, inactive\n");
        return;
    }
    unsigned limit=2;
#ifdef PAGANI_KEYS
    /* Stage 3 alone can exercise the CX collapse request. Its driver
     * verifies the inherited state and restores the request on exit. */
    limit=23;
#endif
    if (stage > limit || PE_parse_boot_argn("adreno8_only",&override,sizeof(override)) ||
        stage != limit ||
        !PE_parse_boot_argn("adreno8_keep",&override,sizeof(override)) || override!=1 ||
        !PE_parse_boot_argn("adreno8_return",&override,sizeof(override)) || override!=0 ||
        !PE_parse_boot_argn("adreno8_gmuclk",&override,sizeof(override)) || override!=0 ||
        !PE_parse_boot_argn("adreno8_secure_preflight",&override,sizeof(override)) || override!=4 ||
        !PE_parse_boot_argn("loader_return_after",&override,sizeof(override)) || override!=300 ||
        PE_parse_boot_argn("adreno8_arc_read",&override,sizeof(override)) ||
        PE_parse_boot_argn("adreno8_skip",&override,sizeof(override)) ||
        PE_parse_boot_argn("adreno8_cbscan",&override,sizeof(override))) {
        printf("pagani: refusing unverified A830 power sequence\n");
        return;
    }
    if (stage>3) {
        extern bool pkx_fw_probe(void);
        if (!pkx_fw_probe()) { adreno8_say("pagani: A830 firmware check failed\n"); return; }
    }
    adreno8_say("pagani: A830 stage limit=%u requested=%u\n",limit,stage);
    adreno8_init();
    pagani_radio_clocks();
}
