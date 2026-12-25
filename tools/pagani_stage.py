"""Avoid redundant plane preparation on direct, single-plane A830 draws.

Keep validation of every resource and the original indirect/YUV paths.
The normal compute path and all draw and framebuffer barriers are unchanged.
"""
from pathlib import Path
import sys
from pagani_mirror import patch


def air(src):
    draw=src/"air_metal_render_draw.inc"
    bind=src/"air_metal_bind.inc"
    compute=src/"air_metal_dispatch.inc"
    # A draw never borrows this decision from an earlier frame. Changing a
    # slot between draws must immediately re-enable full plane handling.
    code=bind.read_text()
    head=code.index("check_bindings(const struct air_shader_info *info,")
    section=code[head:code.index("\n}",head)]
    if section.count("case AIR_RESOURCE_TEXTURE:")!=1 or "bool member = r->argbuf_set != ~0u;" not in section:
        raise ValueError("Unexpected resource validation path")
    a="         const struct rwa_texture *t = member ? mtexture : bindings->textures[r->index];"
    patch(bind,[
        ("check_bindings(const struct air_shader_info *info,",
         "check_bindings(bool *pkx_planes,const struct air_shader_info *info,"),
        ("         bool stored = r->kind == AIR_RESOURCE_IMAGE;",
         "         bool stored = r->kind == AIR_RESOURCE_IMAGE;\n"
         "         if (pkx_planes && !stored && member) *pkx_planes=true;"),
        (a,a+"""
         if (pkx_planes && !stored && (!t || t->chroma))
            *pkx_planes=true;"""),
        ("static struct pkx_constant_counts pkx_active_counts;",
         "static struct pkx_constant_counts pkx_active_counts;\nstatic uint64_t pkx_checked,pkx_flat;"),
        ("   if (!out || capacity!=5) return;","   if (!out || (capacity!=5 && capacity!=7)) return;"),
        ("   out[4]=pkx_active_counts.failed;", """   out[4]=pkx_active_counts.failed;
   if (capacity==7) {
      out[5]=pkx_checked;
      out[6]=pkx_flat;
   }"""),
        ("   bind_phase_us[phase] += draw_mark() - began;",
         "   if (began) bind_phase_us[phase] += draw_mark() - began;"),
        ("   if (++bind_phase_calls != 512) {","   if (!began) return;\n   if (++bind_phase_calls != 512) {"),
        ("   bind_phase_resources += info->num_resources;","   if (entry) bind_phase_resources += info->num_resources;")])
    patch(compute,[("check_bindings(&compute->info,","check_bindings(NULL,&compute->info,")])
    patch(draw,[
        ("   if (check_bindings(&render->finfo,",
         "   bool pkx_fs=false,pkx_vs=false;\n   if (check_bindings(&pkx_fs,&render->finfo,"),
        ("if (check_bindings(&render->vinfo,","if (check_bindings(&pkx_vs,&render->vinfo,"),
        ("   struct rwa_yuv_key fyuv, vyuv = { 0 };", """   struct rwa_yuv_key fyuv = { 0 }, vyuv = { 0 };
   pkx_checked+=render->generated_vertex ? 1 : 2;
   pkx_flat+=(!pkx_fs)+(!render->generated_vertex && !pkx_vs);"""),
        ("   if (!draw_phase_marks_on)\n      return;","   if (!began || !draw_phase_marks_on)\n      return;"),
        ("   whole += draw_mark() - began;","   if (!began) return;\n   whole += draw_mark() - began;"),
        ("      draw_phase_verts += sc.count;","      if (began) draw_phase_verts += sc.count;")])
    for fn in ("yuv_key_for","rgb2p_prepare_bindings"):
        body=draw.read_text()
        start=body.index("   if (!"+fn+"(&render->finfo,")
        end=body.index("\n      return -1;",start)
        block=body[start:end]
        if block.count("!"+fn+"(")!=2 or block.count("!render->generated_vertex &&")!=1:
            raise ValueError("Unexpected plane preparation")
        new=block.replace("if (!"+fn+"(","if ((pkx_fs && !"+fn+"(")
        new=new.replace("why_size) ||","why_size)) ||").replace(
            "(!render->generated_vertex &&","(!render->generated_vertex && pkx_vs &&")
        if new.count("why_size)) ||")!=1:
            raise ValueError("Unexpected stage guard")
        patch(draw,[(block,new)])


def metal(src):
    patch(src/"annibalemetal_stitch.inc",[
        ("pkx_totals[5]={0}","pkx_totals[7]={0}"),
        ("mesa.pkx_constants(pkx_totals,5);","mesa.pkx_constants(pkx_totals,7);"),
        (r'PKX-FX const l=%llu h=%llu c=%llu b=%llu f=%llu\n',
         r'PKX-FX const l=%llu h=%llu c=%llu b=%llu f=%llu n=%llu s=%llu\n'),
        ("pkx_totals[2],pkx_totals[3],pkx_totals[4]);",
         "pkx_totals[2],pkx_totals[3],pkx_totals[4],pkx_totals[5],pkx_totals[6]);")])


if __name__=="__main__":
    {"air":air,"metal":metal}[sys.argv[1]](Path(sys.argv[2]))
