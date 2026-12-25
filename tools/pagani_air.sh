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
strategy=${1:-base}
glide_build=0
if [[ $strategy = glide ]]; then glide_build=1; strategy=budget; fi
resident=
if [[ $strategy = meter || $strategy = budget ]]; then resident="$strategy"; strategy=fresco; fi
user_varyings=0
function_types=0
if [[ $strategy = fresco ]]; then strategy=slices; function_types=1; fi
if [[ $strategy = prismatics ]]; then strategy=slices; user_varyings=1; fi
if [[ "$strategy" = slices ]]; then set -- compact; fi
variant="${1:-base}"
flavor="$variant"
if [[ "$variant" = labels || "$variant" = constants || "$variant" = planes || "$variant" = compact ]]; then flavor=trio; fi
series="$flavor"
if [[ "$flavor" = pair || "$flavor" = trio ]]; then series=slab; fi
if [[ "$series" = stream || "$series" = held || "$series" = slab ]]; then variant=owned; fi
output=out/pkx-air.dylib
if [[ "$variant" = fast || "$variant" = reuse || "$variant" = bound || "$variant" = mirror || "$variant" = staging || "$variant" = owned ]]; then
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
    if [[ "$variant" != fast ]]; then
        tex=mesa-26.2.5/src/compiler/air/air_metal_texture.inc
        echo "55e4c03e80eee296c3f909eaeb1bcd2e8dbebe35f81a8b6fcb51085bdf9d428c  $tex" | sha256sum -c -
        cp "$tex" "$tmp/orig-texture.inc"
        trap 'cp "$tmp/original.inc" "$draw"; cp "$tmp/orig-texture.inc" "$tex"' EXIT
        if [[ "$variant" = mirror || "$variant" = staging || "$variant" = owned ]]; then
            python3 "$project/tools/pagani_refresh.py" air "$tex" --bound
            python3 "$project/tools/pagani_mirror.py" air "$tex"
            if [[ "$variant" = staging || "$variant" = owned ]]; then
                python3 "$project/tools/pagani_staging.py" air "$tex"
            fi
            if [[ "$variant" = owned ]]; then
                resources="${tex%/*}/air_metal_resource_private.h"
                echo "4dbc89d7a0f59d7a7ad918f62536baa610ca123d1e6397425b71ddd05d2f0cfe  $resources" | sha256sum -c -
                cp "$resources" "$tmp/resources.h"
                trap 'cp "$tmp/original.inc" "$draw"; cp "$tmp/orig-texture.inc" "$tex"; cp "$tmp/resources.h" "$resources"' EXIT
                python3 "$project/tools/pagani_ownership.py" air "$tex"
                if [[ "$series" = stream || "$series" = held || "$series" = slab ]]; then
                    echo '17973c0dc49d9854ca26caa191f0e12f7a424b68858d9a78de3860d959d85e4b  mesa-26.2.5/src/util/xxhash.h' | sha256sum -c -
                    clang -Wall -Wextra -Werror -O2 -Imesa-26.2.5/src -o "$tmp/test-stream" "$project/tools/pagani_stream_test.c"
                    "$tmp/test-stream"
                    python3 "$project/tools/pagani_stream.py" "$tex"
                    if [[ "$series" = held || "$series" = slab ]]; then
                        python3 "$project/tools/pagani_retained.py" air "$tex"
                        if [[ "$series" = slab ]]; then
                            grep -Fq 'const vm_size_t msg_ool_size_small = KHEAP_MAX_SIZE;' "$base/xnu/osfmk/ipc/ipc_init.c"
                            grep -Eq '^#define[[:blank:]]+KHEAP_MAX_SIZE[[:blank:]]+\(32 \* 1024\)' "$base/xnu/osfmk/kern/kalloc.h"
                            clang -Wall -Wextra -Werror -O2 -Imesa-26.2.5/src -DPKX_READ_TIMES=1 -DPKX_MIRROR_CHUNK=32768 -o "$tmp/test-slab" "$project/tools/pagani_stream_test.c"
                            "$tmp/test-slab"
                            python3 "$project/tools/pagani_slab.py" air "$tex"
                            if [[ "$flavor" = pair || "$flavor" = trio ]]; then
                                lanes=2
                                if [[ "$flavor" = trio ]]; then lanes=3; fi
                                clang -Wall -Wextra -Werror -O2 -pthread -Imesa-26.2.5/src -DPKX_LANES="$lanes" -o "$tmp/test-batch" "$project/tools/pagani_batch_test.c"
                                "$tmp/test-batch"
                                python3 "$project/tools/pagani_batch.py" air "$tex" "$lanes"
                            fi
                        fi
                    fi
                fi
            fi
        else
            python3 "$project/tools/pagani_refresh.py" air "$tex" "--$variant"
        fi
        output="out/pkx-air-$flavor.dylib"
        if [[ "${1:-}" = labels || "${1:-}" = constants || "${1:-}" = planes || "${1:-}" = compact ]]; then
            args="${tex%/*}/air_metal_argbuf.inc"
            bind="${tex%/*}/air_metal_bind.inc"
            cp "$args" "$tmp/args.inc"
            cp "$bind" "$tmp/bind.inc"
            trap 'cp "$tmp/original.inc" "$draw"; cp "$tmp/orig-texture.inc" "$tex"; cp "$tmp/resources.h" "$resources"; cp "$tmp/args.inc" "$args"; cp "$tmp/bind.inc" "$bind"' EXIT
            python3 -B "$project/tools/pagani_labels.py" "${tex%/*}"
            output=out/pkx-air-labels.dylib
            if [[ "$1" = constants || "$1" = planes || "$1" = compact ]]; then
                dispatch="${tex%/*}/air_metal_dispatch.inc"
                cp "$dispatch" "$tmp/dispatch.inc"
                trap 'cp "$tmp/original.inc" "$draw"; cp "$tmp/orig-texture.inc" "$tex"; cp "$tmp/resources.h" "$resources"; cp "$tmp/args.inc" "$args"; cp "$tmp/bind.inc" "$bind"; cp "$tmp/dispatch.inc" "$dispatch"' EXIT
                python3 -B "$project/tools/pagani_constants.py" air "${tex%/*}"
                output=out/pkx-air-constants.dylib
                if [[ "$1" = planes || "$1" = compact ]]; then
                    python3 -B "$project/tools/pagani_stage.py" air "${tex%/*}"
                    python3 -B "$project/tools/pagani_stage_test.py" "${tex%/*}"
                    output=out/pkx-air-planes.dylib
                    if [[ "$1" = compact ]]; then
                        clang -std=c11 -Wall -Wextra -Werror -O2 -fsanitize=address,undefined \
                            -fno-sanitize-recover=all -o "$tmp/test-direct" "$project/tools/pagani_compact_test.c"
                        "$tmp/test-direct"
                        python3 -B "$project/tools/pagani_compact.py" air "${tex%/*}"
                        output=out/pkx-air-compact.dylib
                        if [[ "$strategy" = slices ]]; then
                            clang -std=c11 -Wall -Wextra -Werror -O2 -pthread -fsanitize=address,undefined \
                                -fno-sanitize-recover=all -Imesa-26.2.5/src -o "$tmp/test-slices" \
                                "$project/tools/pagani_slices_test.c"
                            "$tmp/test-slices"
                            python3 -B "$project/tools/pagani_slices.py" air "$tex"
                            output=out/pkx-air-slices.dylib
                            if [[ $user_varyings = 1 ]]; then
                                clang -std=c11 -Wall -Wextra -Werror -O2 -fsanitize=address,undefined \
                                    -fno-sanitize-recover=all -o "$tmp/test-varying" "$project/tools/pagani_varying_test.c"
                                "$tmp/test-varying"
                                vs="${tex%/*}/air_interface.inc"
                                fs="${tex%/*}/air_metal_render_create.inc"
                                echo "10d0a0c32623c029435a7f2e88de92f797cc70954bbfa7a0114347fe70a6bc9d  $vs" | sha256sum -c -
                                echo "812b9c31151e8f23ffd9980a7629ddee3d2029b4a03189ba777ec74f591df5b9  $fs" | sha256sum -c -
                                cp "$vs" "$tmp/vs.inc"
                                cp "$fs" "$tmp/fs.inc"
                                trap 'cp "$tmp/original.inc" "$draw"; cp "$tmp/orig-texture.inc" "$tex"; cp "$tmp/resources.h" "$resources"; cp "$tmp/args.inc" "$args"; cp "$tmp/bind.inc" "$bind"; cp "$tmp/dispatch.inc" "$dispatch"; cp "$tmp/vs.inc" "$vs"; cp "$tmp/fs.inc" "$fs"' EXIT
                                python3 -B "$project/tools/pagani_varying.py" "${tex%/*}"
                                output=out/pkx-air-prismatics.dylib
                            fi
                            if [[ $function_types = 1 ]]; then
                                reflection_dir="${tex%/*}"
                                parts=(air_metal_reflection.h air_reflection.h air_reflection.c air_metal_compute.inc)
                                for f in "${parts[@]}"; do cp "$reflection_dir/$f" "$tmp/$f"; done
                                trap 'cp "$tmp/original.inc" "$draw"; cp "$tmp/orig-texture.inc" "$tex"; cp "$tmp/resources.h" "$resources"; cp "$tmp/args.inc" "$args"; cp "$tmp/bind.inc" "$bind"; cp "$tmp/dispatch.inc" "$dispatch"; for f in "${parts[@]}"; do cp "$tmp/$f" "$reflection_dir/$f"; done' EXIT
                                python3 -B "$project/tools/pagani_reflection.py" air "$reflection_dir"
                                output=out/pkx-air-fresco.dylib
                            fi
                        fi
                    fi
                fi
            fi
        fi
    fi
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
compile=(ninja -j4 -C pkx-gpu "$target")
if [[ -n $resident ]]; then
    clang -std=c11 -O2 -Wall -Wextra -Werror -pthread -fsanitize=address,undefined \
        -fno-sanitize-recover=all "$project/tools/pagani_resident_test.c" -o "$tmp/test-resident"
    "$tmp/test-resident"
    if [[ $glide_build = 1 ]]; then resident=glide; fi
    output="out/pkx-air-$resident.dylib"
    compile=(python3 -B "$project/tools/pagani_resident.py" "$resident" mesa-26.2.5/src "${compile[@]}")
