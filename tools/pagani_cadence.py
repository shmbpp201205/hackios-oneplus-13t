"""Physical gestures only. Keep the response image and GPU safety limits."""
import hashlib


def transition(hfi, edit):
    edit(hfi, 'bool pkx_high = touch_boost || pkx_start;', '''/* Cover a delayed foreground transition after a real touch. Never
     * extend the deadline from GPU activity alone, or during throttling. */
    bool pkx_tail = !touch_boost && touched && touched <= now &&
        adreno8_touch_ms == 300 && touch_age < 600000000ULL &&
        adreno8_speed_asked == 6 && adreno8_speed_limit == 6 &&
        !pkx_battery_limit && annibale_gpu_focal_active(now);
    bool pkx_high = touch_boost || pkx_start || pkx_tail;''')
    edit(hfi, 'if (pkx_start && adreno8_speed_now == adreno8_speed_asked)',
         'if (pkx_high && adreno8_speed_now == adreno8_speed_asked)')


def presenter(kit, edit):
    wait = kit/'AnnibaleGPUWait.inc'
    edit(wait, 'gpuWait(uint32_t fence, uint64_t milliseconds)\n{',
         '''gpuWait(uint32_t fence, uint64_t milliseconds, bool display = false)
{
    unsigned short_waits = 0;''')
    edit(wait, 'annibale_gpu_pause(seen, GPU_ASK_AGAIN_US, GPU_ASK_LONGEST_US);',
         '''/* Only the primary display surface gets a shorter missed-IRQ
         * fallback. A wake is never proof that the fence completed. */
        unsigned limit = GPU_ASK_LONGEST_US;
        if (display && short_waits < 8) {
            ++short_waits;
            limit = 500;
        }
        annibale_gpu_pause(seen, GPU_ASK_AGAIN_US, limit);''')
    edit(kit/'AnnibaleGPU.cpp', 'gpuWait(fence, milliseconds)',
         'gpuWait(fence, milliseconds, marks != nullptr && client != nullptr)')


def configure(tree, edit):
    transition(tree/'bsd/dev/adreno8/adreno8_hfi.c', edit)
    kit = tree/'iokit/Kernel'
    presenter(kit, edit)
    # This manual profile never drives the synthetic test card. Avoid scanning
    # the app grid and the moving card in the presenter's critical section.
    fb = kit/'MiniIOMobileFramebuffer.cpp'
    edit(tree/'pagani_touch.c','PE_parse_boot_argn("pagani_swipe",&exercise,sizeof(exercise));',
         '/* Physical input only. exercise remains zero. */')
    s = fb.read_text()
    start = s.index('                uint64_t sample=micros(mach_absolute_time());', s.index('pkx_native=true;'))
    end = s.index('            } else {\n                drawLayer(s,src,dst);',start)
    block = s[start:end]
    # Delete only the reviewed read-only samplers. A new presenter operation
    # in this range requires a fresh review before it can be omitted.
    if hashlib.sha256(block.encode()).hexdigest() != '187e8f2384ca9f1b890231c2e17006ed825029040b8217dfc99f3658d306eec1':
        raise ValueError('Review manual presentation probes')
    edit(fb,block,'')
    # Keep actual physical completions and omit the unused gesture summaries.
    anchor='    pkx_present_sample(&pkx_pace,pkx_last_us,'
    edit(fb,anchor,'''    static unsigned pkx_physical_fence;
    unsigned previous_drag=pkx_pace.drag.count;
    if (pkx_native && pkx_waited[0].fence && pkx_waited[0].fence!=pkx_physical_fence &&
        !strcmp(pkx_waited[0].who,"backboardd")) {
        pkx_physical_fence=pkx_waited[0].fence;
'''+anchor)
    edit(fb,'    pkx_write_times("pages",&pkx_lab.drag);','')
    edit(fb,'    if (!pkx_first_us) pkx_first_us=pkx_last_us;', '''    }
    if (pkx_pace.drag.count>previous_drag) {
        pkx_measure_wait(pkx_wait_rows[0],pkx_marks,pkx_gpu_start,ready,micros);
        pkx_remember_frame(&pkx_retire_home[0],pkx_waited[0].fence);
    }
    if (!pkx_first_us) pkx_first_us=pkx_last_us;''')
    edit(fb,'    for (unsigned k=0;k<2;k++) {\n        const pkx_run_gap &g=pkx_runs[k];',
         '    for (unsigned k=0;k<2;k++) {\n        const pkx_run_gap &g=pkx_runs[k];\n        if (!g.n) continue;')
    edit(fb,'PKX-PERF chip a=%u,%u,%u,%u b=%u,%u,%u,%u',
         'PKX-PERF finger n=%u mean=%u peak=%u over=%u extra=%u,%u,%u,%u')
    edit(fb,'PKX-PERF waits a=%u,%u,%u,%u,%u b=%u,%u,%u,%u,%u',
         'PKX-PERF touchwait n=%u sync=%u lock=%u done=%u cache=%u extra=%u,%u,%u,%u,%u')
