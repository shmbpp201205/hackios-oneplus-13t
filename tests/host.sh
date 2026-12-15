#!/usr/bin/env bash
# Run only self-contained checks. No device, SDK, logs, download or root needed.
set -euo pipefail
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
flags=(-O2 -Wall -Wextra -Werror)
for name in gpu_clocks power uac wireless_guard; do
    "${CC:-cc}" -std=c11 "${flags[@]}" "tools/pagani_${name}_test.c" -o "$tmp/$name"
    "$tmp/$name"
done
for name in native frame chart; do
    "${CXX:-c++}" -std=c++17 "${flags[@]}" "tools/pagani_${name}_test.cpp" -o "$tmp/$name"
    "$tmp/$name"
done
python3 -B tests/materials.py
