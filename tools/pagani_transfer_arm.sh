#!/bin/bash
# Exercise the exact GPR-only loop, with both 64 and 128 byte alignments.
set -euo pipefail
dir=$(cd "$(dirname "$0")" && pwd)
q=/tmp/ios27-24B119/local
build=$(mktemp -d)
trap 'rm -f "$build/test.elf"; rmdir "$build"' EXIT
clang++ --target=aarch64-none-elf -nostdlib -ffreestanding -fno-exceptions \
    -fno-rtti -fuse-ld=lld -O2 -mgeneral-regs-only -Wall -Wextra -Werror \
    -Wl,-Ttext=0x40080000,-e,_start "$dir/pagani_transfer_arm.cpp" -o "$build/test.elf"
LD_LIBRARY_PATH="$q/usr/lib/x86_64-linux-gnu" timeout 45s "$q/usr/bin/qemu-system-aarch64" \
    -M virt -cpu cortex-a72 -m 128M -nodefaults -nographic -monitor none -serial none \
    -semihosting-config enable=on,target=native -kernel "$build/test.elf"
echo 'PASS AArch64 four complete 1216x2640 frames, source and both guard bands'
