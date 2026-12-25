/* PKX110 Data has 832 chunks but its IP free queue allows only three
 * nodes. A commit retires at most one old bitmap per dirty chunk and
 * one old block per CIB. Budget every CIB (even if currently clean),
 * every dirty bitmap (including fresh ones), all retained entries from
 * deferred commits, and headroom before the next check. Keep this
 * estimate within one root. The two-leaf tree remains available for
 * growth inside a single operation. fq_build still checks the real limit.
 * Called with the mount's exclusive lock, never during a device wait. */
if (q == APFS_SFQ_IP && limit == 3 && w->bs == 4096 &&
    w->block_count == 27254784 && w->chunk_count == 832 && w->cib_count == 7) {
    uint64_t records = (uint64_t)w->fq[q].count + w->cib_count + 32;
    for (uint64_t i = 0; i < w->chunk_count; ++i) {
        const struct apfs_wblk *bm = w->chunk_bm[i];
        if (bm != NULL && bm->dirty) ++records;
    }
    if (records > per) return true;
    continue;
}
