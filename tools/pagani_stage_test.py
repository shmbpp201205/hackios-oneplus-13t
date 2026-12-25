"""Exercise the patched AIR stage guard against the two actual Mesa scans.

Run by pagani_air.sh while the temporary source edits are in place. No
shader, texture data, Apple SDK or GPU is used by the host executable.
"""
from pathlib import Path
import subprocess
import sys
import tempfile


def function(src, file, name):
    text=(src/f"air_metal_{file}.inc").read_text()
    start=text.index("static bool\n"+name+"(")
    return text[start:text.index("\n}",start)+2]


def guard(src):
    text=(src/"air_metal_bind.inc").read_text()
    first=text.index("      case AIR_RESOURCE_TEXTURE:",text.index("check_bindings(bool *pkx_planes"))
    last="            *pkx_planes=true;"
    end=text.index(last,text.index("const struct rwa_texture *t = member",first))+len(last)
    return text[first:end]


PRE=r"""
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <assert.h>
#include <string.h>
#define RWA_MAX_TEXTURES 32
#define AIR_RESOURCE_TEXTURE 1
#define AIR_RESOURCE_IMAGE 2
#define say snprintf
struct air_resource { unsigned index,kind,unused,argbuf_set,nullable; };
struct air_shader_info { unsigned num_resources;struct air_resource resources[33];const char *entry_point; };
struct rwa_texture {
   bool chroma,yuv_full_range,yuv_bt709,yuv_bt2020;
   struct { unsigned pixel_format; } shape;
};
struct rwa_bindings { unsigned texture_count;struct rwa_texture *textures[32]; };
struct rwa_buffer_bind { struct rwa_texture *t; };
struct rwa_yuv_key { unsigned mask,full_range,bt709,bt2020,p010,rgb2p;uint8_t uv_slot[32]; };
struct result {struct rwa_yuv_key key; unsigned lookups,preps; bool ok; char error[128];};
static struct result out;
static bool fail_args,fail_prepare;
static bool rgb2p_format(unsigned f) { return f==543 || f==544; }
static bool rgb2p_full(unsigned f) { return f==544; }
static bool rgb2p_prepare_sample(struct rwa_texture *t,char *why,size_t n) {
   assert(t && t->chroma && rgb2p_format(t->shape.pixel_format));
   out.preps++;
   if (fail_prepare) snprintf(why,n,"test prepare failure");
   return !fail_prepare;
}
static int member_lookup(const struct air_resource *r,const struct rwa_buffer_bind *table,
                          unsigned count,const char *name,struct rwa_texture **t,char *why,size_t n) {
   assert(name && r->index<count);
   out.lookups++;
   *t=table[r->index].t;
   if (fail_args) snprintf(why,n,"test argument failure");
   return fail_args;
}
#define argbuf_member(r,table,count,name,a,b,t,c,why,n) member_lookup(r,table,count,name,t,why,n)
"""
CHECK=r"""
static int guard(bool *pkx_planes,const struct air_shader_info *info,
                 const struct rwa_bindings *bindings,const struct rwa_buffer_bind *table)
{
   const char *name=info->entry_point;
   char why[256];
   size_t why_size=sizeof why;
   for (unsigned i=0;i<info->num_resources;i++) {
      const struct air_resource *r=&info->resources[i];
      if (r->unused) continue;
      bool member=r->argbuf_set!=~0u;
      struct rwa_texture *mtexture=member && r->index<32 ? table[r->index].t : NULL;
      switch(r->kind) {
"""
POST=r"""
         break;
      }
      }
   }
   return 0;
}
static uint32_t seed=0x13a830;
static uint32_t rnd(void) {
   seed^=seed<<13;seed^=seed>>17;seed^=seed<<5;
   return seed;
}
static struct result run(bool scan,const struct air_shader_info *info,
                         const struct rwa_bindings *b,const struct rwa_buffer_bind *table) {
   memset(&out,0,sizeof out);
   out.ok=!scan || (yuv_key_for(info,b,table,32,&out.key,out.error,sizeof out.error) &&
        rgb2p_prepare_bindings(info,b,table,32,info->entry_point,out.error,sizeof out.error));
   return out;
}
int main(void) {
   unsigned skipped=0,scanned=0,invalid=0,errors=0,uv=0,indirect=0,prep=0,full=0;
   struct rwa_texture ts[6]={
     {0},{true,true,false,false,{504}}, {true,false,true,true,{505}},
     {true,false,false,false,{543}}, {true,false,false,false,{544}}, {false,true,true,true,{544}}
   };
   for (unsigned round=0;round<220000;round++) {
      struct air_shader_info info={.entry_point="test",.num_resources=rnd()%34};
      struct rwa_bindings b={.texture_count=rnd()%33};
      struct rwa_buffer_bind table[32]={0};
      for (unsigned i=0;i<32;i++) {
         b.textures[i]=rnd()%6 ? &ts[(round&1)?0:rnd()%6] : NULL;
         table[i].t=rnd()%3 ? &ts[rnd()%6] : NULL;
      }
      for (unsigned i=0;i<info.num_resources;i++) {
         info.resources[i]=(struct air_resource){rnd()%33,rnd()%3,rnd()%6==0,
                                                rnd()%4 ? ~0u:0,rnd()%7!=0};
      }
      fail_prepare=(rnd()%9==0);
      fail_args=(rnd()%15==0);
      if (round<128) {
         info.num_resources=b.texture_count=32;
         for (unsigned i=0;i<32;i++) {
            info.resources[i]=(struct air_resource){i,AIR_RESOURCE_TEXTURE,0,~0u,0};
            b.textures[i]=&ts[0];
         }
         unsigned slot=round%32;
         if (round<32) b.textures[slot]=&ts[1];
         else if (round<64) { info.resources[slot].argbuf_set=0; table[slot].t=NULL; }
         else if (round<96) b.textures[slot]=&ts[3];
      }
      bool scan=false;
      int status=guard(&scan,&info,&b,table);
      assert(status==guard(NULL,&info,&b,table));
      if (status!=0) { invalid++;continue; }
      if (round<128) assert(scan==(round<96));
      struct result a=run(true,&info,&b,table),c=run(scan,&info,&b,table);
      assert(a.ok==c.ok && a.lookups==c.lookups && a.preps==c.preps);
      assert(!memcmp(&a.key,&c.key,sizeof a.key) && !strcmp(a.error,c.error));
      if (scan) scanned++; else skipped++;
      full+=strstr(a.error,"spare texture slot")!=NULL;
      errors+=!a.ok; indirect+=a.lookups!=0; uv+=a.key.mask!=0; prep+=a.preps!=0;
   }
   assert(skipped>10000 && scanned>10000 && invalid && full>=32 && errors && indirect && uv && prep);
   printf("PASS AIR 220000 stage cases, flat=%u scanned=%u invalid=%u errors=%u indirect=%u UV=%u RGB2P=%u\n",
          skipped,scanned,invalid,errors,indirect,uv,prep);
}
"""


def verify(src):
    source="\n".join([PRE,function(src,"yuv","yuv_key_for"),
                      function(src,"rgb2p","rgb2p_prepare_bindings"),CHECK,guard(src),POST])
    with tempfile.TemporaryDirectory() as name:
        exe=Path(name)/"compare"
        subprocess.run(["clang","-x","c","-std=c11","-O2","-Wall","-Wextra","-Werror",
                        "-fsanitize=address,undefined","-fno-sanitize-recover=all",
                        "-o",exe,"-"],input=source,text=True,check=True)
        subprocess.run([exe],check=True)


if __name__=="__main__":
    verify(Path(sys.argv[1]))
