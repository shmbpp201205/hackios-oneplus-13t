/* PKX110: shared supplies via SPMI observer only, and a reversible clock
 * vote to identify the Bluetooth UART. No chip enable, channel writes,
 * pin mux, PCIe controller access, DMA, or radio firmware download. */
#include <kern/thread.h>
#include <libkern/libkern.h>
#include <pexpert/pexpert.h>
#include <sys/board/input.h>
#include <sys/systm.h>
#include <dev/board/kernel.h>
#include <dev/board/time.h>
#include "WifiPmic.h"
#include "BtGeni.h"

extern bool annibale_platform_is_annibale(void);
extern int adreno8_say(const char *, ...);
void pagani_survey_init(void);
static uintptr_t core,cnfg,obs;
static uint32_t get32(uintptr_t b,unsigned off)
{
    return *(volatile const uint32_t *)(b+off);
}
static void set32(uintptr_t b,unsigned off,uint32_t val)
{
    *(volatile uint32_t *)(b+off)=val;
    __asm__ volatile("dsb sy" ::: "memory");
}
static uint32_t core_read(void *p,uint32_t off) { (void)p;return get32(core,off); }
static uint32_t owner_read(void *p,uint32_t off) { (void)p;return get32(cnfg,off); }
static uint32_t observe(void *p,uint32_t off) { (void)p;return get32(obs,off); }
static void request_read(void *p,uint32_t off,uint32_t v)
{
    (void)p;
    if (!(off&31) && off<PW_SPMI_OBS_BYTES && (v&~0xff0u)==(1u<<27))
        set32(obs,off,v);
}
static void delay_us(void *p,unsigned us) { (void)p;spin_us(us); }
#ifdef PAGANI_ENDURANCE
/* The charger is on SID 7. Only observer reads are mapped here.
 * Register selection follows the PKX110 BatterySpmi status sample. */
