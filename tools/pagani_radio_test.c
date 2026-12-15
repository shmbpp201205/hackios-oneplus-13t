/* Exercise the shared MHI state machine against memory, without a phone. */
#include "pagani_radio_layout.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static uint32_t regs[1024];
static uint32_t read32(void *p, uint32_t off) {
    (void)p;
    assert(off < sizeof(regs) && off%4 == 0);
    return regs[off/4];
}
static void write32(void *p, uint32_t off, uint32_t value) {
    (void)p;
    assert(off < sizeof(regs) && off%4 == 0);
    regs[off/4]=value;
}
int main(int argc,char **argv) {
    MhiBhieEntry table[13];
    uint64_t pages[PKX_SEGS];
    for(unsigned n=0;n<PKX_SEGS;n++) pages[n]=0x120000000ULL+n*0x100000;
    assert(!pagani_peach_vectors(table,12,pages,14,PKX_AMSS));
    assert(!pagani_peach_vectors(table,13,pages,14,6840384));
    assert(!pagani_peach_vectors(table,13,pages,13,PKX_AMSS));
    assert(pagani_peach_vectors(table,13,pages,14,PKX_AMSS)==13);
    unsigned total=PKX_SEGMENT;
    for (unsigned i=0;i<13;i++) {
        assert(table[i].address==pages[i+1] && table[i].size<=PKX_SEGMENT);
        total+=table[i].size;
    }
    assert(total==PKX_AMSS);
    pages[3]=pages[4];
    assert(!pagani_peach_vectors(table,13,pages,14,PKX_AMSS));
    MhiBoot m;
    MhiIo io={read32,write32,NULL,sizeof(regs)};
    write32(NULL,MHI_BHIOFF,0x100);
    write32(NULL,MHI_BHIEOFF,0x300);
    assert(mhi_boot_open(&m,&io)==0);
    assert(mhi_boot_begin(&m,0,pages[0],PKX_SEGMENT,0x140000000ULL,sizeof(table),8)==MhiSblLoading);
    write32(NULL,0x100+MHI_BHI_STATUS,(uint32_t)MHI_XFER_SUCCESS<<30);
    write32(NULL,MHI_STATUS,MHI_STATUS_READY);
    assert(mhi_boot_step(&m)==MhiNeedContexts);
    write32(NULL,0x100+MHI_BHI_EXECENV,MhiEeSbl);
    assert(mhi_boot_contexts_done(&m)==MhiImageLoading);
    assert(read32(NULL,0x300+MHI_BHIE_TXVECSIZE)==sizeof(table));
    write32(NULL,0x300+MHI_BHIE_TXVECSTATUS,((uint32_t)MHI_XFER_SUCCESS<<30)|8);
    assert(mhi_boot_step(&m)==MhiImageLoading);
    write32(NULL,0x300+MHI_BHIE_TXVECSTATUS,((uint32_t)MHI_XFER_SUCCESS<<30)|9);
    assert(mhi_boot_step(&m)==MhiWaitMission);
    MhiBoot fail=m;
    assert(mhi_boot_timeout(&fail)==MhiFailed && fail.error==MhiErrTimeout);
    write32(NULL,0x100+MHI_BHI_EXECENV,MhiEeAmss);
    assert(mhi_boot_step(&m)==MhiDone);
    printf("Peach mock transport OK. BHI %u, BHIe 13 vectors, final %llu, total %u\n",
           PKX_SEGMENT,(unsigned long long)table[12].size,total);
    assert(argc>1);
    for(int i=1;i<argc;i++) {
        uint8_t data[65537];
        FILE *f=fopen(argv[i],"rb");
        assert(f);
        unsigned n=fread(data,1,sizeof(data),f);
        fclose(f);
        if (!pagani_ganges_nvm(data,n)) {fprintf(stderr,"NVM layout mismatch %s\n",argv[i]);return 2;}
        for(unsigned len=0;len<n;len++) assert(!pagani_ganges_nvm(data,len));
        data[6]=data[7]=255;
        assert(!pagani_ganges_nvm(data,n));
    }
    printf("Ganges checked %d NVM layouts and rejection of truncated files\n",argc-1);
    return 0;
}
