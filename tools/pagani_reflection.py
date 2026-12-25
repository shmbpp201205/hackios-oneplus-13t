"""Backport K90 function metadata to the pinned 24B119 AIR/Metal pair.

Use only the reviewed MIT sources from iola1999/hackios-xnu-userland
e7ff60d7 and iola1999/hackios-xnu-kernel 4224b134. Pipeline changes in the
same revisions are not part of this comparison.
"""
from pathlib import Path
import hashlib
import sys

ROOT=Path(__file__).resolve().parents[1]/"research/20261221"
AIR=ROOT/"iola1999-hackios-xnu-userland-e7ff60d7/tools/mesa/air"
MTL=ROOT/"iola1999-hackios-xnu-kernel-4224b134/tools/userland-driver"


def verified(path,digest):
    data=path.read_bytes()
    if hashlib.sha256(data).hexdigest()!=digest:
        raise ValueError("K90 reference changed: "+str(path))
    return data.decode()


def insert(path,anchor,suffix):
    data=path.read_text()
    if data.count(anchor)!=1 or suffix in data:
        raise ValueError("Unexpected source: "+str(path)+" "+anchor)
    path.write_text(data.replace(anchor,anchor+suffix))


def header(src):
    public=verified(AIR/"air_metal_reflection.h","abbeb8ad84ae808f15d9ca70705ac3b02f481df7782606719b5a795392acd959")
    # No changes to existing RWA type layouts in this revision.
    old=(src/"air_metal_reflection.h").read_text()
    for line in old.splitlines():
        if line and line not in public:
            raise ValueError("RWA signature changed: "+line)
    (src/"air_metal_reflection.h").write_text(public)


def air(src):
    module=verified(AIR/"air_function_reflection.c","b47a675a9fd5e21e0ef9ea90abdede7497435ee63440423489c08bfcddfd7860")
    internal=verified(AIR/"air_reflection.h","c860934f6a336824540b3ef4ce95dd8422e81fd9c260ab4c2f61205181cade0b")
    compute=verified(AIR/"air_metal_compute.inc","2a60ffd4b7c768cf1c850af36ad581ac2294c376b33e8142021300dc55bd7ee3")
    chunk=compute[compute.index("int\nrwa_function_get_reflection("):compute.index("/* Unbound before it is deleted")]
    assert chunk.count("rwa_function_reflection_destroy(")==1
    header(src)
    (src/"air_reflection.h").write_text(internal)
    with (src/"air_reflection.c").open("a") as file:
        file.write("\n"+module+"\n")
    with (src/"air_metal_compute.inc").open("a") as file:
        file.write("\n"+chunk+"\n")


def metal(src):
    fn=verified(MTL/"annibalemetal_function_reflection.inc","e43b895fb94d3a40e1785ec5c8bebc78d0436687c8ddc5b3d460e1833f9f2eba")
    header(src)
    bridge=src/"annibalemetal_mesa.inc"
    exports=("function_get_reflection","function_reflection_destroy")
    insert(bridge,"\t__typeof__(&rwa_render_get_reflection) render_get_reflection;",
           "".join(f"\n\t__typeof__(&rwa_{s}) {s};" for s in exports))
    insert(bridge,'\t*(void **)&mesa.render_get_reflection = dlsym(mesa.handle, "rwa_render_get_reflection");',
           "".join(f'\n\t*(void **)&mesa.{s} = dlsym(mesa.handle, "rwa_{s}");' for s in exports))
    main=src/"annibalemetal.m"
    insert(main,"static void ensure_function_encoder(void);","\nstatic void ensure_function_reflection(void);")
    insert(main,"\tensure_function_encoder();","\n\tensure_function_reflection();")
    insert(main,'#include "annibalemetal_reflection.inc"','\n#include "annibalemetal_function_reflection.inc"')
    (src/"annibalemetal_function_reflection.inc").write_text(fn)


if __name__=="__main__":
    {"air":air,"metal":metal}[sys.argv[1]](Path(sys.argv[2]))
