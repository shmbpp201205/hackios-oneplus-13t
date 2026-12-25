#!/usr/bin/env bash
# WSL build. All outputs go under IOS. Nothing here accesses the phone.
set -eo pipefail
project=$(cd "$(dirname "$0")/.." && pwd)
cd "$project/upstream/hakios-xnu-kernel"
export IOS=${IOS:-/tmp/ios27-24B119}
case "$IOS" in /tmp/ios27-24B119) ;; *) echo "Use the dedicated Linux staging directory"; exit 1 ;; esac
export BOARD=pagani
build=${PAGANI_BUILD:-$(tr -d '\r\n' < "$project/private/wsl-builddir.txt")}
export XNUDEPS="$build/deps" XNU_SRC="$build/xnu" DARWIN_SDK="$build/sdks/iPhoneOS16.5.sdk"
export OBJ="$IOS/pagani-obj" LDID="$IOS/bin/ldid" PACSTRIP="$IOS/bin/pacstrip"
export PATH="$IOS/bin:$XNUDEPS/host/bin:$PATH"
export XNU_CLANG_DIR=/usr/lib/llvm-21/bin
export WORK="$IOS/pagani-image-tree" LAUNCHDAEMONS="$IOS/pagani-jobs"
export JB=0 SHARE=1
test -e "$IOS/rootfs/.done" && test -e "$IOS/cryptex/os/.done" || exit 1
test -s "$IOS/var.skel" && test -x "$LDID" && test -x "$PACSTRIP" || exit 1
mkdir -p "$OBJ"
case "${1:-}" in
  tone)
    original=$(realpath -e -- "$2")
    [[ "$original" =~ ^/tmp/ios27-24B119/overlay\.[a-zA-Z0-9]{8}$ ]] || exit 2
    candidate=$(mktemp -d "$IOS/overlay.XXXXXXXX")
    echo "$candidate"
    source darwin/userland/env.sh
    tree="$candidate/root"
    cp -a "$original/root" "$tree"
    apfs-tool cat "$original/root-virt.apfs" /sbin/launchd | cmp - "$tree/sbin/launchd"
    # Keep this test in the virtual machine. No amplifier or physical speaker.
    $DYN -framework CoreFoundation -framework AudioToolbox -framework Foundation -lobjc \
        -o "$tree/bin/sound_test" components/audio/sound_test.c
    pac_strip "$tree/bin/sound_test"
    "$LDID" -S "$tree/bin/sound_test"
    printf '/hakios/bin/sound_test level 0.02 wait 85 tone 1 523 659\n/bin/ps -A\n' > "$tree/etc/rc.jobs"
    dest="$candidate/root-virt.apfs"
    python3 tools/apfs/mkapfs.py -z --plain sbin -o "$dest" hakios="$tree"
    "$IOS/local/usr/sbin/apfsck" "$dest"
    for path in sbin/launchd bin/sound_test etc/rc.jobs; do
      apfs-tool cat "$dest" "/$path" | cmp - "$tree/$path"
    done
    sha256sum "$dest"
    ;;
  audio-root)
    candidate=$(realpath -e -- "$2")
    [[ "$candidate" =~ ^/tmp/ios27-24B119/headsets-system\.[a-zA-Z0-9]{8}$ ]] || exit 2
    test ! -e "$candidate/root-audio.apfs" && test ! -e "$candidate/root-audio-qemu.apfs" || exit 2
    source darwin/userland/env.sh
    tree=$(mktemp -d "$candidate/bootstrap.XXXXXXXX")/root
    template="$IOS/offscreen.4Ej7s4Qc/root"
    test -d "$template" && test -f "$OBJ/stage0virt" || exit 1
    cp -a "$template" "$tree"
    for part in sbin/launchd etc/inject.conf lib/libhakios.dylib lib/libpagani-log.dylib; do
      apfs-tool cat "$IOS/root-offscreen.apfs" "/$part" | cmp - "$tree/$part"
    done
    bundle="$tree/lib/HakiosAudio.driver"
    mkdir "$bundle"
    $DYN -DHAKIOS_IOS27 -bundle -framework CoreFoundation -o "$bundle/HakiosAudio" components/audio/audio_plugin.c
    pac_strip "$bundle/HakiosAudio"
    "$LDID" -S "$bundle/HakiosAudio"
    cp components/audio/audio_plugin.plist "$bundle/Info.plist"
    for variant in audio audio-qemu; do
      if [[ $variant == audio-qemu ]]; then
        cp "$OBJ/stage0virt" "$tree/sbin/launchd"
        printf '/bin/ps -A\nsleep 40\n/bin/ps -A\nsleep 40\n/bin/ps -A\n' > "$tree/etc/rc.jobs"
      fi
      dest="$candidate/root-$variant.apfs"
      python3 tools/apfs/mkapfs.py -z --plain sbin -o "$dest" hakios="$tree"
      "$IOS/local/usr/sbin/apfsck" "$dest"
      for part in sbin/launchd lib/HakiosAudio.driver/HakiosAudio lib/HakiosAudio.driver/Info.plist; do
        apfs-tool cat "$dest" "/$part" | cmp - "$tree/$part"
      done
      sha256sum "$dest"
    done
    ;;
  root|probe|overlay)
    if [[ $1 == overlay ]]; then
      candidate=$(realpath -e -- "$2")
      if [[ ${PKX_RAM_BUILD:-0} == 1 ]]; then
        [[ "$candidate" =~ ^/dev/shm/pagani-24B119-${UID}/overlay\.[a-zA-Z0-9]{8}$ ]] || exit 2
        [[ $(stat -c '%u:%a' -- "$candidate" "${candidate%/*}" | sort -u) == "$UID:700" ]] || exit 2
      else
        [[ "$candidate" =~ ^/tmp/ios27-24B119/overlay\.[a-zA-Z0-9]{8}$ ]] || exit 2
      fi
      OBJ="$candidate/obj"
      mkdir -p "$OBJ"
    fi
    cc=(xnu-clang -arch arm64 -Os -static -nostdlib -ffreestanding -fno-stack-protector
        -fno-builtin -Wall -Wextra -Ilib/libmini)
    "${cc[@]}" -c lib/libmini/mini.c -o "$OBJ/mini.o"
    "${cc[@]}" -c lib/libmini/start.S -o "$OBJ/start.o"
    make_static_program() {
      local name=$1 source=$2
      "${cc[@]}" -c "$source" -o "$OBJ/$name.o"
      "$XNU_CLANG_DIR/ld64.lld" -arch arm64 -platform_version 2 16.5 16.5 -e _start \
        -no_adhoc_codesign -no_fixup_chains -headerpad 0x400 \
        -o "$OBJ/$name.lld" "$OBJ/$name.o" "$OBJ/mini.o" "$OBJ/start.o"
      python3 kernel/host/llvm/place-kernel.py --program "$OBJ/$name.lld" "$OBJ/$name"
      chmod 755 "$OBJ/$name"
      "$LDID" -Cadhoc -S "$OBJ/$name"
      llvm-objdump --macho --private-headers "$OBJ/$name" > "$OBJ/$name.headers"
      grep -q 'cmd LC_UNIXTHREAD' "$OBJ/$name.headers"
      if grep -qE 'cmd LC_(MAIN|LOAD_DYLINKER|LOAD_DYLIB)' "$OBJ/$name.headers"; then exit 1; fi
    }
    if [[ $1 == overlay ]]; then
      tree="$candidate/root"
      if [[ -f "$tree/localization/System/Library/PrivateFrameworks/FontServices.framework/CorePrivate/PingFangUI.ttc" ]]; then
        source darwin/userland/env.sh
        observer="$tree/lib/libpagani-setup.dylib"
        if [[ -f "$candidate/controller-offline" ]]; then
          service="$tree/lib/libpagani-controller.dylib"
          python3 -B "$project/tools/pagani_controller.py" "$candidate/pagani-controller.c" \
              "$(cat "$candidate/controller-offline")"
          $DYN -fblocks -dynamiclib -install_name /hakios/lib/libpagani-controller.dylib \
              -o "$service" "$candidate/pagani-controller.c"
          pac_strip "$service"
          "$LDID" -S "$service"
        fi
        if [[ -f "$candidate/input-test" ]]; then
          python3 "$project/tools/pagani_input_build.py" "$US/src" "$OBJ/pagani-input.c" --observe-input
          $DYN -dynamiclib -install_name /hakios/lib/libhakios.dylib \
            -o "$tree/lib/libhakios.dylib" -framework CoreFoundation -framework IOKit \
            -lobjc -I"$US/src" "$OBJ/pagani-input.c"
          pac_strip "$tree/lib/libhakios.dylib"
          "$LDID" -S "$tree/lib/libhakios.dylib"
        fi
        if [[ -f "$tree/lib/HakiosMetal.bundle/HakiosMetal" ]]; then
          render_flags=()
          if [[ -f "$candidate/texture-test" ]]; then render_flags+=(-DPKX_SAMPLE_TEXTURE=1); fi
          if [[ -f "$candidate/input-test" ]]; then render_flags+=(-DPKX_PACE=1); fi
          $DYN "${render_flags[@]}" -framework Metal -framework IOSurface -framework IOKit -framework CoreFoundation -framework Foundation -lobjc \
            -o "$tree/bin/pkx_draw" "$project/tools/pagani_metal_test.m"
          pac_strip "$tree/bin/pkx_draw"
          "$LDID" -S "$tree/bin/pkx_draw"
        fi
        ui=setup
        ui_flags=()
        if [[ -f "$candidate/adaptive-test" ]]; then ui_flags+=(-DPKX_ADAPTIVE=1); fi
        if [[ -f "$candidate/demand-test" ]]; then ui_flags+=(-DPKX_DEMAND=1); fi
        if [[ -f "$candidate/pagani_prefetch_files.inc" ]]; then
          ui_flags+=(-DPKX_PREFETCH=1 -I"$candidate")
        fi
        if [[ -f "$candidate/input-test" ]]; then ui_flags+=(-DPKX_PACE=1); fi
        if [[ -f "$candidate/blur-test" ]]; then ui_flags+=(-DPKX_BLUR=1 -framework QuartzCore); fi
        if [[ -f "$candidate/scene-test" ]]; then ui_flags+=(-DPKX_SCENE=1); fi
        if [[ -f "$candidate/replica-test" ]]; then ui_flags+=(-DPKX_REPLICA=1); fi
        if [[ -f "$candidate/stock-read" ]]; then ui_flags+=(-DPKX_STOCK_READ=1); fi
        if [[ -f "$candidate/restore-test" ]]; then ui_flags+=(-DPKX_RESTORE_POSTER=1); fi
        if [[ -f "$candidate/heic-test" ]]; then ui_flags+=(-DPKX_RESTORE_POSTER=1 -DPKX_HEIC_ONLY=1); fi
        if [[ -f "$candidate/still-test" ]]; then ui_flags+=(-DPKX_STATIC_HOME=1); fi
        if [[ -f "$candidate/geometry-test" ]]; then ui_flags+=(-DPKX_SCREEN_CLASS=1); fi
        if [[ -f "$candidate/track-edge" ]]; then ui_flags+=(-DPKX_TRACK_EDGE=1); fi
        if [[ -f "$candidate/turnaround-test" ]]; then ui_flags+=(-DPKX_TURNAROUND=1); fi
        if [[ -f "$candidate/palette-test" ]]; then ui_flags+=(-DPKX_PALETTE=1); fi
        if [[ -f "$candidate/studio-test" ]]; then ui_flags+=(-DPKX_STUDIO=1); fi
        if [[ -f "$candidate/watch-test" && -f "$candidate/studio-test" ]]; then ui_flags+=(-DPKX_WATCH_APP=1); fi
        if [[ -f "$candidate/offline-queue" ]]; then ui_flags+=(-DPKX_OFFLINE_QUEUE=1); fi
        if [[ -f "$candidate/first-page-test" && -f "$candidate/studio-test" ]]; then ui_flags+=(-DPKX_FIRST_PAGE=1); fi
        if [[ -f "$candidate/icon-test" ]]; then ui_flags+=(-DPKX_STATIC_ICON=1); fi
        if [[ -f "$candidate/nav-test" ]]; then ui_flags+=(-DPKX_NAV_TEST=1); fi
        if [[ -f "$candidate/hands-on" ]]; then ui_flags+=(-DPKX_HANDS_ON=1); fi
        if [[ -f "$candidate/poster-test" ]]; then
          ui_flags+=(-DPKX_POSTER=1)
          poster="$tree/lib/libpagani-poster.dylib"
          pflags=()
          if [[ ( -f "$candidate/gallery" || -f "$candidate/early" ) && -f "$candidate/dual128" ]]; then
            pflags+=(-DPKX_GALLERY=1)
            ui_flags+=(-DPKX_QUEUE=1 -DPKX_DEADLINE=1 -DPKX_GALLERY=1)
            if [[ -f "$candidate/early" ]]; then
              pflags+=(-DPKX_EARLY=1)
              ui_flags+=(-DPKX_EARLY=1)
              if [[ -f "$candidate/relay" ]]; then
                pflags+=(-DPKX_RELAY=1)
                ui_flags+=(-DPKX_RELAY=1)
              fi
            fi
          fi
          if [[ -f "$candidate/demand-test" ]]; then pflags+=(-DPKX_DEMAND=1); fi
          if [[ -f "$candidate/pagani_prefetch_files.inc" ]]; then pflags+=(-DPKX_PREFETCH=1); fi
          if [[ -f "$candidate/tempo" && -f "$candidate/dual128" ]]; then
            pflags+=(-DPKX_SIGNAL=1 -DPKX_PULSE=1 -DPKX_TEMPO=1)
            ui_flags+=(-DPKX_SIGNAL=1 -DPKX_PULSE=1 -DPKX_TEMPO=1)
            if [[ -f "$candidate/dawn" ]]; then
              pflags+=(-DPKX_DAWN=1)
              ui_flags+=(-DPKX_DAWN=1)
            fi
          elif [[ -f "$candidate/pulse" && -f "$candidate/dual128" ]]; then
            pflags+=(-DPKX_SIGNAL=1 -DPKX_PULSE=1)
            ui_flags+=(-DPKX_SIGNAL=1 -DPKX_PULSE=1)
          elif [[ -f "$candidate/signal" && -f "$candidate/dual128" ]]; then
            pflags+=(-DPKX_SIGNAL=1)
            ui_flags+=(-DPKX_SIGNAL=1)
          elif [[ -f "$candidate/geometry-test" ]]; then
            pflags+=(-DPKX_COLLECTION=1 -framework Foundation -framework QuartzCore)
          fi
          if [[ -f "$candidate/phase-test" ]]; then
            ui_flags+=(-DPKX_PHASE=1)
            pflags+=(-DPKX_PHASE=1)
          fi
          $DYN -dynamiclib -install_name "/hakios/lib/libpagani-poster.dylib" \
              -o "$poster" -lobjc "${pflags[@]}" "$project/tools/pagani_poster.m"
          pac_strip "$poster"
          "$LDID" -S "$poster"
        fi
        if [[ -f "$tree/var/mobile/Library/Preferences/com.apple.purplebuddy.plist" ]]; then
          ui=home
          observer="$tree/lib/libpagani-home.dylib"
          if [[ -f "$tree/var/mobile/Library/Preferences/com.apple.purplebuddy.notbackedup.plist" ]]; then
            ui_flags+=(-DPKX_FRESH_INSTALL=1)
            if [[ -f "$tree/etc/pkx-desktop-24B119" ]]; then
              ui_flags+=(-DPKX_GUEST_DESKTOP=1)
              if [[ -f "$tree/etc/pkx-offline-24B119" ]]; then
                ui_flags+=(-DPKX_OFFLINE_SHELL=1)
              fi
            fi
          fi
        fi
        if [[ -f "$candidate/dual128" ]]; then ui_flags+=(-DPKX_DUAL128=1); fi
        if [[ -f "$candidate/same" && -f "$candidate/dual128" ]]; then ui_flags+=(-DPKX_SAME=1); fi
        if [[ -f "$candidate/queue" && -f "$candidate/dual128" ]]; then ui_flags+=(-DPKX_QUEUE=1); fi
        if [[ -f "$candidate/deadline" && -f "$candidate/dual128" ]]; then ui_flags+=(-DPKX_QUEUE=1 -DPKX_DEADLINE=1); fi
        if [[ -f "$candidate/account" && -f "$candidate/dual128" ]]; then ui_flags+=(-DPKX_ACCOUNT=1); fi
        if [[ -f "$candidate/fair" && -f "$candidate/dual128" ]]; then ui_flags+=(-DPKX_FAIR=1); fi
        if [[ -f "$candidate/latency" && -f "$candidate/dual128" ]]; then ui_flags+=(-DPKX_LATENCY=1); fi
        ui_source="$project/tools/pagani_$ui.m"
        if [[ -f "$candidate/unlock-observe" ]]; then
          test "$ui" = home && test ! -f "$candidate/hands-on"
          ui_source="$candidate/pagani-home.m"
          cp -- "$project/tools/pagani_home.m" "$ui_source"
          python3 -B "$project/tools/pagani_unlock.py" --observer "$ui_source" "$project"
          ui_flags+=(-I"$project/tools")
        fi
        $DYN -dynamiclib -install_name "/hakios/lib/libpagani-$ui.dylib" \
          -framework UIKit -framework CoreGraphics -framework CoreText -framework CoreFoundation -framework Foundation -lobjc \
          -o "$observer" "${ui_flags[@]}" "$ui_source"
        pac_strip "$observer"
        "$LDID" -S "$observer"
        if [[ -f "$candidate/hands-on" ]]; then
          test "$ui" = home
          grep -qaF "PKX-WALL fps=" "$observer"
          if grep -qaE 'pkx-motion|pkx-edge|PKX-CHART id=|PKX-ART |PKX-FX grid |PKXActiveObserver' "$observer"; then
            echo "Unexpected calibration code in the hands-on version" >&2
            exit 1
          fi
        fi
      fi
      variants=(phone virt)
      if [[ -f "$candidate/dual128" ]]; then
        variants=(phone)
        cc+=(-Iinit)
        make_static_program init-dual "$candidate/init-dual.c"
        cp "$OBJ/init-dual" "$tree/sbin/init"
      fi
      for variant in "${variants[@]}"; do
        dest="$candidate/root-$variant.apfs"
        test ! -e "$dest" || exit 2
        make_static_program "$variant" "$candidate/$variant.c"
        cp "$OBJ/$variant" "$tree/sbin/launchd"
        extra_apfs=()
        if [[ -f "$candidate/geometry-test" ]]; then extra_apfs+=(--slack 156); fi
        if [[ -f "$candidate/restore-test" ]]; then
          # Temporary read-only helper. Keep the firmware and system volumes intact.
          extra_apfs+=(--slack 40)
        fi
        pack_script=(tools/apfs/mkapfs.py)
        if [[ -f "$candidate/core-image" ]]; then
          test -f "$candidate/geometry-test"
          test ! -e "$candidate/restore-test"
          extra_apfs=(--slack 96)
          pack_script=("$project/tools/pagani_zlib.py" "$candidate")
        fi
        python3 -B "${pack_script[@]}" -z --plain sbin --plain fw "${extra_apfs[@]}" -o "$dest" hakios="$tree"
        "$IOS/local/usr/sbin/apfsck" "$dest"
        if [[ -f "$candidate/restore-test" ]]; then
          apfs-tool cat "$dest" /wall/D83-HOME.jpg | cmp - "$tree/wall/D83-HOME.jpg"
        fi
        if [[ -f "$candidate/poster-test" ]]; then
          apfs-tool cat "$dest" /lib/libpagani-poster.dylib | cmp - "$poster"
        fi
        if [[ -f "$candidate/input-test" ]]; then
          apfs-tool cat "$dest" /lib/libhakios.dylib | cmp - "$tree/lib/libhakios.dylib"
        fi
        if [[ -f "$tree/lib/libpagani-home.dylib" ]]; then
          if [[ -f "$candidate/controller-offline" ]]; then
            apfs-tool cat "$dest" /lib/libpagani-controller.dylib | cmp - "$tree/lib/libpagani-controller.dylib"
          fi
          for path in etc/var.skel etc/inject.conf lib/libpagani-home.dylib \
              var/mobile/Library/Preferences/com.apple.purplebuddy.plist; do
            apfs-tool cat "$dest" "/$path" | cmp - "$tree/$path"
          done
          if [[ -f "$tree/var/mobile/Library/Preferences/com.apple.purplebuddy.notbackedup.plist" ]]; then
            if [[ -f "$tree/etc/pkx-desktop-24B119" ]]; then
              apfs-tool cat "$dest" /etc/pkx-desktop-24B119 | cmp - "$tree/etc/pkx-desktop-24B119"
              if [[ -f "$tree/etc/pkx-offline-24B119" ]]; then
                apfs-tool cat "$dest" /etc/pkx-offline-24B119 | cmp - "$tree/etc/pkx-offline-24B119"
              fi
            fi
            for file in com.apple.purplebuddy.notbackedup.plist com.apple.migration.plist; do
              path="var/mobile/Library/Preferences/$file"
              apfs-tool cat "$dest" "/$path" | cmp - "$tree/$path"
            done
          fi
        fi
        if [[ -f "$tree/lib/HakiosMetal.bundle/HakiosMetal" ]]; then
          for path in bin/pkx_draw lib/libannibaleair.dylib lib/HakiosMetal.bundle/Info.plist \
              lib/HakiosMetal.bundle/HakiosMetal etc/rc.jobs; do
            apfs-tool cat "$dest" "/$path" | cmp - "$tree/$path"
          done
        fi
        if [[ -d "$tree/shaders" ]]; then
          while IFS= read -r -d '' shader; do
            apfs-tool cat "$dest" "/${shader#"$tree"/}" | cmp - "$shader"
          done < <(find "$tree/shaders" -name '*.metallib' -type f -print0)
        fi
        if [[ -d "$tree/fw" ]]; then
          for file in "$tree"/fw/gen80000_*; do
            apfs-tool cat "$dest" "/fw/${file##*/}" | cmp - "$file"
          done
        fi
        for path in sbin/launchd lib/HakiosAudio.driver/HakiosAudio overlay/xpc/launchd.plist \
            overlay/Audio/Plug-Ins/usbaudio.bundle/usbaudiod \
            overlay/UserNotifications/Bundles/com.apple.safetyalerts.gen.bundle/safetyAlertsSettings.loctable; do
          apfs-tool cat "$dest" "/$path" | cmp - "$tree/$path"
        done
        sha256sum "$dest"
      done
      exit 0
    fi
    if [[ $1 == probe ]]; then
      make_static_program pagani_pid1 "$project/tools/pagani_pid1.c"
      tree=$(mktemp -d "$IOS/probe-root.XXXXXXXX")
      mkdir -p "$tree"/{sbin,dev,etc}
      cp "$OBJ/pagani_pid1" "$tree/sbin/launchd"
      python3 tools/apfs/mkapfs.py --plain sbin -o "$IOS/probe-pid1.apfs" hakios="$tree"
      "$IOS/local/usr/sbin/apfsck" "$IOS/probe-pid1.apfs"
      apfs-tool cat "$IOS/probe-pid1.apfs" /sbin/launchd | cmp - "$OBJ/pagani_pid1"
      exit 0
    fi
    for app in init child stage0 stage0dsu; do
      make_static_program "$app" "init/$app.c"
    done
    # mkapfs preserves the source root's mode. Keep the outer directory
    # private, but let mobile traverse the volume mounted at /hakios.
    tree=$(mktemp -d "$IOS/bootstrap.XXXXXXXX")/root
    mkdir -m 755 "$tree"
    mkdir -p "$tree"/{dev,flash,sbin,etc,share,bin,lib,var/keybags,var/mobile/Library/Preferences}
    cp "$OBJ/init" "$tree/sbin/init"
    cp "$OBJ/child" "$tree/bin/child"
    cp "$OBJ/stage0dsu" "$tree/sbin/launchd"
    cp userland/userland/rc.launchd "$tree/etc/rc"
    printf '/bin/ps -A\n' > "$tree/etc/rc.jobs"
    printf 'Darwin with iOS 27.2 24B119 iPhone16,1, HakiOS on pagani\n' > "$tree/etc/motd"
    printf '127.0.0.1 localhost\n::1 localhost\n' > "$tree/etc/hosts"
    touch "$tree/etc/inject.conf"
    cp "$IOS/var.skel" "$tree/etc/var.skel"
    python3 - "$tree" <<'PY'
