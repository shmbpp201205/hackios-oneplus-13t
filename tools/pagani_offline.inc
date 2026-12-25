/* Offline only. No partition handles are exposed by this one-shot image. */
static int verify_volumes(struct ufs_unit *unit)
{
    for (unsigned i=0;i<sizeof(checks)/sizeof(checks[0]);i++) {
        uint32_t lba=checks[i][0], left=checks[i][1], crc=~0u;
        while (left) {
            unsigned n=left>256?256:left;
            if (duet_smc(0x86000007,0,0,0) ||
                ufs_read_blocks(&unit->bio,1,lba,n*4096,ufs_bounce)!=EFI_SUCCESS) return 0;
            const uint64_t *words=(const uint64_t *)ufs_bounce;
            for (unsigned j=0;j<n*512;j++) {
                __asm__(".arch_extension crc\ncrc32x %w0,%w0,%1" : "+r"(crc) : "r"(words[j]));
            }
            left-=n; lba+=n;
        }
        if (~crc!=checks[i][2]) { say("PKX128 bad extent",i); return 0; }
    }
    return 1;
}
static int commit_sector(struct ufs_unit *unit, uint32_t sector, const uint8_t *expected)
{
    uint8_t *b=ufs_bounce;
    memcpy(b,expected,4096);
    pkx_ready=sector;
    int ok=ufs_write_blocks(&unit->bio,1,sector,4096,b)==EFI_SUCCESS &&
           ufs_flush_blocks(&unit->bio)==EFI_SUCCESS;
    pkx_ready=0;
    memset(b,0,4096);
    return ok && ufs_read_blocks(&unit->bio,1,sector,4096,b)==EFI_SUCCESS && bytes_same(b,expected,4096);
}
static void migrate(struct ufs_unit *unit)
{
    if (!verify_volumes(unit)) return;
    if (duet_smc(0x86000007,0,0,0)) return;
    /* Confirm sync support before the first write. */
    pkx_ready=-1;
    int sync_ok=ufs_flush_blocks(&unit->bio)==EFI_SUCCESS;
    pkx_ready=0;
    if (!sync_ok) return;
    if (!commit_sector(unit,124186619,pkx_table) || !commit_sector(unit,124186623,new_backup) ||
        !commit_sector(unit,2,pkx_table) || !commit_sector(unit,1,new_primary)) return;
    for (unsigned i=0;i<8;i++) puts_("PKX128 COMMITTED BOTH GPT COPIES\n");
}
