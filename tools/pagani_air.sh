#!/usr/bin/env bash
# Build only the K90 Metal shader backend for the Adreno. No phone access.
set -euo pipefail
project=$(cd "$(dirname "$0")/.." && pwd)
base=$(tr -d '\r\n' < "$project/private/wsl-builddir.txt")
stage=/tmp/ios27-24B119/graphics-k90
sdk="$base/sdks/iPhoneOS16.5.sdk"
export XNU_CLANG_DIR=/usr/lib/llvm-21/bin
cd "$stage/build/mesa"
export PATH="$PWD/devenv/bin:$XNU_CLANG_DIR:$PATH" PYTHONHASHSEED=0
echo '794b3d1729075dae7ebd47c7283b7ca0cdb5dec668f7f11cc0a5d82f6138a0a5  mesa-26.2.5.tar.xz' | sha256sum -c -
test ! -s out/patch-rejects.txt && test -e mesa-26.2.5/.annibale-patches
python3 - <<'PY'
from pathlib import Path
src=Path("mesa-26.2.5/src")
def patch(path, before, after):
    p=src/path
    body=p.read_text()
    if after in body:
        return
    if body.count(before)!=1:
        raise RuntimeError(before)
    p.write_text(body.replace(before,after))
air="compiler/air/air_metal.c"
patch(air,'bool software = debug_get_bool_option("RWA_SOFTWARE", false);',
      '''/* PKX110: require a hardware screen even if a test option leaks in. */
#ifndef GALLIUM_FREEDRENO
#error The PKX110 target requires Freedreno
#endif
   const bool software = false;''')
patch(air,'''   if (!device->screen)
      device->screen = sw_screen_create(null_sw_create());''',
      '   /* No alternative screen on this device. */')
patch(air,'#include "target-helpers/inline_sw_helper.h"\n#include "null/null_sw_winsys.h"',
      '/* Hardware-only AIR target. */')
patch("gallium/drivers/freedreno/meson.build",
      "-Wl,-install_name,/annibale/lib/libannibaleair.dylib",
      "-Wl,-install_name,/hakios/lib/libannibaleair.dylib")
patch("gallium/drivers/freedreno/freedreno_fence.c",
      'static void\nfence_set_fd(','''/* Observe a submitted reference without scheduling or waiting.
 * The drm ready fence publishes kfence. Do not guess when still pending. */
uint32_t pkx_freedreno_number(struct pipe_fence_handle *f);
uint32_t
pkx_freedreno_number(struct pipe_fence_handle *f)
{
   for (unsigned hop = 0; f && hop < 8; hop++) {
      if (!util_queue_fence_is_signalled(&f->ready) || !f->flushed) return 0;
      if (f->last_fence) { f = f->last_fence; continue; }
      if (f->use_fence_fd || !f->fence || !util_queue_fence_is_signalled(&f->fence->ready))
         return 0;
      return f->fence->kfence;
   }
   return 0;
}

static void
fence_set_fd(''')
patch(air, '#include "air_metal_fence.inc"', '''#include "air_metal_fence.inc"
extern uint32_t pkx_freedreno_number(struct pipe_fence_handle *);
uint32_t rwa_pkx_fence_number(struct rwa_fence *);
uint32_t
rwa_pkx_fence_number(struct rwa_fence *f)
{
   RWA_LOCKED;
   return pkx_freedreno_number((struct pipe_fence_handle *)f);
}''')
PY
variant="${1:-base}"
output=out/pkx-air.dylib
if [[ "$variant" = fast ]]; then
    # Reuse exactly the reviewed OnePlus 13 performance patch. Stage the
    # original for restoration so base and fast can be built independently.
    draw=mesa-26.2.5/src/compiler/air/air_metal_render_draw.inc
    echo "71a883ab03a256f69dd6ebc599b42315a41527c72004a0d3f168b0e7c5b16c5b  $draw" | sha256sum -c -
    tmp=$(mktemp -d "$PWD/measure-XXXXXXXX")
    cp "$draw" "$tmp/original.inc"
    tar -xOf "$project/research/hackios-oneplus-13.tar.gz" \
        hackios-oneplus-13-HEAD/kernel/patches/dodge-air-draw.patch > "$tmp/draw.patch"
    echo "c21989fb0a5f34c5df32088f6986bf04ea7eb247600463bd23f1ac40e338a4a4  $tmp/draw.patch" | sha256sum -c -
    patch --batch --fuzz=0 -o "$tmp/patched.inc" "$draw" < "$tmp/draw.patch"
    grep -F -e 'dlsym(' -e 'dladdr(' -e 'fd_perf_batch_cuts' "$tmp/patched.inc" && exit 1
    grep -Fq 'pipe->draw_vbo(pipe, &info, 0, NULL, &sc, 1);' "$tmp/patched.inc"
    trap 'cp "$tmp/original.inc" "$draw"' EXIT
    cp "$tmp/patched.inc" "$draw"
    output=out/pkx-air-fast.dylib