import plistlib,sys
from pathlib import Path
t=Path(sys.argv[1])
(t/'share/pattern.bin').write_bytes(bytes((i*31+(i>>8)) & 255 for i in range(300000)))
entries={'keybags/persona.kb':(0,dict(UsePersonaManifestVersion=1,UsePersonaGenerationID=1,UserPersonaDictionary={})),
    'mobile/Library/Preferences/com.apple.migration.plist':(501,dict(LastSystemVersion='24B119',DMLastMigrationResults=dict(success=True,buildVersion='24B119')))}
s=t/'etc/var.skel'
text=s.read_text().replace('l\t/usr/share/zoneinfo\t','l\t/usr/share/zoneinfo.default\t')
text+='d\t700\t0\t0\t/private/var/keybags\nd\t700\t501\t501\t/private/var/mobile/tmp\n'
for d in ('dmd','dmd/Policies','dmd/ConfigurationEngine','CoreDuet','CoreDuet/Knowledge','IdentityServices','IdentityServices/PDS'):
    path='/private/var/mobile/Library/'+d
    if '\t'+path+'\n' not in text: text+=f'd\t700\t501\t501\t{path}\n'
for name,(uid,data) in entries.items():
    (t/'var'/name).write_bytes(plistlib.dumps(data,fmt=plistlib.FMT_BINARY))
    text+=f'f\t600\t{uid}\t{uid}\t/private/var/{name}\t/var/{name}\n'
