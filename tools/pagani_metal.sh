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
if [[ "${1:-base}" = fast ]]; then
    cp build/mesa/out/pkx-air-fast.dylib "$build/lib/libannibaleair.dylib"
else
    cp build/mesa/out/pkx-air.dylib "$build/lib/libannibaleair.dylib"
fi
cd "$build"
echo "$build"
export PKX_DRIVER_MODE="${1:-base}"
export PKX_TOOLS="$project/tools"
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
if [[ "$PKX_DRIVER_MODE" = blur || "$PKX_DRIVER_MODE" = fast ]]; then
    python3 "$PKX_TOOLS/pagani_filter_trace.py" "$build/src"
elif [[ "$PKX_DRIVER_MODE" != base ]]; then
    exit 2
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
echo "$build" > ../bin/metal-build.txt