elif [[ "$variant" != base ]]; then
    exit 2
fi
cat > pkx.ini <<INI
[binaries]
c = ['$base/deps/host/bin/xnu-clang', '-arch', 'arm64', '-isysroot', '$sdk', '-mios-version-min=16.0']
cpp = ['$base/deps/host/bin/xnu-clang++', '-arch', 'arm64', '-isysroot', '$sdk', '-mios-version-min=16.0', '-fuse-cxa-atexit']
objc = ['$base/deps/host/bin/xnu-clang', '-arch', 'arm64', '-isysroot', '$sdk', '-mios-version-min=16.0']
ar = 'llvm-ar'
ranlib = 'llvm-ranlib'
strip = 'llvm-strip'
pkg-config = 'false'
[host_machine]
system = 'darwin'
subsystem = 'ios'
cpu_family = 'aarch64'
cpu = 'arm64'
endian = 'little'
[properties]
needs_exe_wrapper = true
[built-in options]
c_link_args = ['-Wl,-fixup_chains', '-Wl,-headerpad,0x400']
cpp_link_args = ['-Wl,-fixup_chains', '-Wl,-headerpad,0x400']
INI
if ! test -s pkx-gpu/build.ninja; then
    meson setup pkx-gpu mesa-26.2.5 --cross-file pkx.ini --wrap-mode=nofallback \
        --prefix=/hakios --libdir=lib --buildtype=release -Db_ndebug=true \
        -Dplatforms= -Dgallium-drivers=freedreno -Dfreedreno-kmds=msm -Dvulkan-drivers= \
        -Dglx=disabled -Degl=disabled -Dgbm=disabled -Dosmesa=false -Dllvm=disabled \
        -Dshared-glapi=enabled -Dgles1=disabled -Dgles2=enabled -Dopengl=true \
        -Dzstd=disabled -Dxmlconfig=disabled -Dexpat=disabled -Dshader-cache=disabled \
        -Dvalgrind=disabled -Dlibunwind=disabled -Dglvnd=disabled -Dvideo-codecs= \
        -Dtools= -Dgallium-va=disabled -Dlmsensors=disabled -Dbuild-tests=false \
        > pkx-configure.log 2>&1 || { tail -30 pkx-configure.log; exit 1; }
fi
target=src/gallium/drivers/freedreno/libannibaleair.dylib
ninja -j4 -C pkx-gpu "$target" >pkx-ninja.log 2>&1 || { tail -20 pkx-ninja.log |cut -c1-280; exit 1; }
llvm-nm pkx-gpu/"$target" > out/pkx-symbols
grep -Eq ' _rwa_device_open$' out/pkx-symbols
grep -Eq ' _rwa_pkx_fence_number$' out/pkx-symbols
grep -Eq ' _fd_drm_screen_create_renderonly$' out/pkx-symbols
if grep -Eq ' _(softpipe_create_screen|sw_screen_create|llvmpipe_create_screen)$' out/pkx-symbols; then
    echo 'Unexpected software screen linked' >&2
    exit 1
fi
llvm-strip -x -o "$output" pkx-gpu/"$target"
llvm-install-name-tool -id /hakios/lib/libannibaleair.dylib "$output"
llvm-objdump --macho --dylibs-used "$output"
sha256sum "$output"
