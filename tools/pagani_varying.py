"""Link vertex outputs and fragment inputs before lowering IO, per pipeline."""
from pathlib import Path
import sys
from pagani_mirror import patch


def air(src):
    # Avoid changing the NIR variable debug name or any cache record schema.
    # The program is new in this build. There are no imported binary caches.
    anchor="         add_varying(c, name, slot, air_nir_components(t), node);"
    patch(src/"air_interface.inc",[(anchor,'''      {
         int key=md_key(node,"air.fragment_input");
         if (key<0) key=md_key(node,"air.stage_in");
         const char *semantic=key<0 ? NULL : md_str(node,key+1);
         add_varying(c,semantic && *semantic ? semantic : name,slot,air_nir_components(t),node);
      }''')])
    header=Path(__file__).with_suffix(".h").read_text().replace("#pragma once","")
    marker="struct rwa_render *\nrwa_render_create_linked("
    apply="   if (!lower_rgb2p_outputs(fs, shape, why, why_size)) {"
    patch(src/"air_metal_render_create.inc",[(marker,header+r'''
#include <fcntl.h>
static void
pkx_varying_link(nir_shader *fs,struct air_shader_info *f,const struct air_shader_info *v)
{
    if (!fs || !v->num_varyings || !f->num_varyings) return;
    unsigned char slots[32];
    int change=pkx_varying_map(v->varyings,v->num_varyings,
                              f->varyings,f->num_varyings,VARYING_SLOT_VAR0,slots);
    static unsigned printed;
    const char *client=getprogname();
    int who=!client ? 0 : !strcmp(client,"iconservicesagent") ? 1 :
        !strcmp(client,"SpringBoard") ? 2 : !strcmp(client,"backboardd") ? 3 : 0;
    if (who && change) {
        unsigned bit=change>0?1u:2u;
        if (!(__atomic_fetch_or(&printed,bit,__ATOMIC_RELAXED)&bit)) {
            char line[76];
            int n=snprintf(line,sizeof line,"PKX-ART link %d,%d,%u,%u\n",
                            who,change,v->num_varyings,f->num_varyings);
            int fd=open("/dev/console",O_WRONLY|O_NOCTTY);
            if (fd>=0) {
                if (n>0 && (size_t)n<sizeof line) (void)write(fd,line,n);
                close(fd);
            }
        }
    }
    if (change<=0) return;
    for (unsigned i=0;i<f->num_varyings;i++) {
        struct air_varying *attr=&f->varyings[i];
        attr->slot=VARYING_SLOT_VAR0+slots[attr->slot-VARYING_SLOT_VAR0];
    }
    uint64_t used=fs->info.inputs_read;
    uint64_t updated=used & ~((uint64_t)UINT32_MAX << VARYING_SLOT_VAR0);
    for (unsigned i=0;i<32;i++) {
        if (used & BITFIELD64_BIT(VARYING_SLOT_VAR0+i))
            updated |= BITFIELD64_BIT(VARYING_SLOT_VAR0+slots[i]);
    }
    nir_foreach_shader_in_variable(var,fs) {
        unsigned from=(unsigned)var->data.location-VARYING_SLOT_VAR0;
        if (from<32) var->data.location=VARYING_SLOT_VAR0+slots[from];
    }
    fs->info.inputs_read=updated;
}

'''+marker),
        (apply,'''   if (!render->generated_vertex)
      pkx_varying_link(fs,&render->finfo,&render->vinfo);
'''+apply)])


if __name__=="__main__":
    air(Path(sys.argv[1]))
