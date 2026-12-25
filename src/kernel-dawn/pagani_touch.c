/* OnePlus 13T, SM8750. S3910 TouchComm and VRM protocol from the Pagani
 * platform kit. Use the OnePlus 13 GPIO SPI transport with PKX110 pin
 * drives. No GPI DMA, SMMU, charger, PMIC GPIO or flash access. */
#include <kern/thread.h>
#include <libkern/libkern.h>
#include <pexpert/pexpert.h>
#include <sys/board/input.h>
#include <sys/annibale_rpmh.h>
#include <sys/systm.h>
#include <dev/board/kernel.h>
#include <dev/board/time.h>
#include "pagani_repeat.h"
unsigned pkx_late_swipes;
uint64_t pkx_card_clock,pkx_lab_press,pkx_lab_move,pkx_lab_lift;
unsigned pkx_swipe_count,pkx_start_ms,pkx_up_ms;
#include "pagani_flick.h"
#include "pagani_turn.h"
uint64_t pkx_feedback,pkx_phase_at;
static struct pkx_turn pkx_action;
static unsigned pkx_summary[16+PKX_TURNS];
unsigned pkx_turn_stat(unsigned i);
unsigned pkx_turn_stat(unsigned i)
{
    return i<16+PKX_TURNS ? __atomic_load_n(&pkx_summary[i],__ATOMIC_ACQUIRE):0;
}
static void pkx_post_turn(uint64_t now,uint64_t card,int physical,int healthy)
{
    struct pkx_turn *p=&pkx_action;
    unsigned turns=p->turns,stop=p->stop;
    uint64_t seen=__atomic_load_n(&pkx_feedback,__ATOMIC_ACQUIRE);
    int e=pkx_turn_tick(p,now,card,seen,physical,healthy);
    if (e || turns!=p->turns || stop!=p->stop) {
        /* Keep the timestamp of the first finger-down throughout return. */
        uint64_t phase=0;
        if (!p->stop && p->state==PKX_APP_OPEN) phase=(p->start<<8)|p->taps;
        if (!p->stop && p->state==PKX_APP_UP) phase=(p->start<<8)|64u|p->taps;
        if (!p->stop && p->state==PKX_APP_RETURN) phase=__atomic_load_n(&pkx_phase_at,__ATOMIC_RELAXED);
        __atomic_store_n(&pkx_phase_at,phase,__ATOMIC_RELEASE);
        if (p->state==PKX_APP_UP && e==PKX_PRESS && p->taps && p->taps<=PKX_TURNS)
            __atomic_store_n(&pkx_summary[13+p->taps],p->cut[p->taps-1],__ATOMIC_RELEASE);
        __atomic_store_n(&pkx_summary[14+PKX_TURNS],p->moved,__ATOMIC_RELEASE);
        __atomic_store_n(&pkx_summary[15+PKX_TURNS],p->early_motion,__ATOMIC_RELEASE);
        unsigned values[]={p->taps,p->swipes,p->turns,p->stop,p->first,p->maxfirst,p->maxback,p->back,p->waited,p->warm,p->latest,p->slow,p->early,p->late};
        for(unsigned i=0;i<14;i++) __atomic_store_n(&pkx_summary[i],values[i],__ATOMIC_RELEASE);
    }
    if (e==PKX_NONE) return;
    hakios_touch_post(e==PKX_PRESS?HAKIOS_TOUCH_DOWN:
        e==PKX_LIFT?HAKIOS_TOUCH_UP:HAKIOS_TOUCH_MOVE,9,p->x,p->y);
}
static void pkx_post_lab(struct pkx_series *s,uint64_t now,int physical,int healthy)
{
    uint64_t card=__atomic_load_n(&pkx_card_clock,__ATOMIC_ACQUIRE);
    (void)s;
    pkx_post_turn(now,card,physical,healthy);
}
#ifdef PAGANI_LANGUAGE
#include <console/video_console.h>
extern struct vc_info vinfo;
/* Match the full setup-list fingerprint sampled by pagani_observe().
 * Read the live boot framebuffer through XNU's existing mapping. */
static uint64_t language_screen(void)
{
    if (!vinfo.v_baseaddr || vinfo.v_width!=1216 || vinfo.v_height!=2640 ||
        vinfo.v_rowbytes!=4864 || vinfo.v_depth!=32) return 0;
    const volatile uint32_t *p=(const volatile uint32_t *)vinfo.v_baseaddr;
    uint64_t h=0xcbf29ce484222325ULL;
    for (unsigned y=4;y<2640;y+=9)
        for (unsigned x=4;x<1216;x+=9)
            h=(h^(p[y*1216+x]&0xffffff))*0x100000001b3ULL;
    return h;
}
#endif
#include "PaganiPeripherals.h"
#include "Rpmh.h"
#include "S3910.h"

