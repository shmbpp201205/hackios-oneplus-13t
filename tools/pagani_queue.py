"""Build the independent Data queue fix only into the temporary PKX110 kernel."""
from pathlib import Path
import shutil


def patch_writer(path, edit):
    anchor = 'extra = q == APFS_SFQ_IP ? w->chunk_count + w->cib_count + 8 : 512;'
    source = Path(__file__).with_suffix('.inc').read_text()
    edit(path, anchor, source + '\n\t\t' + anchor)


def configure(base, tree, edit):
    src = base/'xnu/bsd/miscfs/apfs'
    writer = tree/'apfs_w.c'
    shutil.copyfile(src/'apfs_w.c', writer)
    patch_writer(writer, edit)
    # Compare filesystem call durations with the existing driver and UI timelines.
    # Separate system/data time. No paths, arguments or file contents are collected.
    rw = tree/'apfs_rw.c'
    ro = tree/'apfs_vnops.c'
    shutil.copyfile(src/ro.name, ro)
    decl = 'void pkx_read_time(uint64_t start, unsigned volume);'
    edit(ro, '#include <sys/attr.h>', '#include <sys/attr.h>\nextern '+decl)
    anchor = 'static int\nrw_changed('
    edit(rw, anchor, decl+'''
static uint64_t pkx_queue[16];
#define PKX_ADD(n,v) __atomic_fetch_add(&pkx_queue[n], (uint64_t)(v), __ATOMIC_RELAXED)
void pkx_read_time(uint64_t start, unsigned volume)
{
    uint64_t us = rw_us(start);
    char name[32] = {0};
    proc_selfname(name,sizeof(name));
    unsigned i;
    if (!strcmp(name,"SpringBoard")) i=4;
    else if (!strcmp(name,"Preferences")) i=8;
    else if (!strcmp(name,"iconservicesagent")) i=12;
    else return;
    PKX_ADD(i,1);
    PKX_ADD(i+1+volume,us);
    if (us>=8000) PKX_ADD(i+3,1);
}
static int pkx_queue_info(struct sysctl_oid *oidp, void *arg1, int arg2, struct sysctl_req *req)
{
    (void)oidp; (void)arg1; (void)arg2;
    uint64_t out[16];
    for (unsigned i=0;i<16;i++) out[i]=__atomic_load_n(&pkx_queue[i],__ATOMIC_RELAXED);
    return SYSCTL_OUT(req,out,sizeof(out));
}
SYSCTL_PROC(_kern, OID_AUTO, pkx_queue_info, CTLTYPE_OPAQUE | CTLFLAG_RD | CTLFLAG_LOCKED,
            NULL, 0, pkx_queue_info, "S,pkx_queue_info", "PKX110 commit and read timing");
'''+anchor)
    for path,prefix,volume in [(ro,'apfs_vnop_',0),(rw,'apfs_rw_',1)]:
        for op in ('read','pagein'):
            sig=f'{prefix}{op}(struct vnop_{op}_args *ap)'
            edit(path, 'static int\n'+sig+'\n{', f'''static int pkx_inner_{sig};
static int
{sig}
{{
    uint64_t start = mach_absolute_time();
    int err = pkx_inner_{prefix}{op}(ap);
    pkx_read_time(start,{volume});
    return err;
}}
static int
pkx_inner_{sig}
{{''')
    edit(rw,'rm->rm_commit_now = true;', 'PKX_ADD(0,1);\n\t\trm->rm_commit_now = true;')
    edit(rw,'error = rw_commit(rm, false);\n\t\trw_lock_at(rm, site);',
         'PKX_ADD(1,1);\n\t\terror = rw_commit(rm, false);\n\t\trw_lock_at(rm, site);')
    edit(rw,'rm->rm_commits++;', 'PKX_ADD(2,1);\n\t\trm->rm_commits++;')
    edit(rw,'(void)vnode_iterate(rm->rm_mp, 0, rw_push_cb, NULL);',
         'PKX_ADD(3,1);\n\t\t(void)vnode_iterate(rm->rm_mp, 0, rw_push_cb, NULL);')
