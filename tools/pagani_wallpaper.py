"""Adapt D83 collection manifests to the guest's actual point size.

Match WallpaperKit's screen class in a new read-only guest tree. No changes
to the source tree, HEIC assets, animation states or display resolution.
"""
from pathlib import Path, PurePosixPath
import plistlib
import shutil

SOURCE_CLASS="393w-852h@3x~iphone"
PANEL_CLASS="405w-880h@3x~iphone"
D83="Titanium-D83-D84.wallpaperCollection"


def for_screen(meta,screen=PANEL_CLASS):
    if (meta["productTypes"]!=["iPhone16,1"] or meta["logicalScreenClass"]!=SOURCE_CLASS or
            meta["identifier"] not in {7575,7580,7585,7590}):
        raise ValueError("unexpected D83 descriptor")
    def rename(v):
        if isinstance(v,str):
            return v.replace(SOURCE_CLASS,screen)
        if isinstance(v,dict):
            return {k:rename(x) for k,x in v.items()}
        if isinstance(v,list):
            return [rename(x) for x in v]
        return v
    return dict(meta,logicalScreenClass=screen,assets=rename(meta["assets"]))


def make_collection(src:Path,dst:Path,screen=PANEL_CLASS):
    if screen not in {PANEL_CLASS,"406w-880h@3x~iphone"} or dst.exists() or dst.is_symlink():
        raise ValueError("fresh wallpaper metadata directory required")
    count=0
    stock=PurePosixPath("/hakios/wall-stock")
    dst.mkdir()
    for item in sorted(src.iterdir()):
        if item.is_symlink():
            raise ValueError("collection root must contain ordinary bundles")
        if item.name==D83:
            continue
        if item.is_file():
            shutil.copyfile(item,dst/item.name)
        else:
            (dst/item.name).symlink_to(stock/item.name)
    # Real directories at all levels visited by the collection enumerator.
    # Only the large, unmodified image sets refer back to the stock mount.
    for item in sorted((src/D83).rglob("*")):
        rel=item.relative_to(src)
        if 'assets' in rel.parts[:-1]:
            continue
        new=dst/rel.as_posix().replace(SOURCE_CLASS,screen)
        if item.is_symlink():
            raise ValueError("unexpected source symlink")
        if item.is_dir():
            if item.name=="assets":
                new.parent.mkdir(parents=True,exist_ok=True)
                new.symlink_to(stock/rel.as_posix())
                count+=1
            else:
                new.mkdir(parents=True,exist_ok=True)
            continue
        if item.stat().st_size>131072:
            raise ValueError("unexpected asset outside image directory")
        new.parent.mkdir(parents=True,exist_ok=True)
        if item.name=="Wallpaper.plist":
            data=for_screen(plistlib.loads(item.read_bytes()),screen)
            new.write_bytes(plistlib.dumps(data,fmt=plistlib.FMT_BINARY))
        else:
            shutil.copyfile(item,new)
    known=set()
    for item in sorted((dst/D83/"Wallpapers").glob("*.wallpaper/Wallpaper.plist")):
        wall=plistlib.loads(item.read_bytes())
        known.add(wall["identifier"])
        variant=wall["assets"]["lockAndHome"]["default"]
        for key in ("backgroundAnimationFileName","floatingAnimationFileNameKey"):
            name=variant[key]
            if Path(name).name!=name or screen not in name:
                raise ValueError("bad animation metadata")
            app=item.parent/name
            assert (app/"main.caml").is_file() and (app/"index.xml").is_file()
            assert (app/"assets").is_symlink()
    if count!=8 or known!={7575,7580,7585,7590}:
        raise ValueError("incomplete D83 collection")