extern bool annibale_platform_is_annibale(void);
extern int adreno8_say(const char *, ...);
void pagani_touch_init(void);

static const unsigned pins[] = PAGANI_TOUCH_PINS;
static const unsigned drive[] = PAGANI_TOUCH_DRIVES;
enum { MISO, MOSI, SCK, CS, RESET, ATTN, NUM };
static uintptr_t gpio;
static uint32_t saved[NUM], latch[NUM];
static struct s3910 controller;
static unsigned transactions;

static uint32_t rd(void *base, uint32_t off)
{
    return *(volatile const uint32_t *)((uintptr_t)base + off);
}
static void wr(void *base, uint32_t off, uint32_t v)
{
    *(volatile uint32_t *)((uintptr_t)base + off) = v;
    __asm__ volatile("dsb sy" ::: "memory");
}
static void wait_us(void *ctx, unsigned us)
{
    (void)ctx;
    if (us >= 1000) sleep_us(us);
    else spin_us(us);
}
static void wait_ms(void *ctx, unsigned ms)
{
    (void)ctx;
    sleep_ms(ms);
}
static int power(void)
{
    const struct peripheral_io db = {
        (void *)ml_io_map_wcomb(PAGANI_CMD_DB, PAGANI_CMD_DB_SIZE), rd, NULL, NULL
    };
    const struct peripheral_io rsc = {
        (void *)ml_io_map(PAGANI_TOUCH_RSC, PAGANI_TOUCH_RSC_SIZE), rd, wr, wait_us
    };
    if (!db.context || !rsc.context) return -12;
    uint32_t a[2]={0};
    int rc = rpmh_vrm_address(&db, PAGANI_CMD_DB_SIZE, PAGANI_TOUCH_VDD, &a[0]);
    if (!rc) rc = rpmh_vrm_address(&db, PAGANI_CMD_DB_SIZE, PAGANI_TOUCH_VCC, &a[1]);
    uint32_t id=rd(rsc.context,0), cfg=rd(rsc.context,12);
    adreno8_say("pagani: S3910 VRM=%#x,%#x RSC=%#x cfg=%#x rc=%d\n",a[0],a[1],id,cfg,rc);
    if (rc || a[0]!=0x40800 || a[1]!=0x41900 || ((id>>16)&255)!=3 ||
        ((cfg>>12)&63)!=8 || ((cfg>>27)&31)!=16) return -19;
    const unsigned mv[]={1800,3100};
    struct rpmh_result result[2]={0};
    annibale_rpmh_tcs_lock();
    for (unsigned i=0; i<2 && !rc; ++i)
        rc=sm8750_rpmh_vrm_enable(&rsc,a[i],mv[i],&result[i]);
    annibale_rpmh_tcs_unlock();
    adreno8_say("pagani: S3910 power rc=%d slots=%u,%u status=%#x,%#x\n",
        rc,result[0].tcs,result[1].tcs,result[0].status,result[1].status);
    if (!rc) sleep_ms(PAGANI_TOUCH_POWER_MS);
    return rc;
}
static void *pin(unsigned i) { return (void *)(gpio + 0x1000u*pins[i]); }
static void put(unsigned i, unsigned v) { wr(pin(i),4,(v&1u)<<1); }
static unsigned get(unsigned i) { return rd(pin(i),4)&1u; }
static void restore(void)
{
    put(CS,1);
    for (unsigned i=0;i<NUM;++i) {
        wr(pin(i),0,saved[i]);
        if (i!=MISO && i!=ATTN) wr(pin(i),4,latch[i]);
    }
}
static int start_pins(void)
{
    const unsigned order[]={CS,SCK,MOSI,MISO,ATTN,RESET};
    for (unsigned j=0;j<NUM;++j) {
        unsigned i=order[j], output=i!=MISO && i!=ATTN;
        if (output) put(i,i!=SCK);
        uint32_t value=(saved[i]&~0x3ffu)|(drive[i]<<6)|(output<<9);
        wr(pin(i),0,value);
        if ((rd(pin(i),0)&0x3ffu)!=(value&0x3ffu)) return -5;
    }
    put(RESET,0);
    sleep_ms(PAGANI_TOUCH_RESET_MS);
    put(RESET,1);
    sleep_ms(PAGANI_TOUCH_STARTUP_MS);
    return 0;
}
static int exchange(const uint8_t *tx,uint8_t *rx,size_t n)
{
    if (!n || n>S3910_PAYLOAD_MAX+7) return -22;
    put(CS,0);
    spin_us(3);
    for (size_t k=0;k<n;++k) {
        unsigned v=tx?tx[k]:255, r=0;
        for (int bit=7;bit>=0;--bit) {
            put(MOSI,v>>bit);
            put(SCK,1);
            r=(r<<1)|get(MISO);
            put(SCK,0);
        }
        if (rx) rx[k]=(uint8_t)r;
    }
    spin_us(2);
    put(CS,1);
    spin_us(10);
    if (!transactions++ && rx && n==4)
        adreno8_say("pagani: S3910 first RX=%02x %02x %02x %02x irq=%u\n",
            rx[0],rx[1],rx[2],rx[3],get(ATTN));
    return 0;
}
static int read_spi(void *ctx,uint8_t *p,size_t n) { (void)ctx; return exchange(NULL,p,n); }
static int write_spi(void *ctx,const uint8_t *p,size_t n) { (void)ctx; return exchange(p,NULL,n); }
static uint32_t coord(uint16_t x) { return ((uint32_t)x*65535u+16383u)/32767u; }
/* Only physical S3910 input, never the initial lab swipe or hardware keys.
 * No coordinates, touch contents or text are exported. */
