/* Use real GPT entries, real APFS headers and the EFI discovery code on host files. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "efi.h"
#include "block_page.h"
#include "pagani_dual_layout.h"
static struct loader_block block_shared;
static uint8_t pkx_table[4096],block_buffer[4096] __attribute__((aligned(16)));
static efi_block_io bios[2],*block_bios[2];
static efi_block_media media[2];
static efi_partition_info info[2];
static unsigned char path[]={3,25,6,0,0,0,4,1,42,0};
static const efi_guid part_guid=EFI_PARTITION_INFO_GUID,blk_guid=EFI_BLOCK_IO_GUID,dp_guid=EFI_DEVICE_PATH_GUID;
static int block_write_requested=1,block_write_part,block_dsu_part,accepted,duplicate,damage;
static FILE *disks[2];
static void block_keep_last(void) { assert(block_shared.parts<=2); }
static void ufs_name(const efi_partition_info *p,char *out,unsigned n) {
    for(unsigned i=0;i<n && i<36;i++) out[i]=p->name[i];
}
static efi_status locate(int t,const efi_guid *g,void *key,uint64_t *count,efi_handle **handles) {
    static efi_handle list[]={bios+1,bios,bios};
    assert(t==ByProtocol && g==&part_guid && !key);
    *count=2+duplicate; *handles=list; return 0;
}
static efi_status protocol(efi_handle h,const efi_guid *g,void **res) {
    if (g==&part_guid) *res=&info[(efi_block_io *)h-bios];
    else if (g==&blk_guid) *res=h;
    else { assert(g==&dp_guid); *res=path; }
    return 0;
}
static efi_status read_block(efi_block_io *bio,uint32_t id,uint64_t lba,uint64_t n,void *dest) {
    FILE *f=disks[bio-bios]; rewind(f);
    assert(!id && !lba && n==4096 && fread(dest,1,n,f)==n);
    if (damage && bio==bios+1) ((uint8_t*)dest)[32]^=1;
    return 0;
}
static void discover(void) {
    efi_boot_services services={.handle_protocol=protocol,.locate_handle_buffer=locate},*BS=&services;
    efi_handle *handles;
    uint64_t count;
    accepted=0;
    memset(&block_shared,0,sizeof(block_shared));
#include "pagani_dual_storage.inc"
    accepted=1;
}
int main(int argc,char **argv) {
    assert(argc==3 && fread(pkx_table,1,4096,stdin)==4096);
    for(unsigned i=0;i<2;i++) {
        disks[i]=fopen(argv[i+1],"rb"); assert(disks[i]);
        memcpy(&info[i].type_guid,pkx_table+(15+i)*128,128); info[i].type=2;
        bios[i].media=&media[i]; bios[i].read_blocks=read_block;
        media[i].last_block=info[i].end_lba-info[i].start_lba; media[i].logical=1; media[i].block_size=4096;
    }
    discover(); assert(accepted && block_write_part==1 && block_bios[0]==bios && block_bios[1]==bios+1);
    damage=1; discover(); assert(!accepted); damage=0;
    duplicate=1; discover(); assert(!accepted); duplicate=0;
    path[5]=1; discover(); assert(!accepted); path[5]=0;
    info[1].unique_guid.a^=1; discover(); assert(!accepted); info[1].unique_guid.a^=1;
    media[1].read_only=1; discover(); assert(!accepted);
    block_write_requested=0; discover(); assert(accepted && block_write_part==-1);
    puts("PASS real APFS superblocks, reversed EFI handles, bad NXSB/GUID/LUN, duplicate and read-only rejection");
}
