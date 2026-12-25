"""PKX110 bin 232. A short, cool interactive vote above the sustained ceiling."""
from pagani_dtbo_audit import audit
from pagani_hfi import board_check


def verify_board(root, tree, dt):
    result=audit((root/'PKX110-Coloros15.0.2.101CN01/dtbo.img').read_bytes())
    entries=result['entries']
    if (result['image_sha256']!='4dc675e9c60f3b38abdda46636418d85c5a6e72779f7b5e062f72d6357dca478' or
        [e['project_ids'] for e in entries]!=[[24821],[24821],[24875],[24875]] or
        any(e['gpu_power_overrides'] or not any(m['refresh_hz']==120 and m['transfer_us']==6800
            for m in e['native_panel_modes']) for e in entries)):
        raise ValueError('Review PKX110 GPU overlays and panel timing')
    levels,bus=board_check(dt,(tree/'bsd/dev/adreno8/adreno8_cx.c').read_text())
    if levels[5:7]!=[(525000000,80,4),(607000000,128,6)] or (bus[4],bus[6])!=(6074218,8171875):
        raise ValueError('Review PKX110 bin 232 clock and bus pairing')


def patch(hfi, edit):
    edit(hfi,'adreno8_speed_asked <= 6 && pagani_gpu_start_active(now)',
         'adreno8_speed_asked == 7 && pagani_gpu_start_active(now)')
    edit(hfi,'adreno8_speed_asked == 6 && adreno8_speed_limit == 6',
         'adreno8_speed_asked == 7 && adreno8_speed_limit >= 6')
    edit(hfi,'    if (pkx_high && adreno8_speed_now == adreno8_speed_asked)',"""    /* One 150 ms window per 800 ms. Moves and repeated submits cannot
     * renew a window. Keep the normal 100 ms load and thermal clocks. */
    static uint64_t pkx_begin;
    static bool pkx_blocked;
    uint64_t age=0;
    if (pkx_begin && now>=pkx_begin) absolutetime_to_nanoseconds(now-pkx_begin,&age);
    if (adreno8_speed_asked==7 && touch_boost && touch_age<150000000ULL &&
        (!pkx_begin || age>=800000000ULL) && touched>pkx_begin) {
        pkx_begin=now;
        age=0;
        pkx_blocked=false;
    }
    bool burst=pkx_begin && now>=pkx_begin && age<150000000ULL && !pkx_blocked &&
        touch_boost && touch_age<150000000ULL && adreno8_speed_asked==7;
    uint32_t ceiling=burst ? 7u : MIN(adreno8_speed_asked,6u);
    if (pkx_high && adreno8_speed_now == ceiling)""")
    edit(hfi,'if (!pkx_governor_boost_due(adreno8_speed_now, adreno8_speed_asked,',
         'if (adreno8_speed_now<=ceiling && !pkx_governor_boost_due(adreno8_speed_now, adreno8_speed_asked,')
    edit(hfi,'pkx_floor, adreno8_speed_limit, pkx_batt, pkx_high, interactive_boost))',
         'pkx_floor, adreno8_speed_limit, MIN(ceiling,pkx_batt), pkx_high, interactive_boost))')
    edit(hfi,'adreno8_speed_limit -= adreno8_speed_limit > 1;',
         'adreno8_speed_limit = MIN(adreno8_speed_limit,6u);\n\t\tadreno8_speed_limit -= adreno8_speed_limit > 1;')
    edit(hfi,'if (permille >= SPEED_UP_PERMILLE || interactive_boost) {',"""/* Require a fresh cool sample and the exact stock GX / DDR pair. */
    if (burst && (tenths<=0 || tenths>=535 || celsius>=40 || pkx_battery_limit ||
        adreno8_speed_limit<7 || adreno8_gx_hz[7]!=607000000u || adreno8_speeds[6].bus!=6)) {
        pkx_blocked=true;
        ceiling=6;
    }
    if (permille >= SPEED_UP_PERMILLE || interactive_boost) {""")
    edit(hfi,'load_want = pkx_high ? adreno8_speed_asked : step_floor;',
         'load_want = pkx_high ? ceiling : step_floor;')
    edit(hfi,'while (load_want < adreno8_speed_asked &&','while (load_want < ceiling &&')
    edit(hfi,'MIN(adreno8_speed_limit, cap));','MIN(adreno8_speed_limit, MIN(ceiling,cap)));')
