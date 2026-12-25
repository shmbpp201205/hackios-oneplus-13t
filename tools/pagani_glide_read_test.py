"""Compile the generated comparison and serial recheck with host VM mocks."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import pagani_batch, pagani_glide_read, pagani_mirror, pagani_ownership
import pagani_refresh, pagani_retained, pagani_slab, pagani_slices, pagani_staging, pagani_stream


def test(src):
    tools=Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory() as temp:
        root=Path(temp)
        air=root/'compiler/air'
        air.mkdir(parents=True)
        tex=air/'air_metal_texture.inc'
        for f in (tex,air/'air_metal_resource_private.h'):
            shutil.copyfile(src/f.relative_to(root),f)
        pagani_refresh.air(tex,True)
        for step in (pagani_mirror,pagani_staging,pagani_ownership,pagani_stream,
                     pagani_retained,pagani_slab):
            step.air(tex)
        pagani_batch.air(tex,3)
        pagani_slices.air(tex)
        def edit(path,before,after):
            text=path.read_text()
            assert text.count(before)==1,before
            path.write_text(text.replace(before,after))
        pagani_glide_read.air(root,edit)
        text=tex.read_text()
        code=text[text.index('#define PKX_MIRROR_CHUNK (32u*1024u)'):text.index('static bool\nmirror_read(')]
        (root/'read.inc').write_text(code.replace('#include <dispatch/dispatch.h>',''))
        start=text.index('   uint64_t pull_start=stats')
        end=text.index('   for (unsigned i=0; i<n; i++) {',text.index('   if (stats) stats[5]+=',start))
        (root/'pull.inc').write_text(text[start:end])
        exe=root/'read'
        subprocess.run(['clang','-std=c11','-O2','-Wall','-Wextra','-Werror','-pthread',
                        '-fsanitize=address,undefined','-fno-sanitize-recover=all',
                        '-I',src,'-I',root,'-o',exe,tools/'pagani_glide_read_test.c'],check=True)
        subprocess.run([exe],check=True,timeout=30)


if __name__=='__main__':
    test(Path(sys.argv[1]) if len(sys.argv)>1 else
         Path('/tmp/ios27-24B119/graphics-k90/build/mesa/mesa-26.2.5/src'))
