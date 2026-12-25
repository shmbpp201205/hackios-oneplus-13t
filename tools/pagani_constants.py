"""Balance per-stage folded constant storage on the A830 hardware path.

The OnePlus 13 port highlighted the lifetime gap in K90's render cleanup.
The pinned Freedreno A8xx target uploads user bytes on set_constant_buffer.
No command, state binding or pending resource is removed from the driver.
"""
from pathlib import Path
import hashlib
import sys
from pagani_mirror import patch


def air(src):
    bind=src/"air_metal_bind.inc"
    draw=src/"air_metal_render_draw.inc"
    dispatch=src/"air_metal_dispatch.inc"
    state=src.parents[1]/"gallium/drivers/freedreno/freedreno_state.c"
    for path,expected in (
        (state,"2587bdf7f23c359a574a0a0aad6d75fc559a6387ab7f90018568bc90ef4bdc81"),
        (dispatch,"727a53d8ecc94453754bdb606b74f0deab9c3619f08656f58829354cdea2ed32")):
        if hashlib.sha256(path.read_bytes()).hexdigest()!=expected:
            raise ValueError("Review constant upload lifetime for "+path.name)
    text=draw.read_text()
    region=text[text.index("struct rwa_bound fbound = { 0 }, vbound = { 0 };"):]
    leading=region[:region.index("\nunbind:\n")]
    if (leading.count("bind_stage(")!=2 or "return " in leading or
        "unbind_stage(" in region or text.count("goto unbind;")!=leading.count("goto unbind;") or
        "RWA_LOCKED;" not in text[:text.index(leading)]):
        raise ValueError("Unrecognized render cleanup path")
    header=Path(__file__).with_suffix(".h").read_text().replace("#pragma once","")
    counts=r'''
static struct pkx_constant_counts pkx_active_counts;
void rwa_pkx_constants(uint64_t *out,unsigned capacity);
void
rwa_pkx_constants(uint64_t *out,unsigned capacity)
{
   if (!out || capacity!=5) return;
   RWA_LOCKED;
   out[0]=pkx_active_counts.local;
   out[1]=pkx_active_counts.heap;
   out[2]=pkx_active_counts.closed;
   out[3]=pkx_active_counts.bytes;
   out[4]=pkx_active_counts.failed;
}
'''
    patch(bind,[
        ("struct rwa_bound {",header+counts+"\nstruct rwa_bound {"),
        ("   void *const_win;\n};","   void *const_win;\n   struct pkx_constants pkx_window;\n};"),
        ("      bound->const_win = calloc(1, info->const_win_size);",
         "      bound->const_win = pkx_constant_alloc(&bound->pkx_window,info->const_win_size,&pkx_active_counts);"),
        ("unbind_stage(struct rwa_device *device, mesa_shader_stage stage,\n"
         "             const struct rwa_bound *bound)",
         "unbind_stage(struct rwa_device *device, mesa_shader_stage stage,\n"
         "             struct rwa_bound *bound)"),
        ("   free(bound->const_win);",
         "   pkx_constant_close(&bound->pkx_window,&pkx_active_counts);\n   bound->const_win=NULL;")])
    patch(draw,[("\nunbind:\n   /* The framebuffer,",'''
unbind:
   pkx_constant_close(&vbound.pkx_window,&pkx_active_counts);
   pkx_constant_close(&fbound.pkx_window,&pkx_active_counts);
   /* The framebuffer,''')])
    patch(dispatch,[("name, &bound, why, why_size) != 0)\n      return -1;",
                     """name, &bound, why, why_size) != 0) {
      pkx_constant_close(&bound.pkx_window,&pkx_active_counts);
      return -1;
   }""")])


def metal(src):
    a='    void (*pkx_retained)(struct rwa_texture *,const void *,size_t);'
    b='    *(void **)&mesa.pkx_retained=dlsym(mesa.handle,"rwa_pkx_retained");'
    patch(src/"annibalemetal_mesa.inc",[
        (a,a+'\n    void (*pkx_constants)(uint64_t *,unsigned);'),
        (b,b+'\n    *(void **)&mesa.pkx_constants=dlsym(mesa.handle,"rwa_pkx_constants");')])
    anchor="static void pkx_scope_report(void)\n{"
    patch(src/"annibalemetal_stitch.inc",[
        (anchor,anchor+'''
    uint64_t pkx_totals[5]={0};
    if (mesa.pkx_constants) mesa.pkx_constants(pkx_totals,5);'''),
        ("    if (fd<0) return;\n    for (unsigned i=0;i<3;i++) {",r'''    if (fd<0) return;
    if (mesa.pkx_constants) {
        char text[160];
        int n=snprintf(text,sizeof text,"PKX-FX const l=%llu h=%llu c=%llu b=%llu f=%llu\n",
            pkx_totals[0],pkx_totals[1],pkx_totals[2],pkx_totals[3],pkx_totals[4]);
        if (n>0 && n<(int)sizeof text) (void)write(fd,text,(size_t)n);
    }
    for (unsigned i=0;i<3;i++) {''')])


if __name__=="__main__":
    {"air":air,"metal":metal}[sys.argv[1]](Path(sys.argv[2]))
