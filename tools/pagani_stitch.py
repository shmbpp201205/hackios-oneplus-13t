"""Trim repeated bookkeeping in the K90 Metal path.

The OnePlus 13 port observed that the no-request sentinel re-entered
getenv on every draw, and that printing linked graphs walks their entire
object tree. Keep the normal property checks, errors, graph validation,
the explicit trace mode and the asynchronous audit notification.
"""
from pathlib import Path
import sys
from pagani_mirror import patch


def compact(src):
    diag=src/"annibalemetal_diag.inc"
    code=diag.read_text()
    for token in ("int rw_audit_wanted_frame = -1;", "int parsed = -2;",
                  "atomic_load_explicit(&rw_audit_active, memory_order_acquire);",
                  "atomic_compare_exchange_strong_explicit(&rw_audit_wanted_frame,"):
        if code.count(token)!=1:
            raise ValueError("K90 audit state no longer matches the reviewed build")
    a='if (wanted < 0) {\n\t\tconst char *env = getenv("ANNIBALE_AUDIT_FRAME");'
    patch(diag,[(a,a.replace("wanted < 0","wanted == -1"))])
    stitch=src/"annibalemetal_stitch.inc"
    s=stitch.read_text()
    at=s.index("rw_linked_fragment_functions(id descriptor,")
    begin=s.index("\tNSMutableArray *all = [NSMutableArray array];",at)
    end=s.index("\tfor (id function in all) {",begin)
    old=s[begin:end]
    if old.count('addObjectsFromArray:')!=2 or 'unsigned n = 0;' not in old:
        raise ValueError("unexpected linked-function collector")
    # We must keep the two lists in order, including duplicates. Empty
    # stages are common and need no temporary ObjC container at all.
    new='''\tif (linked == nil) return 0;
\tNSArray *pub = [linked functions];
\tNSArray *priv = [linked privateFunctions];
\tif (![pub count] && ![priv count]) return 0;
\tNSMutableArray *all = [NSMutableArray arrayWithCapacity:[pub count] + [priv count]];
\tif (pub) [all addObjectsFromArray:pub];
\tif (priv) [all addObjectsFromArray:priv];
\tunsigned n = 0;
'''
    patch(stitch,[(old,new),
                  ("if (rw_stitch_dumps >= RW_STITCH_DUMPS) {",
                   "if (!rw_log_verbose || rw_stitch_dumps >= RW_STITCH_DUMPS) {")])
    patch(src/"annibalemetal_device.inc",[
        ("\trw_stitch_dump_linked(descriptor);",
         "\tif (rw_log_verbose) rw_stitch_dump_linked(descriptor);")])


if __name__=="__main__":
    compact(Path(sys.argv[1]))
