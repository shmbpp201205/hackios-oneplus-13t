"""Bound storage contention without bypassing a flush or acknowledging a pending write."""
import shutil

def configure(base,tree,edit):
    ufs=tree/'ufs.c';fb=tree/'iokit/Kernel/MiniIOMobileFramebuffer.cpp'
    edit(ufs,'static struct pkx_pages pkx_pages;', '''static struct pkx_pages pkx_pages;
static unsigned pkx_readers;
static int pkx_handoff; /* protected by ufs_lock */''')
    edit(ufs,'uint64_t lock_start=mach_absolute_time(), lock_ns;','''__atomic_fetch_add(&pkx_readers,1,__ATOMIC_RELAXED);
    uint64_t lock_start=mach_absolute_time(), lock_ns;''')
    edit(ufs,'absolutetime_to_nanoseconds(mach_absolute_time()-lock_start,&lock_ns);','''__atomic_fetch_sub(&pkx_readers,1,__ATOMIC_RELAXED);
    if (pkx_handoff) { pkx_handoff=0; wakeup(&pkx_handoff); }
    absolutetime_to_nanoseconds(mach_absolute_time()-lock_start,&lock_ns);''')
    edit(ufs,'/* it did not go out after all: UEFI\'s driver must not be asked to ring */','/* it did not go out after all: keep the refusal */')
    edit(ufs,'lck_mtx_lock(&ufs_lock);\n\t\tif (ufshc_list_in()) {\n\t\t\t/* it did not go out after all: keep the refusal */','''lck_mtx_lock(&ufs_lock);
        /* A writer can otherwise reacquire this mutex across the entire
         * checkpoint. Drop only the mailbox lock, once, for a queued read.
         * The write mutex retains the original write order. */
        if (__atomic_load_n(&pkx_readers,__ATOMIC_RELAXED) && !ufs_closing) {
            struct timespec limit={0,350000};
            pkx_handoff=1;
            (void)msleep(&pkx_handoff,&ufs_lock,PRIBIO,"pkx-read",&limit);
            pkx_handoff=0;
        }
        if (ufshc_list_in()) {
            /* it did not go out after all: keep the refusal */''')
    edit(fb,'uint64_t waitedUs = 0;', 'const uint64_t wait_start=mach_absolute_time();')
    edit(fb,'waitedUs < SWAP_NEW_MS * 1000','micros(mach_absolute_time()-wait_start) < SWAP_NEW_MS * 1000')
    edit(fb,'waitedUs += 200;', '/* use elapsed time including preemption */')
    ap=tree/'apfs_rw.c'
    shutil.copyfile(base/'xnu/bsd/miscfs/apfs/apfs_rw.c',ap)
    edit(ap,'#include <kern/thread.h>', '#include <kern/thread.h>\n#include <kern/sched_prim.h>')
    edit(ap,'static int\napfs_rw_fsync(','''/* Slow down repeated synchronous transactions on a saturated volume.
 * No mount or commit lock held across this opportunity to join a group.
 * Each caller still waits on rm_cmtx and observes any failed commit. */
static int pkx_sync_commit(struct apfs_rwmount *rm)
{
    static uint64_t last;
    uint64_t now=mach_absolute_time();
    uint64_t prev=__atomic_exchange_n(&last,now,__ATOMIC_RELAXED);
    if (prev && now>=prev && rw_us(prev)<20000) {
        if (assert_wait_timeout((event_t)&last,THREAD_UNINT,3,NSEC_PER_MSEC)==THREAD_WAITING)
            thread_block(THREAD_CONTINUE_NULL);
    }
    return rw_commit(rm,false);
}

static int
apfs_rw_fsync(''')
    anchor='rm->rm_fsyncs++;\n\t\treturn rw_commit(rm, false);'
    text=ap.read_text();assert text.count(anchor)==2
    ap.write_text(text.replace(anchor,'rm->rm_fsyncs++;\n\t\treturn pkx_sync_commit(rm);'))
    edit(ap,'static int pkx_sync_commit(struct apfs_rwmount *rm)\n{','''/* Keep aggregate counts for system services only. */
static uint64_t pkx_sync_counts[32];
static int pkx_sync_info(struct sysctl_oid *oidp, void *arg1, int arg2, struct sysctl_req *req) {
    (void)oidp; (void)arg1; (void)arg2;
    uint64_t values[32];
    for (unsigned i=0;i<32;i++) values[i]=__atomic_load_n(&pkx_sync_counts[i],__ATOMIC_RELAXED);
    return SYSCTL_OUT(req,values,sizeof(values));
}
SYSCTL_PROC(_kern, OID_AUTO, pkx_sync_info, CTLTYPE_OPAQUE | CTLFLAG_RD | CTLFLAG_LOCKED,
            NULL, 0, pkx_sync_info, "S,pkx_sync_info", "PKX110 group commit counters");
static int pkx_sync_commit(struct apfs_rwmount *rm)
{
    static const char *const services[]={"cfprefsd","lsd","SpringBoard","backboardd","Preferences","logd","runningboardd",
        "launchd","notifyd","cameracaptured","gpsd","ReportCrash","diagnosticd","analyticsd","iconservicesagent",
        "containermanagerd","mobileassetd","symptomsd","securityd","trustd","duetexpertd","powerd","searchd",
        "installd","mediaserverd","accountsd","corespotlightd","UserEventAgent"};
    char name[32]={0}; proc_selfname(name,sizeof(name));
    unsigned k=0;
    while (k<sizeof(services)/sizeof(services[0]) && strcmp(name,services[k])) ++k;
    __atomic_fetch_add(&pkx_sync_counts[k],1,__ATOMIC_RELAXED);''')
    edit(ap,'rm->rm_commits++;','rm->rm_commits++;\n        __atomic_fetch_add(&pkx_sync_counts[29],1,__ATOMIC_RELAXED);')
    edit(ap,'static uint64_t pkx_sync_counts[32];','/* declared before rw_commit */')
    edit(ap,'static int rw_commit(struct apfs_rwmount *rm, bool push);','static uint64_t pkx_sync_counts[32];\nstatic int rw_commit(struct apfs_rwmount *rm, bool push);')
    edit(ap,'l = apfs_w_take_io(&rm->rm_w);','''l = apfs_w_take_io(&rm->rm_w);
    if (l) __atomic_fetch_add(&pkx_sync_counts[30],(uint64_t)l->n*rm->rm_w.bs,__ATOMIC_RELAXED);''')
    edit(ap,'if (prev && now>=prev && rw_us(prev)<20000) {','''if (prev && now>=prev && rw_us(prev)<20000) {
        __atomic_fetch_add(&pkx_sync_counts[31],1,__ATOMIC_RELAXED);''')