fi
"${compile[@]}" >pkx-ninja.log 2>&1 || { tail -20 pkx-ninja.log |cut -c1-280; exit 1; }
llvm-nm pkx-gpu/"$target" > out/pkx-symbols
if [[ -n $resident ]]; then grep -Eq ' _rwa_pkx_bytes$' out/pkx-symbols; fi
if [[ $resident = glide ]]; then
    grep -Eq ' _rwa_pkx_glide$' out/pkx-symbols
    grep -Eq ' _rwa_pkx_glide_seed$' out/pkx-symbols
fi
grep -Eq ' _rwa_device_open$' out/pkx-symbols
grep -Eq ' _rwa_pkx_fence_number$' out/pkx-symbols
if [[ "$variant" != fast && "$variant" != base ]]; then grep -Eq ' _rwa_pkx_refresh$' out/pkx-symbols; fi
if [[ "$variant" = mirror ]]; then grep -Eq ' _rwa_pkx_private_copy$' out/pkx-symbols; fi
if [[ "$variant" = owned ]]; then grep -Eq ' _rwa_pkx_buffer_use$' out/pkx-symbols; fi
grep -Eq ' _fd_drm_screen_create_renderonly$' out/pkx-symbols
if grep -Eq ' _(softpipe_create_screen|sw_screen_create|llvmpipe_create_screen)$' out/pkx-symbols; then
    echo 'Unexpected software screen linked' >&2
    exit 1
fi
llvm-strip -x -o "$output" pkx-gpu/"$target"
llvm-install-name-tool -id /hakios/lib/libannibaleair.dylib "$output"
llvm-objdump --macho --dylibs-used "$output"
sha256sum "$output"
