#!/usr/bin/env bash
# Cross-link the K90 driver for the HakiOS arm64e userland. Host only.
set -eo pipefail
project=$(cd "$(dirname "$0")/.." && pwd)
base=$(tr -d '\r\n' < "$project/private/wsl-builddir.txt")
export IOS=/tmp/ios27-24B119 BOARD=pagani
export XNUDEPS="$base/deps" XNU_SRC="$base/xnu" DARWIN_SDK="$base/sdks/iPhoneOS16.5.sdk"
export PATH="$IOS/bin:$XNUDEPS/host/bin:$PATH" XNU_CLANG_DIR=/usr/lib/llvm-21/bin
export LDID="$IOS/bin/ldid" OBJ="$IOS/pagani-obj"
cd "$project/upstream/hakios-xnu-kernel"
source darwin/userland/env.sh
export PACSTRIP="$IOS/bin/pacstrip"
cd "$IOS/graphics-k90"
test "$DARWIN_LLD" = 1
src=hackios-xnu-kernel-1e00295c2870e527caf521e83193e4ae8af2c464/tools/userland-driver
user=hackios-xnu-userland-324c6859409a4719b1ea8fccbaeb1d33a7e8b205
build=$(mktemp -d "$PWD/metal.XXXXXXXX")
mkdir -p "$build/src" "$build/lib/HakiosMetal.bundle"
cp "$src"/* "$build/src/"
cp "$user/userland/src/gfx/metal_plugin.plist" "$build/Info.plist"
strategy=${1:-base}
responsive=0
flow=0
if [[ $strategy = flow ]]; then flow=1; strategy=responsive; fi
if [[ $strategy = responsive ]]; then responsive=1; strategy=budget; fi
if [[ $strategy = responsivelive ]]; then responsive=1; strategy=budgetlive; fi
palette=0
user_varyings=0
function_types=0
icon_profile=none
resident=
if [[ $strategy = meter || $strategy = budget ]]; then resident=$strategy; strategy=fresco; fi
if [[ $strategy = meterlive || $strategy = budgetlive ]]; then resident=${strategy%live}; strategy=ivory; fi
if [[ $strategy = ochre ]]; then strategy=fresco; icon_profile=diagnostic; fi
if [[ $strategy = fresco ]]; then strategy=studio; function_types=1; fi
if [[ $strategy = ivory ]]; then strategy=slices; function_types=1; fi
if [[ $strategy = prismatics ]]; then strategy=studio; user_varyings=1; fi
if [[ $strategy = palette ]]; then strategy=slices; palette=1; fi
if [[ $strategy = studio ]]; then strategy=slices; palette=2; fi
if [[ "$strategy" = slices ]]; then set -- compact; fi
variant="${1:-base}"
flavor="$variant"
sample="$variant"
profile="$sample"
if [[ "$sample" = fifo || "$sample" = planes || "$sample" = compact ]]; then sample=constants; fi
if [[ "$sample" = tally || "$sample" = unique || "$sample" = scope || "$sample" = lean || "$sample" = labels || "$sample" = constants ]]; then flavor=trio; fi
if [[ "$flavor" = pair || "$flavor" = trio ]]; then variant=slab; fi
if [[ "$variant" = held || "$variant" = slab ]]; then
    airfile="$flavor"
    if [[ "$sample" = labels || "$sample" = constants ]]; then airfile="$sample"; sample=lean; fi
    if [[ "$profile" = planes || "$profile" = compact ]]; then airfile="$profile"; fi
    library="$airfile"
    if [[ "$strategy" = slices ]]; then library=slices; fi
    if [[ $user_varyings = 1 ]]; then library=prismatics; fi
    if [[ $function_types = 1 ]]; then library=fresco; fi
    if [[ -n $resident ]]; then library=$resident; fi
    if [[ $flow = 1 && ${PKX_STAGE:-} = glide ]]; then library=glide; fi
    cp "build/mesa/out/pkx-air-$library.dylib" "$build/lib/libannibaleair.dylib"
    set -- lens
elif [[ "$variant" = stream || "$variant" = hints || "$variant" = origins ]]; then
    cp build/mesa/out/pkx-air-stream.dylib "$build/lib/libannibaleair.dylib"
    set -- lens
elif [[ "${1:-base}" = owned || "${1:-base}" = lens ]]; then
    cp build/mesa/out/pkx-air-owned.dylib "$build/lib/libannibaleair.dylib"
elif [[ "${1:-base}" = staging ]]; then
    cp build/mesa/out/pkx-air-staging.dylib "$build/lib/libannibaleair.dylib"
elif [[ "${1:-base}" = mirror || "${1:-base}" = audit ]]; then
    cp build/mesa/out/pkx-air-mirror.dylib "$build/lib/libannibaleair.dylib"
elif [[ "${1:-base}" = bound || "${1:-base}" = source ]]; then
    cp build/mesa/out/pkx-air-bound.dylib "$build/lib/libannibaleair.dylib"
elif [[ "${1:-base}" = reuse || "${1:-base}" = inspect ]]; then
    cp build/mesa/out/pkx-air-reuse.dylib "$build/lib/libannibaleair.dylib"
elif [[ "${1:-base}" = fast || "${1:-base}" = wall || "${1:-base}" = phase ]]; then
    cp build/mesa/out/pkx-air-fast.dylib "$build/lib/libannibaleair.dylib"
else
    cp build/mesa/out/pkx-air.dylib "$build/lib/libannibaleair.dylib"
fi
cd "$build"
echo "$build"
export PKX_DRIVER_MODE="${1:-base}"
case "$PKX_DRIVER_MODE" in reuse|inspect|bound|source|mirror|audit|staging|owned|lens) PKX_DRIVER_MODE=phase;; esac
export PKX_TOOLS="$project/tools"
if [[ $function_types = 1 ]]; then
    python3 -B "$PKX_TOOLS/pagani_reflection.py" metal "$build/src"
fi
if [[ -n $resident ]]; then
    python3 -B "$PKX_TOOLS/pagani_resident.py" metal "$build/src"
fi
python3 - <<'PY'
import re, subprocess, plistlib
from pathlib import Path
bundle=Path('lib/HakiosMetal.bundle')
info=plistlib.loads(Path("Info.plist").read_bytes())
assert info["NSPrincipalClass"]=="AnnibaleMetalDevice"
info.update(CFBundleName="HakiosMetal", CFBundleExecutable="HakiosMetal")
(bundle/"Info.plist").write_bytes(plistlib.dumps(info))
for path in Path("src").glob("*"):
    s=path.read_text()
    if "/annibale/lib/" in s:
        path.write_text(s.replace("/annibale/lib/","/hakios/lib/"))
air=Path("lib/libannibaleair.dylib")
exported=set(re.findall(r' _(rwa_\w+)$',subprocess.check_output(
    ["llvm-nm","-gU",air],text=True),re.M))
required=set(re.findall(r'"(rwa_\w+)"',Path("src/annibalemetal_mesa.inc").read_text()))
assert len(required)>=68 and not (required-exported),required-exported
print("AIR API: %d/%d imports satisfied" % (len(required),len(required)))
src=Path("src/annibalemetal_device.inc")
text=src.read_text()
anchor="NSString *plain = [[self name] stringByReplacingOccurrencesOfString:"
assert text.count(anchor)==1
text=text.replace(anchor, r'''/* A registered service alone does not constitute a usable Metal device. */
    const char *model = _mesa ? mesa.device_name(_mesa) : NULL;
    BOOL valid = (_gpu != IO_OBJECT_NULL && model && strcmp(model,"Adreno (TM) 830")==0);
    int fd = open("/dev/console", O_WRONLY|O_NOCTTY);
    if (fd>=0) {
        char message[180];
        int size=snprintf(message,sizeof(message),"pagani: A830 Metal %.32s client=%d backend=%.42s ready=%d\n",
                          getprogname(), _gpu!=IO_OBJECT_NULL, model ? model : "none", valid);
        if (size>0 && size<(int)sizeof(message)) (void)write(fd,message,size);
        close(fd);
    }
    if (!valid) { [self release]; return nil; }
    ''' + anchor)
src.write_text(text)
src=Path("src/annibalemetal_mesa.inc")
text=src.read_text()
def once(before,after):
    global text
    assert text.count(before)==1,before
    text=text.replace(before,after)
once("struct rwa_fence *(*fence_take)(struct rwa_device *);",
     "struct rwa_fence *(*fence_take)(struct rwa_device *);\n\tuint32_t (*pkx_number)(struct rwa_fence *);")
once('*(void **)&mesa.fence_take = dlsym(mesa.handle, "rwa_fence_take");',
     '*(void **)&mesa.fence_take = dlsym(mesa.handle, "rwa_fence_take");\n'
     '\t*(void **)&mesa.pkx_number = dlsym(mesa.handle, "rwa_pkx_fence_number");')
assert "rwa_pkx_fence_number" in exported
src.write_text(text)
src=Path("src/annibalemetal_commandbuffer_submit.inc")
text=src.read_text()
once("unsigned this_commit = ++commit_count;",r'''unsigned this_commit = ++commit_count;
    /* A BO write flag alone is ambiguous. Count only non-empty color draws
     * accepted by mesa.render_draw, excluding clears, copies and samples. */
    const char *pkx_prog=getprogname();
    bool pkx_trace=pkx_prog && !strcmp(pkx_prog,"backboardd");
    unsigned pkx_sid=0, pkx_draws=0, pkx_w=0, pkx_h=0;
    bool pkx_mixed=false;
    unsigned pkx_glass=0, pkx_direct_glass=0, pkx_texture=0;''')
once("rw_audit_render_work(work, commit_count, work_index);",r'''if (pkx_trace && work->vertexCount && work->colorCount &&
                work->color[0] != nil) {
                uint32_t sid=0;
                unsigned height=0;
                /* Only count an accepted render work, not a pipeline
                 * compilation. Distinguish intermediates in the same commit
                 * from writes to the actual display color attachment. */
                NSString *fn=[work->render fragmentFunctionName];
                unsigned glass=0;
                if ([fn hasPrefix:@"glass_background_"] || [fn isEqualToString:@"glassBackground_v1"])
                    glass=1;
                else if ([fn hasPrefix:@"glass_foreground_"] || [fn isEqualToString:@"glassForeground_v1"])
                    glass=2;
                pkx_glass |= glass;
                if (rw_damage_is_display_surface(work->color[0], &sid, &height) && sid) {
                    unsigned width=(unsigned)[work->color[0] width];
                    if (pkx_sid && (sid!=pkx_sid || pkx_w!=width || pkx_h!=height)) pkx_mixed=true;
                    pkx_sid=sid;
                    pkx_w=width;
                    pkx_h=height;
                    pkx_direct_glass |= glass;
                    for (unsigned i=0;i<work->textureCount;++i)
                        if (work->textures[i]) { ++pkx_texture; break; }
                    ++pkx_draws;
                }
            }
            rw_audit_render_work(work, commit_count, work_index);''')
once('mesa.flush([[_queue device] mesaDevice], flushed, sizeof(flushed));',
     '''int pkx_flush=mesa.flush([[_queue device] mesaDevice], flushed, sizeof(flushed));
        if (pkx_flush && !_error) [self failWith:flushed];''')
once('submission_fence = mesa.fence_take([[_queue device] mesaDevice]);',r'''submission_fence = mesa.fence_take([[_queue device] mesaDevice]);
        static unsigned pkx_shown;
        static unsigned pkx_next,pkx_seen_glass;
        bool pkx_sample=false;
        unsigned pkx_index=0;
        if (pkx_sid && pkx_draws && !pkx_mixed && !_error && submission_fence) {
            pkx_index=__atomic_add_fetch(&pkx_shown,1,__ATOMIC_RELAXED);
            struct timespec ts;
            if (clock_gettime(CLOCK_MONOTONIC_RAW,&ts)==0) {
                unsigned now=(unsigned)ts.tv_sec;
                unsigned next=__atomic_load_n(&pkx_next,__ATOMIC_RELAXED);
                if (now>=next && __atomic_compare_exchange_n(&pkx_next,&next,now+32,false,
                        __ATOMIC_RELAXED,__ATOMIC_RELAXED)) pkx_sample=true;
            }
            pkx_sample |= pkx_index<=2;
            unsigned flags=(pkx_glass<<2)|pkx_direct_glass;
            if (flags) {
                unsigned seen=__atomic_fetch_or(&pkx_seen_glass,flags,__ATOMIC_RELAXED);
                if ((seen&flags)!=flags) pkx_sample=true;
            }
        }
        if (pkx_sample && submission_fence && mesa.pkx_number) {
            unsigned pkx_fence=mesa.pkx_number(submission_fence);
            int fd=open("/dev/console",O_WRONLY|O_NOCTTY);
            if (fd>=0) {
                char line[175];
                int n=snprintf(line,sizeof(line),
                    "pagani: A830 render client=backboardd pid=%d commit=%u sid=%u size=%ux%u draws=%u sample=%u tex=%u g=%u d=%u fence=%u\n",
                    getpid(),this_commit,pkx_sid,pkx_w,pkx_h,pkx_draws,pkx_index,
                    pkx_texture,pkx_glass,pkx_direct_glass,pkx_fence);
                if (n>0 && n<(int)sizeof(line)) (void)write(fd,line,(size_t)n);
                close(fd);
            }
        }''')
src.write_text(text)
src=Path("src/annibalemetal_commandbuffer.inc")
text=src.read_text()
once(r'rw_print("command buffer failed: %s\n", reason);',r'''rw_print("command buffer failed: %s\n", reason);
    static unsigned pkx_errors;
    unsigned seq=__atomic_add_fetch(&pkx_errors,1,__ATOMIC_RELAXED);
    if (seq<=2 && (!strcmp(getprogname(),"backboardd") || !strcmp(getprogname(),"SpringBoard"))) {
        int fd=open("/dev/console",O_WRONLY|O_NOCTTY);
        if (fd>=0) {
            char line[172];
            int n=snprintf(line,sizeof(line),"PAGANI-MTL %.16s pid=%d error=%u code=%.86s\n",
                           getprogname(),getpid(),seq,reason ?: "unknown");
            if (n>0 && n<(int)sizeof(line)) (void)write(fd,line,(size_t)n);
            close(fd);
        }
    }''')
src.write_text(text)
PY
if [[ "$PKX_DRIVER_MODE" = blur || "$PKX_DRIVER_MODE" = fast || "$PKX_DRIVER_MODE" = wall || "$PKX_DRIVER_MODE" = phase ]]; then
    python3 "$PKX_TOOLS/pagani_filter_trace.py" "$build/src"
    if [[ "$PKX_DRIVER_MODE" = wall || "$PKX_DRIVER_MODE" = phase ]]; then
        python3 "$PKX_TOOLS/pagani_render_profile.py" "$build/src"
    fi
    if [[ "$PKX_DRIVER_MODE" = phase ]]; then
        python3 "$PKX_TOOLS/pagani_encode.py" "$build/src"
    fi
    if [[ "$PKX_DRIVER_MODE" = phase && "${1:-base}" != phase ]]; then
        llvm-nm -gU lib/libannibaleair.dylib > air.exports
        grep -Eq ' _rwa_pkx_refresh$' air.exports
        if [[ "$1" = mirror || "$1" = audit || "$1" = staging || "$1" = owned || "$1" = lens ]]; then
            grep -Eq ' _rwa_pkx_private_copy$' air.exports
            python3 "$PKX_TOOLS/pagani_refresh.py" metal "$build/src" --bound
            python3 "$PKX_TOOLS/pagani_mirror.py" metal "$build/src"
            if [[ "$1" = audit || "$1" = staging || "$1" = owned || "$1" = lens ]]; then
                python3 "$PKX_TOOLS/pagani_encoder_audit.py" "$build/src"
            fi
            if [[ "$1" = staging || "$1" = owned || "$1" = lens ]]; then
                python3 "$PKX_TOOLS/pagani_staging.py" metal "$build/src"
            fi
            if [[ "$1" = owned || "$1" = lens ]]; then
                grep -Eq ' _rwa_pkx_buffer_use$' air.exports
                python3 "$PKX_TOOLS/pagani_ownership.py" metal "$build/src"
                if [[ "$1" = lens ]]; then python3 "$PKX_TOOLS/pagani_backdrop.py" "$build/src"; fi
                if [[ "$variant" = hints || "$variant" = origins || "$variant" = held || "$variant" = slab ]]; then
                    python3 "$PKX_TOOLS/pagani_usage.py" "$build/src"
                fi
                if [[ "$variant" = held || "$variant" = slab ]]; then
                    grep -Eq ' _rwa_pkx_retained$' air.exports
                    python3 "$PKX_TOOLS/pagani_retained.py" metal "$build/src"
                    if [[ "$variant" = slab ]]; then python3 "$PKX_TOOLS/pagani_slab.py" metal "$build/src"; fi
                    if [[ "$flavor" = pair || "$flavor" = trio ]]; then
                        python3 "$PKX_TOOLS/pagani_batch.py" metal "$build/src"
                        if [[ "$sample" = tally ]]; then python3 "$PKX_TOOLS/pagani_submit.py" "$build/src"; fi
                        if [[ "$sample" = unique || "$sample" = scope || "$sample" = lean ]]; then python3 "$PKX_TOOLS/pagani_submit.py" "$build/src" --unique; fi
                        if [[ "$sample" = scope || "$sample" = lean ]]; then python3 "$PKX_TOOLS/pagani_scope.py" "$build/src"; fi
                        if [[ "$sample" = lean ]]; then python3 "$PKX_TOOLS/pagani_stitch.py" "$build/src"; fi
                        if [[ "$airfile" = constants || "$airfile" = planes || "$airfile" = compact ]]; then
                            grep -Eq ' _rwa_pkx_constants$' air.exports
                            python3 -B "$PKX_TOOLS/pagani_constants.py" metal "$build/src"
                            if [[ "$profile" = fifo || "$profile" = planes || "$profile" = compact ]]; then python3 -B "$PKX_TOOLS/pagani_completion.py" "$build/src"; fi
                            if [[ "$profile" = planes || "$profile" = compact ]]; then python3 -B "$PKX_TOOLS/pagani_stage.py" metal "$build/src"; fi
                            if [[ "$profile" = compact ]]; then python3 -B "$PKX_TOOLS/pagani_compact.py" metal "$build/src"; fi
                            if [[ "$strategy" = slices ]]; then python3 -B "$PKX_TOOLS/pagani_slices.py" metal "$build/src"; fi
                        fi
                    fi
                fi
                if [[ "$variant" = origins ]]; then python3 "$PKX_TOOLS/pagani_origins.py" "$build/src"; fi
            fi
        elif [[ "$1" = source ]]; then
            python3 "$PKX_TOOLS/pagani_refresh.py" metal "$build/src" --bound
            python3 "$PKX_TOOLS/pagani_producer.py" "$build/src"
        else
            python3 "$PKX_TOOLS/pagani_refresh.py" metal "$build/src" "--$1"
        fi
        if [[ "${1:-base}" = inspect ]]; then
            python3 "$PKX_TOOLS/pagani_filter_sample.py" "$build/src"
        fi
    fi
elif [[ "$PKX_DRIVER_MODE" != base ]]; then
    exit 2
fi
if [[ $palette != 0 ]]; then
    python3 -B "$PKX_TOOLS/pagani_palette.py" "$build/src" "$palette"
fi
if [[ $icon_profile != none ]]; then
    python3 -B "$PKX_TOOLS/pagani_icon_gpu.py" "$build/src" "$icon_profile"
fi
if [[ $responsive = 1 ]]; then
    python3 -B "$PKX_TOOLS/pagani_qos.py" "$build/src"
fi
if [[ $flow = 1 ]]; then
    if [[ ${PKX_STAGE:-} = glide ]]; then
        grep -Eq ' _rwa_pkx_glide$' air.exports
        grep -Eq ' _rwa_pkx_glide_seed$' air.exports
    fi
    python3 -B "$PKX_TOOLS/pagani_flow.py" "$build/src"
fi
cat > src/pkx_sdk.h <<'HEADER'
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <fcntl.h>
#include <time.h>
/* SDK 16.5 predates the public name of bit zero and the residency-set class.
 * Declare the selector's actual ABI without implementing a synthetic method. */
_Static_assert(MTLPipelineOptionArgumentInfo == 1,"unexpected pipeline option");
#define MTLPipelineOptionBindingInfo MTLPipelineOptionArgumentInfo
@interface NSObject (PKXDescriptorDeclarations)
- (NSUInteger)initialCapacity;
@end
HEADER
bundle=lib/HakiosMetal.bundle/HakiosMetal
$DYN -bundle -fno-objc-arc -include "$PWD/src/pkx_sdk.h" \
    -framework Foundation -framework CoreFoundation -framework IOKit -framework Metal \
    -framework IOSurface -lobjc -o "$bundle" src/annibalemetal.m src/annibaledrawable.m
for f in "$bundle" lib/libannibaleair.dylib; do
    llvm-objdump --macho --private-headers "$f" > "$(basename "$f").commands"
    grep -q 'LC_DYLD_CHAINED_FIXUPS' "$(basename "$f").commands"
    pac_strip "$f"
    "$LDID" -S "$f"
    llvm-objdump --macho --dylibs-used "$f"
    file "$f"
    sha256sum "$f"
done
grep -aq '/hakios/lib/libannibaleair.dylib' "$bundle"
grep -aq 'pagani: A830 Metal' "$bundle"
grep -aq 'Adreno (TM) 830' lib/libannibaleair.dylib
test -z "$(grep -aFl '/annibale/lib/libannibaleair.dylib' "$bundle" || true)"
if [[ $responsive = 1 ]]; then
    python3 -B "$PKX_TOOLS/pagani_driver_manifest.py" "$build"
fi
if [[ $flow = 0 ]]; then echo "$build" > ../bin/metal-build.txt; fi
