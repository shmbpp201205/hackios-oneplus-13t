#include <stdint.h>
#include <string.h>
#include <assert.h>
#include <stdio.h>
#define BLOCK_BUFFER_SIZE (4u<<20)
#define EFI_ERROR(s) ((s)!=0)
static uint8_t block_buffer[BLOCK_BUFFER_SIZE], disk[BLOCK_BUFFER_SIZE];
static int fail;
typedef struct bio efi_block_io;
struct media {unsigned media_id;};
struct bio {struct media *media; int (*read_blocks)(efi_block_io*,unsigned,uint64_t,uint64_t,uint8_t*);};
static void flush_dcache(uint64_t a,uint64_t b){assert(b>a);}
static int rd(efi_block_io *b,unsigned id,uint64_t l,uint64_t n,uint8_t *p){
    assert(id==b->media->media_id && p>=block_buffer+n && p+n<=block_buffer+sizeof(block_buffer));
    assert(l*4096+n<=sizeof disk); memcpy(p,disk+4096*l,n); return fail;
}
#include "pagani_same.inc"
int main(void){
 struct media m={1};efi_block_io b={&m,rd};
 assert(!pkx_same_data(&b,0,0,0));assert(!pkx_same_data(&b,0,4097,0));
 assert(!pkx_same_data(&b,0,(2u<<20)+4096,0));
 assert(!pkx_same_data(&b,0,2u<<20,0));assert(pkx_same_data(&b,0,2u<<20,0)==1);
 disk[17000]=9;assert(!pkx_same_data(&b,0,2u<<20,0));assert(!block_buffer[17000]);
 unsigned r=53;
 for(unsigned j=0;j<30000;j++){
   r=r*1664525u+1013904223u;unsigned l=(r>>9)%128,n=4096*(1+(r%12));
   memcpy(block_buffer,disk+l*4096,n); if (j%3) block_buffer[r%n]^=5;
   int eq=!memcmp(block_buffer,disk+l*4096,n);
   int skip=pkx_same_data(&b,l,n,0); /* force every CRC to collide */
   assert(!skip || eq); if (!skip) memcpy(disk+l*4096,block_buffer,n);
 }
 fail=1;assert(!pkx_same_data(&b,855,4096,55));assert(pkx_same_data(&b,855,4096,55)==-1);
 assert(!pkx_same_data(&b,855,4096,55));assert(pkx_check_disabled);
 printf("PASS 30000 overlapping writes, forced CRC collisions, bounds and read failure, equal=%llu\n",(unsigned long long)pkx_equal);
}
