"""Apply the PKX110 two-volume profile only to the temporary XNU source."""
from pathlib import Path
import shutil


def configure(ufs, edit):
    shutil.copyfile(Path(__file__).with_name('pagani_dual_layout.h'), ufs.with_name('pagani_dual_layout.h'))
    for name, value in [('OWN','pkx_layout(ufs_page)'), ('WRITE_FIRST','0ULL'),
                        ('DARWIN_FIRST','PKX_DATA_LBA'), ('DARWIN_BLOCKS','PKX_DATA_BLOCKS'), ('VAR_FIRST','0ULL')]:
        key = '#define UFS_' + name + ' '
        line, = [s for s in ufs.read_text().splitlines() if s.startswith(key)]
        edit(ufs, line, key + value)
    edit(ufs, '#define UFS_PAGE ', '#include "pagani_dual_layout.h"\n#define UFS_PAGE ')
    edit(ufs, 'ufs_parts = ufs_page->parts;', 'if (!pkx_layout(ufs_page)) return;\n\tufs_parts = ufs_page->parts;')
    edit(ufs, 'if (!ufs_ready || ufs_write_part < 0 || part != (uint32_t)ufs_write_part)',
         'if (!ufs_ready || ufs_write_part != 1 || !pkx_data_write(ufs_page, part, offset, len))')
    edit(ufs, 'offset / nbs < UFS_WRITE_FIRST || ', '')
    edit(ufs, 'name, "darwin", 7) != 0', 'name, "darwin_var", 11) != 0')
    edit(ufs, 'ufs_bsize[i] = ufs_page->part[i].block_size;',
         'ufs_bsize[i] = ufs_page->part[i].block_size;\n\t\tif (i == 1) continue; /* only UFS_VAR_MINOR */')
    edit(ufs, 'if (PE_parse_boot_argn("ufs_native", &check, sizeof(check)) && check != 0)',
         'if (ufs_page->native.hc_pa == 0 && check != 0) /* check fixed to zero: mailbox only */')
    src = ufs.read_text()
    a=src.index('/* Only the single read-only DSU')
    b=src.index('pkx_reads.bytes=kalloc_data',a)
    edit(ufs, src[a:b], '/* cache only immutable part zero */\n    if (ufs_buffer_size>=PKX_BLOCK*PKX_SPAN)\n        ')
