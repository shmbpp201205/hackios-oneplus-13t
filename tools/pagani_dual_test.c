#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "block_page.h"
#include "pagani_dual_layout.h"
#include "pagani_dual_menu.h"
static int write_cmd(uint32_t lba, unsigned n, unsigned lun, int ready) {
    uint8_t cdb[10]={0x2a,0,lba>>24,lba>>16,lba>>8,lba,0,n>>8,n,0};
    return pkx_cdb(ready,lun,cdb,10,n*4096ULL);
}
int main(void) {
    struct pkx_choice choice={0};
    for(int i=0;i<600;i++) assert(!pkx_choose(&choice,0,0));
    for(int i=0;i<600;i++) assert(!pkx_choose(&choice,0,1));
    for(int i=0;i<39;i++) assert(!pkx_choose(&choice,0,0));
    assert(pkx_choose(&choice,0,0)==1);
    assert(pkx_choose(&choice,0,UINT32_MAX)<0 && pkx_choose(&choice,0x200,1)<0);
    struct loader_block page={.parts=2,.write_part_plus_one=2,.part={
        {.name="darwin",.block_size=4096,.blocks=6291456,.start_lba=90631936},
        {.name="darwin_var",.block_size=4096,.blocks=27254784,.start_lba=96923392}}};
    const uint64_t end=111635595264ULL;
    assert(pkx_data_write(&page,1,0,4096) && pkx_data_write(&page,1,end-4096,4096));
    assert(!pkx_data_write(&page,0,0,4096) && !pkx_data_write(&page,1,end,4096));
    assert(!pkx_data_write(&page,1,1,4096) && !pkx_data_write(&page,1,0,0));
    assert(!pkx_data_write(&page,1,end-4096,8192) && !pkx_data_write(&page,1,4096,UINT64_MAX-4095));
    page.write_part_plus_one=0; assert(!pkx_data_write(&page,1,0,4096));
    page.write_part_plus_one=2;
    for(int i=0;i<2;i++) {
        struct loader_block_part *p=&page.part[i];
#define WRONG(field) do { p->field++; assert(!pkx_layout(&page)); p->field--; } while(0)
        WRONG(lun); WRONG(unit); WRONG(start_lba); WRONG(blocks); WRONG(block_size); WRONG(flags); WRONG(name[4]);
    }
    assert(write_cmd(96923392,1024,0,1) && write_cmd(124178175,1,0,1));
    assert(!write_cmd(96923391,2,0,1) && !write_cmd(124178175,2,0,1));
    assert(!write_cmd(UINT32_MAX,2,0,1) && !write_cmd(96923392,1,1,1) && !write_cmd(96923392,1,0,0));
    puts("PASS button, mailbox, SCSI LUN/size/overflow, read-only system and NVRAM boundaries");
}
