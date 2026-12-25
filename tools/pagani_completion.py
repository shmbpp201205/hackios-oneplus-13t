"""Keep completion callbacks in FIFO order and remove per-draw diagnostics
from normal presentation. Based on the OnePlus 13 port's command buffer work.
No change to application queues, writeback, waits, error delivery or fences.
"""
from pathlib import Path
import sys
from pagani_mirror import patch


def apply(src):
    cb=src/"annibalemetal_commandbuffer.inc"
    submit=src/"annibalemetal_commandbuffer_submit.inc"
    done=src/"annibalemetal_completion.inc"
    encode=src/"annibalemetal_renderencoder.inc"
    s=done.read_text()
    if (s.count("rw_completion_head")!=7 or s.count("rw_completion_tail")!=4
        or s.count("pthread_create(&thread, NULL, rw_completion_main, NULL)")!=1
        or "struct rw_completion *item = calloc(1, sizeof(*item));" not in s):
        raise ValueError("Review completion queue access and single-consumer invariant")
    start=s.index("\t\titem = rw_completion_head;")
    end=s.index("\n\t}",s.index("\t\tfree(item);",start))
    original=s[start:end]
    call="\t\t\t[item->buffer annibaleCompleteWithFence:item->fence commit:item->commit queued:item->queued_us];"
    if original.count(call)!=1 or original.count("pthread_mutex_unlock")!=2:
        raise ValueError("Unexpected completion worker")
    header=Path(__file__).with_suffix(".h").read_text().replace("#pragma once","")
    patch(done,[
        ("static pthread_t rw_completion_tid;",header+"\nstatic pthread_t rw_completion_tid;"),
        (original,"""\t\titem = pkx_completion_take(&rw_completion_head,&rw_completion_tail);
\t\tpthread_mutex_unlock(&rw_completion_lock);
\t\twhile (item) {
\t\t\tstruct rw_completion *next = item->next;
\t\t\t@autoreleasepool {
\t"""+call+"""
\t\t\t\t[item->buffer release];
\t\t\t}
\t\t\tfree(item);
\t\t\titem = next;
\t\t}"""),
        ("if (!wait_failed && probe_budget < 128) {",
         "if (rw_log_verbose && !wait_failed && probe_budget < 128) {")])
    original=encode.read_text()
    begin=original.index("\tid firstColor = nil;")
    end=original.index("\tif (__builtin_expect(rw_g31_trace_limit()",begin)
    group=original[begin:end]
    if group.count("rw_pipeline_note(")!=1 or any(s in group for s in ("recordWork:","work->","return","retain","release")):
        raise ValueError("Unexpected pipeline diagnostic")
    patch(encode,[(group,"\tif (rw_log_verbose) {\n"+"".join("\t"+s for s in group.splitlines(True))+"\t}\n")])
    # -recordWork: retains all resources before publishing the work. The
    # three flags only guard redundant scans of the same immutable array.
    if cb.read_text().count("[_work addObject:work];")!=1:
        raise ValueError("Unexpected work insertion")
    patch(cb,[
        ("\tNSMutableArray *_work;","\tNSMutableArray *_work;\n\tBOOL _pkxWait, _pkxSignal, _pkxRender;"),
        ("\t[work retainResources];", """\tif (work->copyKind == RW_COPY_WAIT_EVENT) _pkxWait = YES;
\tif (work->copyKind == RW_COPY_SIGNAL_EVENT) _pkxSignal = YES;
\tif (work->render != nil) _pkxRender = YES;
\t[work retainResources];"""),
        ("_work = [[NSMutableArray alloc] init];",
         "_work = [[NSMutableArray alloc] initWithCapacity:(getprogname() && "
         "!strcmp(getprogname(),\"backboardd\")) ? 96 : 8];")])
    patch(submit,[
        ("i = 0; !needs_defer && i < [_work count];","i = 0; _pkxWait && !needs_defer && i < [_work count];"),
        ("\tif (on_defer_q) {","\tif (on_defer_q && _pkxWait) {"),
        ("BOOL pacing = rw_gpu_yield() &&","BOOL pacing = !_pkxRender && rw_gpu_yield() &&"),
        ("if (commit_count <= RW_TRACE_COMMITS) {","if (rw_log_verbose && commit_count <= RW_TRACE_COMMITS) {")])
    patch(done,[("\tif (!wait_failed) {\n\t\tfor (AnnibaleMetalWork *work in _work)",
                 "\tif (!wait_failed && _pkxSignal) {\n\t\tfor (AnnibaleMetalWork *work in _work)")])


if __name__=="__main__":
    apply(Path(sys.argv[1]))
