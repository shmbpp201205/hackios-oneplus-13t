"""Reuse validated offsets on small A830 stages of one immutable draw."""
from pathlib import Path
import sys
from pagani_mirror import patch


def air(src):
    bind=src/"air_metal_bind.inc"
    draw=src/"air_metal_render_draw.inc"
    compute=src/"air_metal_dispatch.inc"
    code=bind.read_text()
    start=code.index("check_bindings(bool *pkx_planes,")
    check=code[start:code.index("\n}",start)]
    for s in ("bool member = r->argbuf_set != ~0u;","direct_buffer_offset(",
              "buffer_offset_ok(","case AIR_RESOURCE_CONSTANT_BUFFER:",
              "if (r->size && b->size - MIN2(b->size, moffset) < r->size)"):
        if check.count(s)!=1:
            raise ValueError("Unexpected check_bindings in "+bind.name)
    text=draw.read_text()
    section=text[text.index("bool pkx_fs=false"):text.index("   draw_phase_add(2, mark);")]
    if section.count("bind_stage(")!=2 or "RWA_LOCKED;" not in text[:text.index(section)] or (
            section.count("check_bindings(")!=2 or "render->filter_count" not in section):
        raise ValueError("Draw stages or lock changed")
    # Both the filter-offset path and indirect argument lookup can take
    # additional steps between validation and binding. Exclude both.
    header=Path(__file__).with_suffix(".h").read_text().replace("#pragma once","")
    a="      bool member = r->argbuf_set != ~0u;"
    b='                moffset ? " after the offset it is bound at" : "", name, r->size);\n            return -1;\n         }'
    patch(bind,[
        ("static int\ncheck_bindings(bool *pkx_planes,",header+
         "\nstatic int\ncheck_bindings(struct pkx_short_stage *short_stage,bool *pkx_planes,"),
        (a,a+"\n      pkx_stage_resource(short_stage,r);"),
        (b,b+"\n         pkx_stage_constant(short_stage,i,b,moffset);"),
        ("static uint64_t pkx_checked,pkx_flat;","static uint64_t pkx_checked,pkx_flat,pkx_short_vs,pkx_short_fs;"),
        ("capacity!=5 && capacity!=7","capacity!=5 && capacity!=7 && capacity!=9"),
        ("   if (capacity==7) {", """   if (capacity==9) {
      out[7]=pkx_short_vs;
      out[8]=pkx_short_fs;
   }
   if (capacity>=7) {""")])
    patch(compute,[("check_bindings(NULL,&compute->info,","check_bindings(NULL,NULL,&compute->info,")])
    patch(draw,[
        ("   bool pkx_fs=false,pkx_vs=false;", """   bool pkx_fs=false,pkx_vs=false;
   struct pkx_short_stage pkx_frag,pkx_vert;
   bool pkx_short_allowed=!began && !render->filter_count && !device->software &&
                          device->ubo_offset_align==64;
   pkx_stage_begin(&pkx_frag,pkx_short_allowed,render->finfo.num_resources,render->finfo.const_win_size);
   if (!render->generated_vertex)
      pkx_stage_begin(&pkx_vert,pkx_short_allowed,render->vinfo.num_resources,render->vinfo.const_win_size);"""),
        ("check_bindings(&pkx_fs,","check_bindings(&pkx_frag,&pkx_fs,"),
        ("check_bindings(&pkx_vs,","check_bindings(&pkx_vert,&pkx_vs,"),
        ("   if (bind_stage(device, MESA_SHADER_FRAGMENT,","""   int pkx_sf=pkx_fs ? 0 : pkx_short_bind(device,MESA_SHADER_FRAGMENT,&render->finfo,
                  &draw->fragment,render->frag_compare_sampler,&pkx_frag,why,why_size);
   if (pkx_sf<0) goto unbind;
   if (pkx_sf>0) pkx_short_fs++;
   if (!pkx_sf && bind_stage(device, MESA_SHADER_FRAGMENT,"""),
        ("   if (!render->generated_vertex &&\n       bind_stage(device, MESA_SHADER_VERTEX,", """   int pkx_sv=(pkx_vs || render->generated_vertex) ? 0 :
       pkx_short_bind(device,MESA_SHADER_VERTEX,&render->vinfo,
                      &draw->vertex,render->vert_compare_sampler,&pkx_vert,why,why_size);
   if (pkx_sv<0) goto unbind;
   if (pkx_sv>0) pkx_short_vs++;
   if (!pkx_sv && !render->generated_vertex &&
       bind_stage(device, MESA_SHADER_VERTEX,""")])


def metal(src):
    patch(src/"annibalemetal_stitch.inc",[
        ("pkx_totals[7]={0}","pkx_totals[9]={0}"),
        ("mesa.pkx_constants(pkx_totals,7);","mesa.pkx_constants(pkx_totals,9);"),
        (r' n=%llu s=%llu\n",',r' n=%llu s=%llu v=%llu p=%llu\n",'),
        ("pkx_totals[5],pkx_totals[6]);","pkx_totals[5],pkx_totals[6],pkx_totals[7],pkx_totals[8]);")])


if __name__=="__main__":
    {"air":air,"metal":metal}[sys.argv[1]](Path(sys.argv[2]))
