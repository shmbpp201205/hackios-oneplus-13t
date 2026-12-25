"""Batch guarded reads of unchanged no-copy texture sources."""
from pathlib import Path
import sys


def air(path):
    text=path.read_text()
    pos=text.index("static bool\nmirror_read(")
    last=text.index("/* Internal AIR ownership",pos)
    assert 'vm_read_overwrite(' in text[pos:last] and text[pos:last].count("static bool")==1
    end=text.index("}\n",text.index("   *hash = h;",pos))+2
    assert end<last
    body=Path(__file__).with_suffix(".h").read_text().replace('#pragma once','')
    path.write_text(text[:pos]+body+'''
static bool
mirror_read(const char *from, size_t size, uint64_t *hash, char *into)
{
   return pkx_read_mirror(from,size,hash,into);
}
'''+text[end:])


if __name__=='__main__':
    air(Path(sys.argv[1]))
