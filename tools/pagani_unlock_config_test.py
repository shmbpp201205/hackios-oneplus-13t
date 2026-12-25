"""Structural opt-in integration; no SDK, ignored Home source, logs or phone."""
from pathlib import Path
import re
import tempfile

from pagani_unlock import configure, observer


# Only injection anchors are needed here. Objective-C compilation is a separate
# SDK-dependent check; this fixture does not duplicate the observer's logic.
HOME_ANCHORS='''#ifdef PKX_BLUR
#include "pagani_chart.m"
#endif
static void observe(void)
{
    const unsigned seconds[]={40,75,110,150,195,235,270};
}
'''


def test():
    root=Path(__file__).resolve().parents[1]
    original=(root/"tools/pagani_touch.c").read_text()
    gesture=re.search(r"            hakios_touch_post\(step==0\?.*?\n                9,32768,65000-step\*800\);",
                      original,re.S)[0]
    with tempfile.TemporaryDirectory() as tmp:
        tree=Path(tmp)
        kit=tree/"iokit/Kernel"
        kit.mkdir(parents=True)
        touch=tree/"pagani_touch.c"
        touch.write_text(original)
        fb=kit/"MiniIOMobileFramebuffer.cpp"
        fb.write_text('static pkx_dawn pkx_opening;\n'
                      '                uint64_t sample=micros(mach_absolute_time());\n'
                      '    adreno8_say("pagani: A830 display shown=%u\\n",1);\n')
        log=tree/"loader_return.c"
        log.write_text("    pkx_trace_request(line);\n")

        def edit(path,anchor,replacement):
            source=path.read_text()
            assert source.count(anchor)==1,(path.name,anchor)
            path.write_text(source.replace(anchor,replacement))

        configure(root,tree,tree,edit)
        observed=touch.read_text()
        assert gesture in observed # Original event expression and coordinates.
        assert "due=now+9000;" in observed
        assert "if (++step>30)" in observed
        assert observed.count("hakios_touch_post(")==original.count("hakios_touch_post(")
        assert observed.index("pkx_unlock_events,step+1")<observed.index(
            "pkx_unlock_up,pkx_event_us")
        sample=fb.read_text()
        assert sample.index("uint64_t unlock_up=")<sample.index(
            "unsigned unlock_events=")<sample.index("pkx_unlock_sample(")
        assert "if (u.complete)" in sample and "PKX-ART unlockdiag " in sample
        assert 'strncmp(line,"PKX-ART unlock",14)' in log.read_text()
        home=tree/"pagani_home.m"
        home.write_text(HOME_ANCHORS)
        observer(home,root)
        assert "dispatch_async_f(dispatch_get_main_queue(),NULL,pkxUnlockPoll)" in home.read_text()
        try:
            observer(home,root)
        except ValueError:
            pass
        else:
            raise AssertionError("Observer injection must not silently duplicate")
    print("PASS isolated unlock integration preserves all original input events and cadence")


if __name__=="__main__":
    test()
