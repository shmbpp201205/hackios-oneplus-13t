"""Exercise the generated hooks without modifying the staged Mesa sources."""
from pathlib import Path
import subprocess
import sys
import tempfile

from pagani_glide_draw import air


def test(src):
    files={}
    def edit(path,old,new):
        text=files.get(path.name,path.read_text())
        assert text.count(old)==1,(path.name,old)
        files[path.name]=text.replace(old,new)
    air(src,edit)
    state=files['freedreno_state.c']
    draw=files['freedreno_draw.c']
    summary=files['air_metal_state.inc']
    assert draw.count('fd_batch_check_size(batch);')==2
    assert files['air_metal.c'].index('static uint64_t draw_mark(void);') < \
        files['air_metal.c'].index('#include "air_metal_state.inc"')
    def section(text,a,b):
        start=text.index(a)
        return text[start:text.index(b,start)]
    generated=section(state,'extern void pkx_glide_draw_add','#define get_safe')
    for setter in ('fd_set_blend_color','fd_set_vertex_buffers'):
        generated+=section(state,'static void\n'+setter+'(','\n}')+'\n}\n'
    generated+=section(summary,'static struct {\n   unsigned draws','static unsigned\nstate_stage')
    generated+='static void run_diagnostics(struct fd_batch *batch) {\n   static uint64_t fd_draw_call_count;\n'
    generated+=section(draw,'   if (fd_perf_on() && ++fd_draw_call_count','   /* Counted, not timed:')
    generated+=section(draw,'      static uint64_t check_sum, check_worst;','\n   }\n   fd_batch_reference(&batch, NULL);')
    generated+='\n}\n'
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp)
        (root/'glide_setters.inc').write_text(generated)
        exe=root/'test'
        subprocess.run(['clang','-std=c11','-O2','-Wall','-Wextra','-Werror','-Wno-sign-compare',
                        '-fsanitize=address,undefined','-fno-sanitize-recover=all','-I',root,
                        '-o',exe,Path(__file__).with_suffix('.c')],check=True)
        subprocess.run([exe],check=True,timeout=10)


if __name__=='__main__':
    test(Path(sys.argv[1]) if len(sys.argv)>1 else
         Path('/tmp/ios27-24B119/graphics-k90/build/mesa/mesa-26.2.5/src'))