int pagani_power_sample(unsigned pass, unsigned *rt, unsigned *stage);
int pagani_power_sample(unsigned pass, unsigned *rt, unsigned *stage)
{
    const PwSpmiIo io={NULL,core_read,owner_read,observe,request_read,NULL,NULL,delay_us};
    const uint16_t fields[]={0x2910,0x2906,0x2908,0x2b06,0x2b0b,0x2606,0x2952,0x2706,0x2709};
    uint8_t v[9]={0};
    static bool failed;
    if (failed || !core || !cnfg || !obs) return 0;
    for (unsigned i=0;i<9;++i) {
        int owner=-1;
        hakios_spmi_lock();
        int ch=pw_spmi_find(&io,0x700u|(fields[i]>>8),&owner);
        int rc=ch<0?ch:pw_spmi_read8(&io,ch,(uint8_t)fields[i],&v[i]);
        hakios_spmi_unlock();
        if (rc) {
            failed=true;
            adreno8_say("pagani: USB monitor field=%#x rc=%d\n",fields[i],rc);
            return 0;
        }
    }
    if (pass<2 || pass%8==0)
        adreno8_say("pagani: USB pass=%u rt=%#x in=%#x,%#x typec=%#x,%#x charger=%#x limit=%#x,%#x,%#x\n",
            pass,v[0],v[1],v[2],v[3],v[4],v[5],v[6],v[7],v[8]);
    *rt=v[0];
    *stage=v[5]&7;
    return v[0]!=255 && v[5]!=255;
}
#endif
static void rails(void)
{
    const PwSpmiIo io={NULL,core_read,owner_read,observe,request_read,NULL,NULL,delay_us};
    const unsigned ids[]={0x8ad,0x5c3,0x5c2,0x1c8,0x3a4,0x5a7,0x6a1,0x5c1,0x6c3,0x8c3,0x8c2};
    core=ml_io_map(PW_SPMI_CORE,PW_SPMI_CORE_BYTES);
    cnfg=ml_io_map(PW_SPMI_CNFG,PW_SPMI_CNFG_BYTES);
    obs=ml_io_map(PW_SPMI_OBS,PW_SPMI_OBS_BYTES);
    if (!core || !cnfg || !obs) return;
    for (unsigned i=0;i<sizeof(ids)/sizeof(ids[0]);++i) {
        uint8_t st=0,en=0,mode=0;
        uint16_t mv=0;
        hakios_spmi_lock();
        int rc=pw_pmic_rail(&io,ids[i],&st,&en,&mode,&mv);
        hakios_spmi_unlock();
        adreno8_say("pagani: rail ppid=%#x rc=%d mv=%u status=%#x en=%#x mode=%#x\n",
            ids[i],rc,mv,st,en,mode);
        if (rc) break;
    }
}
static void uart(void)
{
    const unsigned branches[]={0x232a0,0x2329c,0x23298,0x232b4,0x1e76c};
    const uint32_t mask=0x40fu;
    uintptr_t gcc=ml_io_map(0x100000,0x54000);
    if (!gcc) return;
#ifdef PAGANI_ENDURANCE
    adreno8_say("pagani: USB GCC reset=%#x master=%#x aggre=%#x noc=%#x utmi=%#x sleep=%#x\n",
        get32(gcc,0x39000),get32(gcc,0x39018),get32(gcc,0x39090),
        get32(gcc,0x3908c),get32(gcc,0x3902c),get32(gcc,0x39028));
#endif
    uint32_t saved=get32(gcc,0x52010);
    if (saved!=0xf10000) {
        adreno8_say("pagani: UART unexpected initial vote %#x\n",saved);
        return;
    }
    set32(gcc,0x52010,saved|mask);
    uint32_t readback=get32(gcc,0x52010);
    unsigned off=31;
    if (readback==(saved|mask)) {
        for (unsigned j=0;j<500 && off;++j) {
            off=0;
            for (unsigned i=0;i<5;++i) {
                uint32_t v=get32(gcc,branches[i]);
                if (v==UINT32_MAX || ((v>>31) && !(v&2))) off|=1u<<i;
            }
            spin_us(10);
        }
    }
    if (!off) {
        uintptr_t se=ml_io_map(0x898000,0x4000);
        if (se) {
            uint32_t fw=get32(se,PB_SE_FW_REVISION), disabled=get32(se,PB_SE_IF_DISABLE);
            uint32_t status=get32(se,PB_SE_STATUS);
            adreno8_say("pagani: UART SE6 fw=%#x proto=%u disabled=%#x status=%#x\n",
                fw,(fw>>8)&255,disabled,status);
        }
    }
    uint32_t after=get32(gcc,0x52010);
    if (after==(saved|mask)) set32(gcc,0x52010,saved);
    adreno8_say("pagani: UART votes=%#x halted=%#x restored=%#x\n",readback,off,get32(gcc,0x52010));
}
#ifdef PAGANI_KEYS
#include "pagani_buttons.h"
static int key_read(const PwSpmiIo *io,int ch,uint8_t reg,uint8_t *v)
{
    if (ch<0) return -1;
    hakios_spmi_lock();
    int rc=pw_spmi_read8(io,ch,reg,v);
    hakios_spmi_unlock();
    return rc;
}
static void keys_worker(__unused void *arg,__unused wait_result_t res)
{
    const PwSpmiIo io={NULL,core_read,owner_read,observe,request_read,NULL,NULL,delay_us};
    struct pkx_buttons keys={0};
    unsigned errors=0, polls=0;
    int owner=-1;
    hakios_spmi_lock();
    int pon=pw_spmi_find(&io,PAGANI_PON_PPID,&owner);
    int pin=pw_spmi_find(&io,PAGANI_GPIO_PPID,&owner);
    hakios_spmi_unlock();
    uint8_t pt=0,ps=0,gt=0,gs=0,mode=0,en=0,pull=0;
    bool pon_ok=!key_read(&io,pon,4,&pt) && !key_read(&io,pon,5,&ps) && pt==1 && ps==9;
    bool pin_ok=!key_read(&io,pin,4,&gt) && !key_read(&io,pin,5,&gs) &&
        gt==0x10 && gs>=0x10 && gs<=0x13 && !key_read(&io,pin,0x40,&mode) &&
        !key_read(&io,pin,0x46,&en) && !key_read(&io,pin,0x42,&pull) &&
        !(mode&3) && (en&0x80) && (pull&7)<4;
    /* Read the inherited GPIO97 mux and input only. Never change TLMM. */
    uintptr_t base=ml_io_map(PAGANI_TLMM_GPIO(96),0x4000);
    uintptr_t plus=base?base+0x1000:0;
    uint32_t cfg=plus?get32(plus,0):UINT32_MAX;
    bool plus_ok=!(cfg&0x23c);
    adreno8_say("PAGANI-HID keys pon=%d:%x/%x gpio=%d:%x/%x mode=%x en=%x pull=%x plus=%x\n",
        pon,pt,ps,pin,gt,gs,mode,en,pull,cfg);
    uint64_t next=now_us()+1000000;
    while (pon_ok || pin_ok || plus_ok) {
        uint8_t a=0,b=1,valid=0;
        uint32_t c=1;
        if (pon_ok) {
            if (!key_read(&io,pon,0x10,&a) && a!=0xff) valid|=PAGANI_KEYS_PON;
            else { ++errors; pon_ok=false; }
        }
        if (pin_ok) {
            if (!key_read(&io,pin,0x10,&b) && b!=0xff) valid|=PAGANI_KEY_VOLUME_DOWN;
            else { ++errors; pin_ok=false; }
        }
        if (plus_ok) {
            if (get32(plus,0)==cfg && (c=get32(plus,4))!=UINT32_MAX) valid|=PAGANI_KEY_PLUS;
            else { ++errors; plus_ok=false; }
        }
        uint64_t now=now_us();
        unsigned last=keys.transitions;
        pkx_key_sample(&keys,valid,a,b,c,now/1000);
        ++polls;
        if (now>=next || (keys.transitions!=last && keys.transitions<=16) || !valid) {
            adreno8_say("PAGANI-HID keys polls=%u valid=%x armed=%x held=%x edges=%u errors=%u\n",
                polls,valid,keys.armed,keys.sent,keys.transitions,errors);
            next=now+90000000;
        }
        sleep_ms(PAGANI_KEYS_POLL_MS);
    }
    thread_terminate(current_thread());
}
#endif
void pagani_survey_init(void)
{
    uint32_t on=0;
    if (!annibale_platform_is_annibale() ||
        !PE_parse_boot_argn("pagani_survey",&on,sizeof(on)) || on!=1) return;
    rails();
    uart();
#ifdef PAGANI_KEYS
    thread_t th;
    if (core && cnfg && obs && PE_parse_boot_argn("pagani_keys",&on,sizeof(on)) && on==1 &&
        kernel_thread_start(keys_worker,NULL,&th)==KERN_SUCCESS) thread_deallocate(th);
#endif
}
