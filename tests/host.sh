#!/usr/bin/env bash
# Run only self-contained checks. No device, SDK, logs, download or root needed.
set -euo pipefail
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
flags=(-O2 -Wall -Wextra -Werror)
"${CC:-cc}" -std=c11 "${flags[@]}" -pthread tools/pagani_resident_test.c -o "$tmp/resident"
"$tmp/resident"
"${CC:-cc}" -std=c11 "${flags[@]}" -DPKX_STUDIO -DPKX_GRID_STRESS -DPKX_NEAR_TILE \
    tools/pagani_turn_test.c -o "$tmp/near-tile"
"$tmp/near-tile"
"${CC:-cc}" -std=c11 "${flags[@]}" -DPKX_STUDIO -DPKX_GRID_STRESS -DPKX_FIRST_PAGE \
    tools/pagani_turn_test.c -o "$tmp/first-page"
"$tmp/first-page"
python3 -B tools/pagani_dram_test.py
"${CC:-cc}" -std=c11 "${flags[@]}" -DPKX_STUDIO -DPKX_GRID_STRESS -DPKX_FIRST_PAGE \
    -DPKX_CUT_EARLY tools/pagani_turn_test.c -o "$tmp/early"
"$tmp/early"
"${CC:-cc}" -std=c11 "${flags[@]}" -DPKX_STUDIO -DPKX_GRID_STRESS -DPKX_FIRST_PAGE \
    -DPKX_CUT_EARLY -DPKX_FIXED_CUT tools/pagani_turn_test.c -o "$tmp/fixed"
"$tmp/fixed"
"${CC:-cc}" -std=c11 "${flags[@]}" -DPKX_STUDIO -DPKX_GRID_STRESS -DPKX_FIRST_PAGE \
    -DPKX_CUT_EARLY -DPKX_FIXED_CUT -DPKX_CHAIN tools/pagani_turn_test.c -o "$tmp/chain"
"$tmp/chain"
"${CC:-cc}" -std=c11 "${flags[@]}" tools/pagani_launch_frames_test.c -o "$tmp/launch"
"$tmp/launch"
for name in demand gpu_clocks governor qos unlock power uac wireless_guard motion repeat flick turn pull mirror address staging ownership usage retained unique layer_log constants compact varying static_icon reclaim; do
    "${CC:-cc}" -std=c11 "${flags[@]}" "tools/pagani_${name}_test.c" -o "$tmp/$name"
    "$tmp/$name"
done
for name in scope completion retire; do
    "${CC:-cc}" -std=c11 -pthread "${flags[@]}" "tools/pagani_${name}_test.c" -o "$tmp/$name"
    "$tmp/$name"
done
for name in native frame chart material panel gap vsync dock follow dawn peak sheet navbar wait transfer; do
    "${CXX:-c++}" -std=c++17 "${flags[@]}" "tools/pagani_${name}_test.cpp" -o "$tmp/$name"
    "$tmp/$name"
done
python3 -B tests/materials.py
python3 -B tools/pagani_graphics_report_test.py
python3 -B tools/pagani_reversal_test.py
python3 -B tools/pagani_scan_test.py
python3 -B tools/pagani_wallpaper_test.py
python3 -B tools/pagani_prefetch_test.py
python3 -B tools/pagani_refresh_test.py
python3 -B tools/pagani_governor_integration_test.py
python3 -B tools/pagani_cadence_test.py
python3 -B tools/pagani_adaptive_test.py
python3 -B tools/pagani_qos_test.py
python3 -B tools/pagani_interaction_report_test.py
python3 -B tools/pagani_driver_manifest_test.py
python3 -B tools/pagani_candidate_qemu_test.py
python3 -B tools/pagani_dtbo_audit_test.py
python3 -B tools/pagani_interaction_log_test.py
python3 -B tools/pagani_unlock_config_test.py
python3 -B tools/pagani_live_dt_reference_test.py
