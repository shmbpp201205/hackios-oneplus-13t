/* Only called inside the validated Data write branch, on the single EFI
 * mailbox worker. A hint can request a read, never authorize a skip. */
static struct { uint64_t first; uint32_t length, crc; } pkx_recent[4096];
static uint64_t pkx_checked,pkx_equal,pkx_saved,pkx_changed;
static int pkx_check_disabled;
static int pkx_same_data(efi_block_io *bio,uint64_t lba,uint64_t bytes,uint32_t crc)
{
    if (pkx_check_disabled || bytes<4096 || bytes>BLOCK_BUFFER_SIZE/2 || (bytes&4095)) return 0;
    unsigned slot=(unsigned)(lba^(lba>>12))&4095u;
    int recent=pkx_recent[slot].length==bytes && pkx_recent[slot].first==lba;
    int match=recent && pkx_recent[slot].crc==crc;
    pkx_recent[slot].length=(uint32_t)bytes;
    pkx_recent[slot].first=lba;
    pkx_recent[slot].crc=crc;
    if (!match) {pkx_changed+=recent; return 0;}
    /* DMA only to the unused, disjoint upper half of the mailbox. The
     * lower bytes are still the kernel's original request. All prior
     * writes were flushed and verified. Disable after any I/O error. */
    uint8_t *scratch=block_buffer+BLOCK_BUFFER_SIZE/2;
    ++pkx_checked;
    if (EFI_ERROR(bio->read_blocks(bio,bio->media->media_id,lba,bytes,scratch))) {
        pkx_check_disabled=1;
        return -1;
    }
    flush_dcache((uint64_t)(uintptr_t)scratch,(uint64_t)(uintptr_t)scratch+bytes);
    if (memcmp(scratch,block_buffer,(size_t)bytes)) return 0;
    ++pkx_equal;
    pkx_saved+=bytes;
    return 1;
}
