/* Host only. Use the same writer and deferred I/O as the mounted Data volume. */
#define main wtest_main
#include "apfs-wtest.c"
#undef main
#include <assert.h>

static unsigned syncs;
static unsigned fail_sync;
static int sync_point(void *ctx)
{
    (void)ctx;
    ++syncs;
    return syncs == fail_sync ? EIO : 0;
}

static void boundaries(struct apfs_w *w)
{
    struct apfs_wblk bm = { .dirty = true };
    struct apfs_wblk *slots[832] = {0};
    struct apfs_w probe = *w;
    probe.chunk_bm = slots;
    assert(!apfs_w_queues_full(&probe));
    for (int i=0; i<103; ++i) slots[i] = &bm;
    assert(!apfs_w_queues_full(&probe));
    slots[103] = &bm;
    assert(apfs_w_queues_full(&probe));
    bm.dirty = false;
    assert(!apfs_w_queues_full(&probe));
    probe.fq[0].count = 104;
    assert(apfs_w_queues_full(&probe));
    probe.fq[0].count = 0;
    probe.fq[1].count = 40000;
    assert(apfs_w_queues_full(&probe));
    probe.fq[1].count = 0;
    --probe.block_count;
    assert(apfs_w_queues_full(&probe));
}

int main(int argc, char **argv)
{
    if (argc != 3 || strcmp(argv[1],"compare")) return wtest_main(argc,argv);
    static struct apfs_w w;
    static struct apfs_wvol v;
    assert(!open_w(argv[2],&w));
    struct apfs_spaceman_phys *sm = (void *)w.sm;
    assert(w.chunk_count == 832 && w.cib_count == 7 && w.bs == 4096);
    assert(sm->sm_fq[0].sfq_tree_node_limit == 3 && !w.fq[0].count);
    int old = !!getenv("PKX_BASELINE");
    if (getenv("PKX_FAIL_SYNC")) fail_sync=9; /* before the fifth superblock */
    printf("empty queue full=%d\n",apfs_w_queues_full(&w));
    assert(apfs_w_queues_full(&w) == old);
    if (!old) boundaries(&w);
    w.dev.flush = sync_point;
    apfs_w_set_deferred(&w,true);
    unsigned commits=0, blocks=0;
    for (unsigned i=0; i<512;) {
        assert(!apfs_wvol_open(&w,0,&v));
        do {
            uint64_t id;
            char name[32];
            snprintf(name,sizeof(name),"entry-%04u",i++);
            v.now = 1764400000000000000ULL + i;
            assert(!apfs_fs_create(&v,APFS_ROOT_DIR_INO_NUM,name,0644,&id));
        } while (i%64 && !apfs_w_queues_full(&w));
        assert(!apfs_wvol_flush(&v));
        assert(!apfs_w_commit(&w));
        apfs_wvol_close(&v);
        struct apfs_wiolist *l=apfs_w_take_io(&w);
        assert(l && l->super_from > 0 && l->super_from < l->n);
        blocks += l->n;
        int err=apfs_w_io_write(&w.dev,w.bs,l);
        if (fail_sync && syncs == fail_sync) {
            uint64_t durable=w.durable;
            assert(err==EIO && commits==4 && l->xid>durable);
            apfs_w_io_done(&w,l,err);
            assert(w.durable==durable);
            apfs_w_close(&w);
            close(fd_dev);
            puts("PASS failed pre-superblock flush, durable xid unchanged");
            return 0;
        }
        assert(!err);
        apfs_w_io_done(&w,l,0);
        ++commits;
        assert(syncs == 2 * commits);
    }
    printf("512 creates, sync every 64: commits=%u metadata blocks=%u\n",commits,blocks);
    assert(commits == (old ? 512u : 8u));
    apfs_w_close(&w);
    close(fd_dev);
    return 0;
}
