"""Build a bounded read plan from the installed 24B119 resources."""
import json
import struct
from pagani_wallpaper import D83, SOURCE_CLASS, PANEL_CLASS

MIB = 1024 * 1024
APPS = """Preferences MobileMail MobileNotes Photos MobileCal MobileTimer Maps
AppStore Health Passbook FaceTime AppleTV Home Camera MobilePhone MobileSafari
MobileSMS Music Calculator Reminders Games""".split()


def ranges(path):
    size = path.stat().st_size
    if size <= 3*MIB:
        return [(0, size)]
    # Large CoreUI catalogs end with BOM block and variable tables.
    with path.open('rb') as f:
        header = f.read(32)
    if header[:8] != b'BOMStore':
        raise ValueError(path)
    index, length, variables, count = struct.unpack('>4I', header[16:])
    start = min(index, variables)
    end = max(index + length, variables + count)
    if not 65536 <= start < end <= size or end-start > 3*MIB:
        raise ValueError(path)
    return [(0, 65536), (start, end-start)]


def plan(root):
    wall = root/'Library/Wallpaper/Collections'/D83/'Wallpapers/7580.Titanium_Blue-D83.wallpaper'
    files = {p.name:p for p in wall.glob('*.ca/assets/*') if p.is_file()}
    locks = [files.pop(name) for name in ('LOCK.HEIC', 'LOCK_FLOATING.HEIC')]
    library = root/'System/Library'
    private = library/'PrivateFrameworks'
    apps = [root/'Applications'/(name+'.app') for name in APPS]
    icons = [p for app in apps for p in sorted(app.glob('*60x60@2x.png'))]
    if len(icons) != len(apps) or {p.parent for p in icons} != set(apps):
        raise ValueError('expected one stock 60x60 icon per app')
    symbols = private/'SFSymbols.framework'
    core = [apps[0]/'Assets.car', library/'CoreServices/IconsetResources.bundle/Assets.car',
            symbols/'CoreGlyphsPriority.bundle/Assets.car', symbols/'CoreGlyphs.bundle/Assets.car',
            symbols/'CoreGlyphsPrivate.bundle/Assets.car', symbols/'metadata/metadata.store']
    core += [private/(name+'.framework')/'Assets.car' for name in
             ('Preferences','SettingsFoundation','IconFoundation','SpringBoardHome')]
    bundles = sorted((library/'PreferenceBundles').glob('*.bundle/Assets.car'))
    extra = [library/'CoreServices/SpringBoard.app/Assets.car']
    extra += [p for p in bundles if p.stat().st_size <= MIB]
    extra += sorted((app/'Assets.car' for app in apps[1:] if (app/'Assets.car').is_file()),
                    key=lambda p:p.stat().st_size)
    animations = sorted(wall.glob('*.ca/main.caml'))
    if len(animations) != 2 or any(SOURCE_CLASS not in p.parent.name for p in animations):
        raise ValueError('unexpected wallpaper animation layout')
    groups = [locks + animations, icons + core,
              sorted(files.values()), extra]
    total = 0
    for stage, paths in enumerate(groups):
        for path in paths:
            if path.is_symlink() or not path.is_file():
                raise ValueError(path)
            name = '/' + path.relative_to(root).as_posix().replace(SOURCE_CLASS, PANEL_CLASS)
            spans = ranges(path)
            size = sum(n for _, n in spans)
            if total + size > 40*MIB and stage == 3:
                continue
            total += size
            if not size or total > 40*MIB:
                raise ValueError(path)
            for offset, length in spans:
                yield (name, offset, length, stage)


def emit(root, dest):
    rows = list(plan(root))
    if len(rows) > 128 or {r[3] for r in rows} != set(range(4)):
        raise ValueError('unexpected prefetch plan')
    dest.write_text(''.join('{%s,%d,%d,%d},\n' % (json.dumps(p), o, n, s) for p,o,n,s in rows))
