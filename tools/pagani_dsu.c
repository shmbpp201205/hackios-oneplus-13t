/* Android 15 PKX110. Use only the DSU installation service, never enable a GSI.
 * Build with the runtime libraries from the target. No Android SDK required.
 * Transaction numbers are checked against the phone's IGsiService$Stub before use. */
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
typedef void B;
extern B *AServiceManager_getService(const char *);
extern B *AIBinder_Class_define(const char *,void*(*)(void*),void(*)(void*),int(*)(B*,unsigned,const B*,B*));
extern bool AIBinder_associateClass(B *, const B *);
extern int AIBinder_prepareTransaction(B *,B **);
extern int AIBinder_transact(B *,unsigned,B **,B **,unsigned);
extern int AParcel_writeString(B *,const char *,int);
extern int AParcel_writeBool(B *,bool);
extern int AParcel_writeInt64(B *,int64_t);
extern int AParcel_writeParcelFileDescriptor(B *,int);
extern int AParcel_readStatusHeader(const B*,B**);
extern bool AStatus_isOk(const B*);
extern int AStatus_getExceptionCode(const B*);
extern int AParcel_readInt32(const B*,int*);
extern void AParcel_delete(B*);
extern void AStatus_delete(B*);
extern int dprintf(int,const char*,...);
extern int strcmp(const char*,const char*);
extern int getuid(void);
extern int open(const char*,int,...);
extern long lseek(int,long,int);
extern long read(int,void*,size_t);
extern int close(int);
extern int ashmem_create_region(const char *,size_t);
extern void *mmap(void *,size_t,int,int,int,long);
extern int __system_property_get(const char*,char*);
extern void _exit(int) __attribute__((noreturn));
static void *make(void *p){return p;}
static void drop(void *p){(void)p;}
static int reject(B*b,unsigned c,const B*p,B*q){(void)b;(void)c;(void)p;(void)q;return -1;}
static B *service;
static const int64_t size=4981485568LL;
static const char dir[]="/data/gsi/dsu/hakios27";
static int fd=-1;
static int ash=-1;
static const long chunk=4194304;
static long nbytes;
static void require(bool ok, int line) {
    if(!ok){dprintf(2,"Stopped on check at line %d\n",line);_exit(1);}
}
#define CHECK(x) require((x),__LINE__)
static int call(unsigned method){
    B *request=NULL,*reply=NULL,*status=NULL;
    CHECK(!AIBinder_prepareTransaction(service,&request));
    switch(method){
        case 7: case 9: case 13: case 14: case 19: case 21: break;
        case 18: CHECK(!AParcel_writeString(request,dir,sizeof(dir)-1));break;
        case 20:
            CHECK(!AParcel_writeString(request,"system",6));
            CHECK(!AParcel_writeInt64(request,size));
            CHECK(!AParcel_writeBool(request,true));break;
        case 3:
            CHECK(ash>=0 && !AParcel_writeParcelFileDescriptor(request,ash));
            CHECK(!AParcel_writeInt64(request,chunk));break;
        case 4:
            CHECK(nbytes>0 && nbytes<=chunk && !AParcel_writeInt64(request,nbytes));break;
        default: _exit(2);
    }
    int err=AIBinder_transact(service,method,&request,&reply,0);
    if(err)dprintf(2,"transaction %u error %d\n",method,err);
    CHECK(!err && reply && !AParcel_readStatusHeader(reply,&status) && status);
    if(!AStatus_isOk(status))dprintf(2,"exception %d\n",AStatus_getExceptionCode(status));
    CHECK(AStatus_isOk(status));
    int result=-1;
    CHECK(!AParcel_readInt32(reply,&result));
    AStatus_delete(status);
    AParcel_delete(reply);
    if(method!=4 || result!=1)dprintf(1,"IGsiService method %u returned %d\n",method,result);
    return result;
}
static void prop(const char *key,const char *expected){
    char s[128]={};
    CHECK(__system_property_get(key,s)>0 && !strcmp(s,expected));
}
__attribute__((used,noreturn)) void run(long *args){
    CHECK(getuid()==0);
    prop("ro.product.model","PKX110");
    prop("ro.build.display.id","PKX110_15.0.2.101(CN01)");
    prop("ro.boot.slot_suffix","_a");
    prop("sys.boot_completed","1");
    B *cls=AIBinder_Class_define("android.gsi.IGsiService",make,drop,reject);
    service=AServiceManager_getService("gsiservice");
    CHECK(cls && service && AIBinder_associateClass(service,cls));
    CHECK(call(7)==0 && call(14)==0 && call(9)==0);
    int installed=call(13);
    if(*args==1)_exit(0);
    CHECK(*args==2 && !strcmp((char*)args[2],"stage-disabled-24B119") && installed==0);
    fd=open("/data/local/tmp/hakios-24B119.apfs",0x20000 /* O_NOFOLLOW */);
    CHECK(fd>=0 && lseek(fd,0,2)==size && lseek(fd,32,0)==32);
    char magic[5]={};
    CHECK(read(fd,magic,4)==4 && !strcmp(magic,"NXSB") && lseek(fd,0,0)==0);
    ash=ashmem_create_region("hakios27",chunk);
    CHECK(ash>=0);
    char *buffer=mmap(NULL,chunk,3,1,ash,0);
    CHECK(buffer!=(void*)-1);
    CHECK(call(18)==0 && call(20)==0 && call(3)==1);
    for(long offset=0;offset<size;offset+=nbytes){
        nbytes=size-offset<chunk?size-offset:chunk;
        long have=0;
        while(have<nbytes){
            long got=read(fd,buffer+have,nbytes-have);
            CHECK(got>0);
            have+=got;
        }
        CHECK(call(4)==1);
        if(!(offset%(128*chunk)) || offset+nbytes==size)dprintf(1,"Committed %ld bytes\n",offset+nbytes);
    }
    CHECK(call(21)==0);
    close(fd);
    CHECK(call(19)==0);
    CHECK(call(7)==0 && call(14)==0 && call(13)==1);
    dprintf(1,"hakios27 staged, disabled\n");
    _exit(0);
}
__asm__(".text\n.global _start\n_start:\nmov x0,sp\nbl run\nbrk #0\n");
