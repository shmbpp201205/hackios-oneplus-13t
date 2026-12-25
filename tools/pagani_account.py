"""Observe writes in the working latency profile without changing sync or lock behavior."""
import shutil

def configure(base,tree,edit):
    ap=tree/'apfs_rw.c'
    shutil.copyfile(base/'xnu/bsd/miscfs/apfs/apfs_rw.c',ap)
    edit(ap,'static int rw_commit(struct apfs_rwmount *rm, bool push);','''static uint64_t pkx_io[32];
static int pkx_io_info(struct sysctl_oid *oidp, void *arg1, int arg2, struct sysctl_req *req) {
    (void)oidp; (void)arg1; (void)arg2;
    uint64_t values[32];
    for (unsigned i=0;i<32;i++) values[i]=__atomic_load_n(&pkx_io[i],__ATOMIC_RELAXED);
    return SYSCTL_OUT(req,values,sizeof(values));
}
SYSCTL_PROC(_kern, OID_AUTO, pkx_io_info, CTLTYPE_OPAQUE | CTLFLAG_RD | CTLFLAG_LOCKED,
            NULL, 0, pkx_io_info, "S,pkx_io_info", "PKX110 byte counters");
static int rw_commit(struct apfs_rwmount *rm, bool push);''')
    edit(ap,'l = apfs_w_take_io(&rm->rm_w);','''l = apfs_w_take_io(&rm->rm_w);
    if (l) __atomic_fetch_add(&pkx_io[30],(uint64_t)l->n*rm->rm_w.bs,__ATOMIC_RELAXED);''')
    edit(ap,'rm->rm_commits++;','rm->rm_commits++;\n        __atomic_fetch_add(&pkx_io[29],1,__ATOMIC_RELAXED);')
    edit(ap,'if (uio_offset(uio) > off) {','''if (uio_offset(uio) > off) {
        static const char *const services[]={"cfprefsd","lsd","SpringBoard","backboardd","Preferences","logd","runningboardd",
            "launchd","notifyd","cameracaptured","gpsd","ReportCrash","diagnosticd","analyticsd","iconservicesagent",
            "containermanagerd","mobileassetd","symptomsd","securityd","trustd","duetexpertd","powerd","searchd",
            "installd","mediaserverd","accountsd","corespotlightd","UserEventAgent"};
        char name[32]={0}; proc_selfname(name,sizeof(name));
        unsigned k=0;
        while (k<sizeof(services)/sizeof(services[0]) && strcmp(name,services[k])) ++k;
        __atomic_fetch_add(&pkx_io[k],(uint64_t)(uio_offset(uio)-off),__ATOMIC_RELAXED);''')
    edit(ap,'int error = buf_strategy(node->n_mount->rm_devvp, ap);','''if (!(buf_flags(ap->a_bp)&B_READ))
        __atomic_fetch_add(&pkx_io[31],(uint64_t)buf_count(ap->a_bp),__ATOMIC_RELAXED);
    int error = buf_strategy(node->n_mount->rm_devvp, ap);''')
