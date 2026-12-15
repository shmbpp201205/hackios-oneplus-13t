/* PKX110 battery telemetry. Use only ordinary word reads on the gauge's
 * kernel-owned I2C controller. No charger commands or manufacturer codes. */
#include <kern/thread.h>
#include <libkern/libkern.h>
#include <pexpert/pexpert.h>
#include <sys/board/input.h>
#include <sys/systm.h>
#include <dev/board/kernel.h>
#include <dev/board/time.h>
#include "BatteryI2c.h"
#include "BatteryGauge.h"

extern bool annibale_platform_is_annibale(void);
extern int adreno8_say(const char *, ...);
#ifdef PAGANI_ENDURANCE
#include "pagani_power.h"
extern int pagani_power_sample(unsigned,unsigned *,unsigned *);
extern bool pagani_thermal_limit(int32_t *);
#endif
void pagani_gauge_init(void);
#ifdef PAGANI_GX_BATTERY
/* Boot and invalid samples keep the GPU at its lowest clock. */
static int pkx_battery_celsius = 45;
int annibale_battery_temperature(void);
int annibale_battery_temperature(void)
{
    return __atomic_load_n(&pkx_battery_celsius, __ATOMIC_ACQUIRE);
}
#endif
static uintptr_t windows[PbiWinCount];
static PbiBus bus;
static uint32_t window_read(void *ctx,unsigned win,uint32_t off)
{
    (void)ctx;
    return *(volatile uint32_t *)(windows[win]+off);
}
static void window_write(void *ctx,unsigned win,uint32_t off,uint32_t v)
{
    (void)ctx;
    if (win!=PbiWinSe && win!=PbiWinSda && win!=PbiWinScl) return;
    *(volatile uint32_t *)(windows[win]+off)=v;
    __asm__ volatile("dsb sy" ::: "memory");
}
static int reject_vote(void *ctx,int take) { (void)ctx; (void)take; return -16; }
static void read_delay(void *ctx,unsigned us) { (void)ctx; spin_us(us); }
static void retry_delay(void *ctx,unsigned ms) { (void)ctx; sleep_ms(ms); }
static int word(void *ctx,uint8_t reg,uint16_t *value)
{
    (void)ctx;
    uint8_t data[2];
    if (reg<6 || reg>0x2e || (reg&1) || !pagani_gauge_transfer_allowed(&reg,1,2)) return -22;
    int rc=pagani_bi2c_xfer(&bus,PGAUGE_ADDRESS,&reg,1,data,2);
    if (!rc) *value=data[0]|((uint16_t)data[1]<<8);
    return rc;
}
static void gauge_worker(__unused void *arg,__unused wait_result_t res)
{
    const PbiIo io={NULL,window_read,window_write,read_delay,reject_vote};
    const PgBus gb={NULL,word,NULL,retry_delay};
    PgReading g={0};
    PbiReport r={0};
#ifdef PAGANI_ENDURANCE
    struct pagani_cable cable={0};
    unsigned last_power=~0u;
#endif
    /* Each boot so far has inherited the three clocks. Never reprogram
     * the GCC vote shared with Wi-Fi and UFS when they are missing. */
    sleep_ms(2400);
    uintptr_t gcc=ml_io_map(0x100000,0x54000);
    uintptr_t tlmm=ml_io_map(0xf140000,0x4000);
    uintptr_t se=ml_io_map(PBI_SE_BASE,PBI_SE_SIZE);
    if (!gcc || !tlmm || !se) goto out;
    windows[PbiWinGccVote]=gcc+0x52000;
    windows[PbiWinGccSe]=gcc+0x17000;
    windows[PbiWinGccAhb]=gcc+0x23000;
    windows[PbiWinSda]=tlmm+0x2000;
    windows[PbiWinScl]=tlmm+0x3000;
    windows[PbiWinSe]=se;
    int rc=pagani_bi2c_bringup(&bus,&io,&r);
    adreno8_say("pagani: gauge GENI stage=%d rc=%d votes=%#x fw=%#x status=%#x\n",
        r.stage,rc,r.vote_before,r.fw,r.geni_status);
    if (rc) goto out;
    for (unsigned i=0;;++i) {
        rc=pagani_gauge_read(&gb,&g,i==0);
#ifdef PAGANI_GX_BATTERY
        int valid_temp = rc>=0 && (g.valid&15u)==15u &&
                         g.temperature_centi>=500 && g.temperature_centi<4500;
        __atomic_store_n(&pkx_battery_celsius, valid_temp ? (g.temperature_centi+99)/100 : 45,
                         __ATOMIC_RELEASE);
#endif
        if (rc<0 || (g.valid&15u)!=15u) {
            adreno8_say("pagani: gauge incomplete rc=%d valid=%#x failed=%u\n",rc,g.valid,g.failures);
            break;
        }
        if (i%4==0)
            adreno8_say("pagani: gauge pass=%u soc=%d mv=%d ma=%d temp_centi=%d avg=%d flags=%#x\n",
                i,g.soc,g.voltage_mv,g.current_ma,g.temperature_centi,g.avg_current_ma,g.flags);
#ifdef PAGANI_ENDURANCE
        int32_t t=0;
        if (!pagani_thermal_limit(&t) || t>=650) {
            adreno8_say("pagani: gauge thermal guard stopping\n");
            break;
        }
        unsigned rt=0,stage=0;
        int valid=pagani_power_sample(i,&rt,&stage);
#endif
        if (g.temperature_centi>=4200 || g.temperature_centi<500 || g.voltage_mv<3450 || g.soc<30) {
            adreno8_say("pagani: gauge early return\n");
            loader_return();
            break;
        }
        struct hakios_battery_state state={0};
        state.size=sizeof(state);
        state.present=1;
        state.percent_hundredths=g.soc*100;
        state.voltage_uv=g.voltage_mv*1000;
        state.current_ua=g.current_ma*1000;
        state.temperature_hundredths=g.temperature_centi;
#ifdef PAGANI_ENDURANCE
        state.status=pagani_power_status(&cable,valid,rt,stage,g.current_ma,g.soc);
        state.external=cable.connected;
        unsigned key=(state.status<<1)|cable.connected;
        if (key!=last_power || i%12==0)
            adreno8_say("pagani: USB report pass=%u cable=%u status=%u ma=%d\n",
                i,cable.connected,(unsigned)state.status,g.current_ma);
        last_power=key;
#else
        state.external=g.current_ma>50;
        state.status=state.external?1:g.current_ma< -50?2:3;
#endif
        if (pagani_gauge_has(&g,PgRemaining)) state.charge_uah=g.remaining_mah*1000;
        if (pagani_gauge_has(&g,PgFull)) state.full_uah=g.full_mah*1000;
        if (pagani_gauge_has(&g,PgCycles)) state.cycles=g.cycles;
        hakios_battery_report(&state);
        sleep_ms(5000);
    }
out:
#ifdef PAGANI_ENDURANCE
    adreno8_say("pagani: gauge monitoring stopped, returning\n");
    loader_return();
#endif
    thread_terminate(current_thread());
}
void pagani_gauge_init(void)
{
    uint32_t on=0;
    thread_t thread;
    if (!annibale_platform_is_annibale() ||
        !PE_parse_boot_argn("pagani_gauge",&on,sizeof(on)) || on!=1) return;
    if (kernel_thread_start(gauge_worker,NULL,&thread)==KERN_SUCCESS) thread_deallocate(thread);
}
