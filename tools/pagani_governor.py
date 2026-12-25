"""Let existing touch/focal requests raise a GPU vote before the 100 ms tick.

The ordinary load sampler and thermal stair steps keep their cadence. The
emergency temperature cut, battery guard, queue drain and blocking ACK remain
in the original HFI path. No new frequency, DDR or voltage points are added.
"""
import shutil
import subprocess


def patch_roles(path, edit):
    """Consume one hint per resident PID, under the existing role lock."""
    edit(path, "uint8_t  role;\n\tuint32_t gen;",
         "uint8_t  role;\n\tbool pkx_started;\n\tuint32_t gen;")
    edit(path, "gGPURoles[slot].pid = pid;",
         "gGPURoles[slot].pkx_started = false;\n\tgGPURoles[slot].pid = pid;")
    edit(path, "bool annibale_gpu_focal_active(uint64_t now);",
         "bool annibale_gpu_focal_active(uint64_t now);\n"
         "bool pagani_gpu_start_active(uint64_t now);")
    edit(path, "static uint64_t gGPUFocalActiveUntil;", """static uint64_t gGPUFocalActiveUntil;
static uint64_t pkxStartUntil;

bool
pagani_gpu_start_active(uint64_t now)
{
    return now < __atomic_load_n(&pkxStartUntil, __ATOMIC_RELAXED);
}""")
    edit(path, "gpuRoleGet(pid_t pid)", "gpuRoleGet(pid_t pid, bool submit = false)")
    edit(path, "gpuNoteSubmit(pid_t pid)", "gpuNoteSubmit(uint8_t role)")
    edit(path, "if (gpuRoleGet(pid) > 1u)", "if (role > 1u)")
    edit(path, "role = gGPURoles[i].role;", """role = gGPURoles[i].role;
            if (submit && role <= 1u && !gGPURoles[i].pkx_started) {
                uint64_t ticks;
                nanoseconds_to_absolutetime(50ULL * NSEC_PER_MSEC, &ticks);
                gGPURoles[i].pkx_started = true;
                __atomic_store_n(&pkxStartUntil, mach_absolute_time() + ticks, __ATOMIC_RELAXED);
            }""")


def patch_submit(path, edit):
    # Dispatch runs speed_tick before returning a fence. Sample the role once
    # before dispatch, but keep the recurring focal hint behind fence success.
    edit(path, "uint64_t seg_room, seg_val,", "uint8_t pkx_role;\n\tuint64_t seg_room, seg_val,")
    edit(path, "seg_flush = mach_absolute_time();",
         "seg_flush = mach_absolute_time();\n\tpkx_role = gpuRoleGet(fPid, true);")
    for indent in ("\t\t", "\t\t\t\t"):
        edit(path, "\n" + indent + "gpuNoteSubmit(fPid);",
             "\n" + indent + "gpuNoteSubmit(pkx_role);")


def patch_hfi(path, edit, startup=False):
    text = path.read_text()
    # This is only the reviewed PKX110 governor with the battery guard already
    # installed by pagani_gx. Refuse changes to the vote and shutdown contract.
    required = (
        "#define SPEED_TICK_NS           100000000ull",
        "static uint8_t pkx_battery_limit;",
        'if (!adreno8_context_drained("GPU speed", SPEED_DRAIN_US)) {',
        "msg[2] = adreno8_speeds[want - 1].bus;",
        'if (!adreno8_hfi_send(30, msg, 3, "GPU speed")) {',
        "adreno8_speed_asked = 1;",
    )
    if any(text.count(s) != 1 for s in required):
        raise ValueError("Review PKX110 governor cadence, caps and HFI vote")
    edit(path, "void\nadreno8_speed_tick(void)",
         '#include "pagani_governor.h"\n\nvoid\nadreno8_speed_tick(void)')
    edit(path, "\tbool touch_boost, interactive_boost;",
         "\tbool touch_boost, interactive_boost, pkx_regular_tick;")
    old = """\tif (adreno8_speed_ticked != 0 && since < SPEED_TICK_NS) {
\t\tif (!interactive_boost || adreno8_speed_now > 1 || adreno8_speed_limit == 1) {
\t\t\treturn;
\t\t}
\t\tpermille = 0;
\t} else {"""
    high = "pkx_high" if startup else "touch_boost"
    new = """    pkx_regular_tick = adreno8_speed_ticked == 0 || since >= SPEED_TICK_NS;
    if (!pkx_regular_tick) {
        uint32_t pkx_floor = adreno8_speed_floor < 1 ? 1 :
            MIN(adreno8_speed_floor, adreno8_speed_asked);
        uint32_t pkx_batt = pkx_battery_limit == 2 ? 1u :
            pkx_battery_limit == 1 ? MIN(MAX(pkx_floor, 3u), adreno8_speed_asked) :
            adreno8_speed_asked;
        if (!pkx_governor_boost_due(adreno8_speed_now, adreno8_speed_asked,
            pkx_floor, adreno8_speed_limit, pkx_batt, PKX_HIGH, interactive_boost))
            return;
        /* Do not move the sampling origin on a fast vote or treat its partial
         * interval as a new load sample. */
        permille = 0;
    } else {"""
    if startup:
        edit(path, "interactive_boost = touch_boost ||", """extern bool pagani_gpu_start_active(uint64_t now);
    bool pkx_start = adreno8_speed_asked <= 6 && pagani_gpu_start_active(now);
    bool pkx_high = touch_boost || pkx_start;
    if (pkx_start && adreno8_speed_now == adreno8_speed_asked)
        adreno8_speed_light_since = 0;
    interactive_boost = pkx_high ||""")
        edit(path, "load_want = touch_boost ?", "load_want = pkx_high ?")
    edit(path, old, new.replace("PKX_HIGH", high))
    edit(path, "} else if (tenths >= SPEED_HOT_TENTHS) {",
         "} else if (pkx_regular_tick && tenths >= SPEED_HOT_TENTHS) {")
    edit(path, "} else if (tenths < SPEED_COOL_TENTHS && adreno8_speed_limit < adreno8_speed_asked &&",
         "} else if (pkx_regular_tick && tenths < SPEED_COOL_TENTHS && adreno8_speed_limit < adreno8_speed_asked &&")


def configure(root, tree, out, edit, startup=False):
    """Call after pagani_gx.battery_guard and pagani_pace.configure."""
    binary = out / "governor-test"
    subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-O2",
                    root / "tools/pagani_governor_test.c", "-o", binary], check=True)
    subprocess.run([binary], check=True)
    target = tree / "bsd/dev/adreno8"
    shutil.copyfile(root / "tools/pagani_governor.h", target / "pagani_governor.h")
    if startup:
        patch_roles(tree / "iokit/Kernel/AnnibaleGPU.cpp", edit)
        patch_submit(tree / "iokit/Kernel/AnnibaleGPUSubmit.inc", edit)
    patch_hfi(target / "adreno8_hfi.c", edit, startup)
