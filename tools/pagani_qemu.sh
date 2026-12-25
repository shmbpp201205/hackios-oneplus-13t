#!/usr/bin/env bash
# Run the same XNU and identity against a read-only disk using HakiOS OpenDuet.
set -euo pipefail
cd /tmp/ios27-24B119
export LD_LIBRARY_PATH="$PWD/local/usr/lib/x86_64-linux-gnu"
case "${1:-system}" in
  bootstrap) disk=root-qemu.apfs ;;
  system|a830|combo) disk=system-pagani.apfs ;;
  overlay)
    run=$(realpath -e -- "$2")
    if [[ ${PKX_RAM_BUILD:-0} == 1 ]]; then
      [[ "$run" =~ ^/dev/shm/pagani-24B119-${UID}/overlay\.[a-zA-Z0-9]{8}$ ]] || exit 2
      [[ $(stat -c '%u:%a' -- "$run" "${run%/*}" | sort -u) == "$UID:700" ]] || exit 2
    else
      [[ "$run" =~ ^/tmp/ios27-24B119/overlay\.[a-zA-Z0-9]{8}$ ]] || exit 2
    fi
    disk=system-pagani.apfs
    ;;
  headsets)
    run=$(realpath -e -- "$2")
    [[ "$run" =~ ^/tmp/ios27-24B119/headsets-system\.[a-zA-Z0-9]{8}$ ]] || exit 2
    disk="$run/system-headsets.apfs"
    ;;
  *) exit 2 ;;
esac
test -s "$disk"
log=$(mktemp "$PWD/qemu-${1:-system}.XXXXXXXX")
echo "$log"
video=()
cpus=1
limit=360
kernel=test/qemu.kernel
if [[ ${1:-system} == headsets ]]; then
  kernel="$run/qemu-combo.kernel"
  cpus=2
  video=(-device ramfb)
fi
if [[ ${1:-system} == overlay ]]; then
  kernel="$run/qemu-overlay.kernel"
  cpus=2
  limit=440
  video=(-device ramfb)
fi
if [[ ${1:-system} == a830 || ${1:-system} == combo ]]; then
  kernel=test/qemu-$1.kernel
  cpus=2
  limit=340
  video=(-device ramfb)
fi
if [[ ${QEMU_DISPLAY:-0} == 1 ]]; then
  video=(-device ramfb -qmp "unix:$log.qmp,server=on,wait=off")
  cpus=4
  limit=1800
fi
timeout --kill-after=10 "$limit" ./local/usr/bin/qemu-system-aarch64 \
  -L "$PWD/local/usr/share/qemu" -M virt,gic-version=3 -cpu cortex-a76 -m 6G -smp "$cpus" \
  -accel tcg,tb-size=256 -kernel "$kernel" -display none -no-reboot \
  -monitor none "${video[@]}" -serial "file:$log" -nic none -global virtio-mmio.force-legacy=false \
  -drive "file=$disk,format=raw,if=none,id=disk0,readonly=on" -device virtio-blk-device,drive=disk0