uint64_t pkx_press_us, pkx_motion_us, pkx_release_us;
static unsigned publish(struct s3910_frame *prev,const struct s3910_frame *frame)
{
    unsigned mask=0;
    for (unsigned i=0;i<S3910_CONTACTS;++i) {
        const struct s3910_contact *old=&prev->contact[i], *p=&frame->contact[i];
        if (p->active) {
            mask|=1u<<i;
            hakios_touch_post(old->active?HAKIOS_TOUCH_MOVE:HAKIOS_TOUCH_DOWN,i,coord(p->x),coord(p->y));
        } else if (old->active) {
            hakios_touch_post(HAKIOS_TOUCH_UP,i,coord(old->x),coord(old->y));
        }
    }
    unsigned old_mask=0, moved=0;
    for (unsigned j=0;j<S3910_CONTACTS;++j) {
        const struct s3910_contact *a=&prev->contact[j],*b=&frame->contact[j];
        if (a->active) old_mask|=1u<<j;
        if (a->active && b->active && (a->x!=b->x || a->y!=b->y)) moved=1;
    }
    if (!old_mask && mask) __atomic_store_n(&pkx_press_us,now_us(),__ATOMIC_RELEASE);
    if (moved) __atomic_store_n(&pkx_motion_us,now_us(),__ATOMIC_RELEASE);
    if (old_mask && !mask) __atomic_store_n(&pkx_release_us,now_us(),__ATOMIC_RELEASE);
    *prev=*frame;
    return mask;
}
static void worker(__unused void *arg,__unused wait_result_t res)
{
    struct s3910 *s=&controller;
    struct s3910_frame prev={0}, frame={0}, empty={0};
    unsigned frames=0, errors=0, contacts=0, active=0;
    int rc=-12;
    gpio=ml_io_map(PAGANI_TLMM_GPIO(0),0xa4000);
    if (!gpio) goto done;
    for (unsigned i=0;i<NUM;++i) {
        saved[i]=rd(pin(i),0);
        latch[i]=rd(pin(i),4)&2;
        if (saved[i]==UINT32_MAX) {rc=-19;goto done;}
    }
    rc=power();
    if (rc) goto done;
    rc=start_pins();
    if (rc) goto cleanup;
    s->bus=(struct s3910_bus){NULL,read_spi,write_spi,wait_ms};
    rc=s3910_start(s);
    if (rc) goto cleanup;
    adreno8_say("pagani: S3910 ready v=%u crc=%u max=%u,%u config=%u irq=%u\n",
        s->version,s->crc,s->max_x,s->max_y,s->config_size,get(ATTN));
    uint64_t began=now_us(), last=began, next=began+30000000;
    uint32_t exercise=0;
    /* Physical input only. exercise remains zero. */
    unsigned step=0;
    struct pkx_series motion={0};
    uint32_t guest=0;
    int lab=exercise==1 && PE_parse_boot_argn("pkx_guest",&guest,sizeof guest) && guest==1;
    uint64_t due=began+55000000;
    __atomic_store_n(&pkx_start_ms,(unsigned)(began/1000),__ATOMIC_RELEASE);
#ifdef PAGANI_LANGUAGE
    uint32_t language=0;
    /* An edge pull is the only extra gesture in this profile. */
    unsigned tap=0;
    uint64_t tap_due=began+83000000;
    /* 24B119 Setup measured the center of 简体中文 at 25652/65535
     * after the PingFang overlay. Recheck the entire page before tapping. */
#ifdef PAGANI_KEYS
    const unsigned tap_y=25652;
    const uint64_t language_hash=0x90c17331ef566ef5ULL;
#else
    const unsigned tap_y=(1032u*65535u+1320u)/2640u;
    const uint64_t language_hash=0x8b1aafd0c5e5a155ULL;
#endif
#endif
    for (;;) {
        uint64_t now=now_us();
        if (!get(ATTN)) {
            if (lab) pkx_post_lab(&motion,now,1,0);
#ifdef PAGANI_LANGUAGE
            if (tap==1) hakios_touch_post(HAKIOS_TOUCH_UP,9,32768,tap_y);
            if (language) adreno8_say("pagani: S3910 language cancelled by IRQ\n");
            language=0;
            tap=0;
#endif
            if (exercise==1 && step) {
                hakios_touch_post(HAKIOS_TOUCH_UP,9,32768,65000-(step-1)*800);
                adreno8_say("pagani: S3910 synthetic interrupted\n");
            }
            exercise=0;
            rc=s3910_poll(s,&frame);
            if (rc<0) {
                if (active) active=publish(&prev,&empty);
                if (rc==-104 || ++errors>=5) break;
            } else if (rc==1) {
                active=publish(&prev,&frame);
                ++frames;
                if (active) ++contacts;
                errors=0;
                last=now;
            }
        }
        /* Only on a dedicated test boot, on an untouched screen, with no
         * accounts or network. Stop immediately on any controller IRQ. */
        if (exercise==1 && now>=due && !active && !contacts) {
            if (!step) adreno8_say("pagani: S3910 synthetic begin\n");
            if (!step) __atomic_store_n(&pkx_up_ms,(unsigned)(now/1000),__ATOMIC_RELEASE);
            hakios_touch_post(step==0?HAKIOS_TOUCH_DOWN:step==30?HAKIOS_TOUCH_UP:HAKIOS_TOUCH_MOVE,
                9,32768,65000-step*800);
            due=now+9000;
            if (++step>30) {
                exercise=0;
                adreno8_say("pagani: S3910 synthetic end 31 events\n");
            }
        }
        if (active && now-last>300000) active=publish(&prev,&empty);
#ifdef PAGANI_LANGUAGE
        if (language==1 && step==31 && !active && !contacts && now>=tap_due) {
            if (!tap) {
                uint64_t hash=language_screen();
                if (hash!=language_hash || !get(ATTN)) {
                    adreno8_say("pagani: S3910 language skipped hash=%llx\n",hash);
                    language=0;
                } else {
                    hakios_touch_post(HAKIOS_TOUCH_DOWN,9,32768,tap_y);
                    tap=1;
                    tap_due=now+110000;
                    adreno8_say("pagani: S3910 language row=2 down y=%u\n",tap_y);
                }
            } else {
                hakios_touch_post(HAKIOS_TOUCH_UP,9,32768,tap_y);
                tap=language=0;
                adreno8_say("pagani: S3910 language up\n");
            }
        }
#endif
        if (now>=next) {
            adreno8_say("pagani: S3910 alive frames=%u touches=%u errors=%u irq=%u\n",
                frames,contacts,errors,get(ATTN));
            next=now+30000000;
        }
        if (lab && step==31 && !motion.first.stopped && !motion.late.stopped && !pkx_action.stop && pkx_action.turns<PKX_TURNS)
            pkx_post_lab(&motion,now,contacts||active||!get(ATTN),!errors);
        sleep_ms(active?2:4);
    }
cleanup:
    if (active) publish(&prev,&empty);
    restore();
done:
    adreno8_say("pagani: S3910 stop rc=%d stage=%s detail=%#x cmd=%#x code=%#x frames=%u\n",
        rc,s->stage?s->stage:"setup",s->detail,s->command,s->code,frames);
    thread_terminate(current_thread());
}
void pagani_touch_init(void)
{
    uint32_t ok=0;
    thread_t thread;
    if (!annibale_platform_is_annibale() ||
        !PE_parse_boot_argn("pagani_s3910",&ok,sizeof(ok)) || ok!=1) return;
    if (kernel_thread_start(worker,NULL,&thread)==KERN_SUCCESS) thread_deallocate(thread);
    else adreno8_say("pagani: S3910 thread creation failed\n");
}
