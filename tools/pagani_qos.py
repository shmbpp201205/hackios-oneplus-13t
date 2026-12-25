"""Prioritize only the display compositor's driver-owned completion work.

The OnePlus 13 port uses this distinction for UI completion. Preserve the
caller's completion queue, FIFO ordering, event waits, GPU fences and writeback.
No worker or application-wide scheduling policy is changed.
"""
from pathlib import Path
import sys


def apply(src):
    command = src / "annibalemetal_commandbuffer.inc"
    completion = src / "annibalemetal_completion.inc"
    submit = src / "annibalemetal_commandbuffer_submit.inc"
    files = {p: p.read_text() for p in (command, completion, submit)}
    # Validate the selected-queue branch as well as the sites we edit.
    if files[completion].count(
        "dispatch_async(queue != nil ? queue : rw_handler_queue(), ^{"
    ) != 1:
        raise ValueError("Review application-selected completion queue delivery")

    def edit(path, before, after):
        if files[path].count(before) != 1:
            raise ValueError(f"Unexpected QoS source in {path.name}: {before}")
        files[path] = files[path].replace(before, after)

    edit(command, "#include <pthread.h>",
         "#include <pthread.h>\n#include <dispatch/dispatch.h>\n"
         '#include <sys/qos.h>\n#include "pagani_qos.h"')
    for path, label in ((submit, "eventwait"), (completion, "handlers")):
        edit(path, f'dispatch_queue_create("annibale.metal.{label}", DISPATCH_QUEUE_SERIAL)',
             f'pkx_ui_serial("annibale.metal.{label}")')
    edit(completion, '\tpthread_setname_np("annibale.metal.completion");',
         '\tpthread_setname_np("annibale.metal.completion");\n'
         "\tpkx_ui_completion_qos();")
    # Finish all anchor checks before modifying any staged source.
    for path, content in files.items():
        path.write_text(content)
    (src / "pagani_qos.h").write_bytes(Path(__file__).with_suffix(".h").read_bytes())


if __name__ == "__main__":
    apply(Path(sys.argv[1]))
