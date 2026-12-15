/* Linked in the host-test kernel. No PMIC channel or voltage write. */
#include <dev/board/kernel.h>
#include <dev/board/time.h>
#include <sys/board/input.h>
#include "WifiPmic.h"
#include "pagani_wireless_guard.h"
struct pg_observer { uintptr_t core,owner,obs; };
static uint32_t pg_core(void *p,uint32_t off)
{
    return *(volatile const uint32_t *)(((struct pg_observer *)p)->core+off);
}
static uint32_t pg_owner(void *p,uint32_t off)
{
    return *(volatile const uint32_t *)(((struct pg_observer *)p)->owner+off);
}
static uint32_t pg_obs(void *p,uint32_t off)
{
    return *(volatile const uint32_t *)(((struct pg_observer *)p)->obs+off);
}
static void pg_read_request(void *p,uint32_t off,uint32_t command)
{
    if (off<PW_SPMI_OBS_BYTES && !(off&31) && (command&~0xff0u)==(1u<<27)) {
        *(volatile uint32_t *)(((struct pg_observer *)p)->obs+off)=command;
        __asm__ volatile("dsb sy" ::: "memory");
    }
}
static void pg_delay(void *p,unsigned us) { (void)p; spin_us(us); }
bool pagani_wireless_shared_ready(void);
bool pagani_wireless_shared_ready(void)
{
    static struct pg_observer reg;
    /* Only the serial PCIe initialization path calls this function. */
    if (!reg.core) reg.core=ml_io_map(PW_SPMI_CORE,PW_SPMI_CORE_BYTES);
    if (!reg.owner) reg.owner=ml_io_map(PW_SPMI_CNFG,PW_SPMI_CNFG_BYTES);
    if (!reg.obs) reg.obs=ml_io_map(PW_SPMI_OBS,PW_SPMI_OBS_BYTES);
    if (!reg.core || !reg.owner || !reg.obs) return false;
    const PwSpmiIo io={&reg,pg_core,pg_owner,pg_obs,pg_read_request,NULL,NULL,pg_delay};
    uint16_t first=0;
    for (unsigned i=0;i<2;++i) {
        uint8_t status=0,en=0,mode=0;
        uint16_t mv=0;
        hakios_spmi_lock();
        int rc=pw_pmic_rail(&io,0x8ad,&status,&en,&mode,&mv);
        hakios_spmi_unlock();
        if (rc || !pagani_s7i_ready(i?first:mv,mv,status,en,mode)) return false;
        first=mv;
        if (!i) sleep_ms(5);
    }
    return true;
}
