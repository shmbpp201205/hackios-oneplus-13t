"""Avoid string formatting on successful AIR binds in the PKX110 renderer.

Based on the performance observation of the OnePlus 13 port. Compare the
patched check directly with the pinned K90 version, including error text.
"""
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
from pagani_mirror import patch


def body(src):
    begin=src.index("static int\nbuffer_offset_ok(")
    return src[begin:src.index("\n}",begin)+2]


def verify(old,new):
    head=r'''
#include <stdio.h>
#include <assert.h>
#include <string.h>
#include <stdint.h>
#define AIR_RESOURCE_DEVICE_BUFFER 2
struct rwa_device {unsigned ssbo_offset_align;};
struct air_resource {unsigned kind,index,argbuf_id,argbuf_set;};
struct rwa_buffer {size_t size;};
#define say snprintf
'''
    comparison=r'''
int main(void)
{
    char big[500];
    memset(big,'a',sizeof big-1); big[sizeof big-1]='\0';
    unsigned tests=0;
    for (unsigned kind=1;kind<=2;kind++)
    for (unsigned align=1;align<=256;align*=2)
    for (unsigned id=0;id<4;id++)
    for (unsigned limit=0;limit<=4;limit++) {
        struct rwa_device d={align};
        struct air_resource r={kind,24,3007,12};
        struct rwa_buffer b={257};
        size_t capacity=(size_t[]){0,1,13,160,800}[limit];
        const char *member=id==0?NULL:id==1?"sample":id==2?"":big;
        const char *name=id==0?big:"vertex";
        for (size_t i=0;i<265;i++) {
            size_t off=i<264 ? i : SIZE_MAX;
            char a[800]={0},c[800]={0},what[192];
            if (member)
                snprintf(what,sizeof what,"the buffer encoded at id %u of the argument buffer at "
                         "Metal buffer index %u (member `%s`)",r.argbuf_id,r.argbuf_set,member);
            else snprintf(what,96,"buffer %u of %s",r.index,name);
            int expected=original(&d,&r,&b,off,name,what,a,capacity);
            int actual=buffer_offset_ok(&d,&r,&b,off,name,member,c,capacity);
            assert(actual==expected && !memcmp(a,c,sizeof a));
            tests++;
        }
    }
    printf("PASS %u staged AIR offset checks including bounds, alignment and diagnostics\n",tests);
}
'''
    with tempfile.TemporaryDirectory() as temp:
        exe=Path(temp)/"compare"
        code=head+old.replace("buffer_offset_ok(","original(")+"\n"+new+"\n"+comparison
        subprocess.run(["clang","-std=c11","-Wall","-Wextra","-Werror","-O2",
                        "-x","c","-","-o",exe],input=code.encode(),check=True)
        subprocess.run([exe],check=True)


def apply(directory):
    args=directory/"air_metal_argbuf.inc"
    bind=directory/"air_metal_bind.inc"
    draw=directory/"air_metal_render_draw.inc"
    for path,digest in [(args,"3250464842a7a87f9d3086f9fc6ac0d910364fa7aeb2cfe32c991181a00f9290"),
                        (bind,"5fd1aaa88a280f445cfb3b2b011e15ff08b54aabe0d31a2d4c007c7ae1f8dd74")]:
        if hashlib.sha256(path.read_bytes()).hexdigest()!=digest:
            raise ValueError("unexpected AIR base in "+path.name)
    old=body(args.read_text())
    new=old.replace("const char *what,","const char *member,").replace(
        "   if (offset > b->size) {",r'''   const int beyond=offset>b->size;
   if (!beyond && (r->kind!=AIR_RESOURCE_DEVICE_BUFFER ||
                   !(offset % device->ssbo_offset_align))) return 0;
   char what[192];
   if (!member)
      snprintf(what,96,"buffer %u of %s",r->index,name);
   else
      snprintf(what,sizeof what,"the buffer encoded at id %u of the argument buffer at "
               "Metal buffer index %u (member `%s`)",r->argbuf_id,r->argbuf_set,member);
   if (beyond) {''')
    verify(old,new)
    text=args.read_text()
    start=text.index("      char what[192];")
    end=text.index("      if (buffer_offset_ok(sl->buffer",start)
    patch(args,[(old,new),(text[start:end],""),
                ("sl->offset, name, what, why,","sl->offset, name, member, why,")])
    patch(bind,[("            char what[96];\n\n            if (direct_buffer_offset(",
                 "            if (direct_buffer_offset("),
                ('            snprintf(what, sizeof(what), "buffer %u of %s", r->index, name);\n',""),
                ("moffset, name, what, why, why_size)","moffset, name, NULL, why, why_size)")])
    # Use a bounded table. If a future ABI allows more attachments, fall
    # through to the original message generator for those indices.
    labels=", ".join(f'"colour attachment {i}"' for i in range(8))
    patch(draw,[('      snprintf(what, sizeof(what), "colour attachment %u", i);\n'
                 '      if (!attachment_shape_fits(t, samples, what, why, why_size))',
                 f'      static const char *const pkx_label[] = {{ {labels} }};\n'
                 '      if (i >= 8) snprintf(what, sizeof(what), "colour attachment %u", i);\n'
                 '      if (!attachment_shape_fits(t, samples, i < 8 ? pkx_label[i] : what, why, why_size))')])


if __name__=="__main__":
    apply(Path(sys.argv[1]))