s.write_text(text)
PY
    python3 tools/apfs/mkapfs.py -z --plain sbin -o "$IOS/root-pagani.apfs" hakios="$tree"
    # Same bootstrap with a virtio read-only disk for a host test.
    sed 's@/dev/ufs_dsu@/dev/rvblk0@g' init/stage0dsu.c > "$OBJ/stage0virt.c"
    make_static_program stage0virt "$OBJ/stage0virt.c"
    cp "$OBJ/stage0virt" "$tree/sbin/launchd"
    if [[ ${QEMU_DISPLAY:-0} == 1 ]]; then
      # Userland support shared with the optional offscreen phone probe.
      source darwin/userland/env.sh
      make_display_lib() {
        local name=$1
        shift
        local dest="$tree/lib/$name.dylib"
        $DYN -dynamiclib -install_name "/hakios/lib/$name.dylib" -o "$dest" "$@"
        pac_strip "$dest"
        "$LDID" -S "$dest"
      }
      if [[ ${PAGANI_HID:-0} == 1 ]]; then
        python3 "$project/tools/pagani_input_build.py" "$US/src" "$OBJ/pagani-input.c"
        make_display_lib libhakios -framework CoreFoundation -framework IOKit -lobjc -I"$US/src" "$OBJ/pagani-input.c"
      else
        make_display_lib libhakios -framework CoreFoundation -framework IOKit -lobjc "$US/src/inject.c"
      fi
      make_display_lib libpagani-log -framework CoreFoundation -lobjc darwin/userland/uncaught.c darwin/userland/console_log.c "$project/tools/pagani_ui.c"
      make_display_lib libhakios-backlight -framework CoreFoundation -lobjc components/brightness/inject_backlight.c
      make_display_lib libhakios-poster -framework CoreFoundation -lobjc components/wallpaper/inject_poster.c
      printf '%s\n' '/hakios/lib/libhakios.dylib backboardd containermanagerd containermanagerd_system' \
        '/hakios/lib/libpagani-log.dylib SpringBoard backboardd' \
        '/hakios/lib/libhakios-poster.dylib PosterBoard' \
        '/hakios/lib/libhakios-backlight.dylib SpringBoard' > "$tree/etc/inject.conf"
      for app in frontboard springboard; do
        dest="mobile/Library/Preferences/com.apple.$app.plist"
        python3 -c 'import plistlib,sys; plistlib.dump(dict(FBLaunchWatchdogScale=20.),open(sys.argv[1],"wb"),fmt=plistlib.FMT_BINARY)' "$tree/var/$dest"
        printf 'f\t600\t501\t501\t/private/var/%s\t/var/%s\n' "$dest" "$dest" >> "$tree/etc/var.skel"
      done
      for i in {1..12}; do printf 'sleep 90\n/bin/ps -A\n' >> "$tree/etc/rc.jobs"; done
      if [[ ${PAGANI_OFFSCREEN:-0} == 1 ]]; then
        phone_tree=$(mktemp -d "$IOS/offscreen.XXXXXXXX")/root
        mkdir -m 755 "$phone_tree"
        cp -a "$tree"/. "$phone_tree/"
        cp "$OBJ/stage0dsu" "$phone_tree/sbin/launchd"
        printf '/bin/ps -A\nsleep 15\n/bin/ps -A\nsleep 45\n/bin/ps -A\nsleep 50\n/bin/ps -A\nsleep 155\n/bin/ps -A\n' > "$phone_tree/etc/rc.jobs"
        python3 tools/apfs/mkapfs.py -z --plain sbin -o "$IOS/root-offscreen.apfs" hakios="$phone_tree"
        "$IOS/local/usr/sbin/apfsck" "$IOS/root-offscreen.apfs"
        apfs-tool cat "$IOS/root-offscreen.apfs" /sbin/launchd | cmp - "$OBJ/stage0dsu"
        for dir in / /lib; do
          apfs-tool stat "$IOS/root-offscreen.apfs" "$dir" | grep -E '^mode +040755 +uid 0 +gid 0$'
        done
        for lib in "$phone_tree"/lib/*.dylib; do
          apfs-tool cat "$IOS/root-offscreen.apfs" "/lib/${lib##*/}" | cmp - "$lib"
        done
      fi
    fi
    python3 tools/apfs/mkapfs.py -z --plain sbin -o "$IOS/root-qemu.apfs" hakios="$tree"
    apfs-tool stat "$IOS/root-qemu.apfs" / | grep -E '^mode +040755 +uid 0 +gid 0$'
    for image in "$IOS"/root-{pagani,qemu}.apfs; do
      "$IOS/local/usr/sbin/apfsck" "$image"
      apfs-tool stat "$image" /sbin/launchd
      apfs-tool stat "$image" /flash
      apfs-tool cat "$image" /sbin/init | cmp - "$OBJ/init"
    done
    apfs-tool cat "$IOS/root-pagani.apfs" /sbin/launchd | cmp - "$OBJ/stage0dsu"
    ;;
  system|system-headsets)
    # Never replace the APFS backing the existing disabled DSU. Each
    # experimental system image gets its own tree, daemon cache and file.
    system_out="$IOS/system-pagani.apfs"
    if [[ $1 == system-headsets ]]; then
      destination=$(mktemp -d "$IOS/headsets-system.XXXXXXXX")
      export WORK="$destination/tree" LAUNCHDAEMONS="$destination/jobs"
      system_out="$destination/system-headsets.apfs"
      echo "Isolated system image $system_out"
    fi
    export PAGANI_HEADSETS=1
    test -s "$OBJ/stage0"
    test -s "$IOS/cache-verified.json"
    test ! -e "$WORK" && test ! -e "$system_out" || { echo "Existing system preserved. Use system-headsets."; exit 1; }
    mkdir -p "$LAUNCHDAEMONS" "$IOS/job-input"
    ln -sfn "$IOS/rootfs" "$IOS/job-input/rootfs"
    ln -sfn "$IOS/cryptex/os" "$IOS/job-input/cryptex"
    cp userland/userland/launchd/demo.plist "$LAUNCHDAEMONS/"
    ALLOW="audio bluetooth" python3 userland/userland/mkjobs.py --rest "$IOS/job-input/rootfs" "$LAUNCHDAEMONS" \
      com.apple.notifyd com.apple.cfprefsd.xpc.daemon com.apple.cfprefsd.xpc.daemon.system com.apple.logd \
      com.apple.syslogd com.apple.distnoted.xpc.daemon com.apple.diagnosticd com.apple.fseventsd \
      com.apple.containermanagerd com.apple.containermanagerd.system com.apple.runningboardd \
      com.apple.backboardd com.apple.mobile.usermanagerd com.apple.mobilegestalt.xpc com.apple.lsd \
      com.apple.powerd com.apple.analyticsd com.apple.logd_helper com.apple.iconservices.iconservicesagent \
      com.apple.pluginkit.pkd com.apple.SpringBoard com.apple.wifid com.apple.mobile.lockdown \
      com.apple.usbaudiod com.apple.bluetoothaudiod com.apple.bluetoothd com.apple.audiomxd
    python3 -u darwin/tools/mkimage26.py --prune --dsu "$system_out"
    "$IOS/local/usr/sbin/apfsck" "$system_out"
    sha256sum "$system_out"
    ;;
  *) echo "usage: pagani_build.sh root|probe|system|system-headsets|audio-root DIR|overlay DIR|tone DIR"; exit 2 ;;
esac
