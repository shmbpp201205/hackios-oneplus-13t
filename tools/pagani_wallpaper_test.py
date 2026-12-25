"""Validate the metadata adaptation on a generated, resource-free fixture."""
import plistlib
from pathlib import Path
from tempfile import TemporaryDirectory
from pagani_wallpaper import D83, SOURCE_CLASS, PANEL_CLASS, make_collection


def test():
    with TemporaryDirectory() as tmp:
        root=Path(tmp)
        src=root/"stock"
        sheets=src/D83/"Wallpapers"
        keys=("backgroundAnimationFileName","floatingAnimationFileNameKey")
        for ident in (7575,7580,7585,7590):
            d=sheets/f"{ident}.wallpaper"
            variant={}
            for key in keys:
                name=f"{key}-{SOURCE_CLASS}.ca"
                variant[key]=name
                a=d/name
                (a/"assets").mkdir(parents=True)
                (a/"assets"/"original").write_bytes(b"test only")
                (a/"main.caml").write_bytes(b"animation")
                (a/"index.xml").write_bytes(b"index")
            meta={"productTypes":["iPhone16,1"],"logicalScreenClass":SOURCE_CLASS,
                  "identifier":ident,"assets":{"lockAndHome":{"default":variant}}}
            (d/"Wallpaper.plist").write_bytes(plistlib.dumps(meta))
        def snapshot():
            return {f.relative_to(src):f.read_bytes() for f in src.rglob("*") if f.is_file()}
        original=snapshot()
        out=root/"guest"
        make_collection(src,out)
        assert snapshot()==original
        for rel,v in original.items():
            dst=out/str(rel).replace(SOURCE_CLASS,PANEL_CLASS)
            if dst.name=="Wallpaper.plist":
                meta=plistlib.loads(dst.read_bytes())
                assert meta["logicalScreenClass"]==PANEL_CLASS
                assert meta["productTypes"]==["iPhone16,1"]
                assert meta["identifier"]==int(rel.parent.stem)
            elif dst.name=="original":
                assert dst.parent.is_symlink()
                assert dst.parent.readlink()==Path("/hakios/wall-stock")/rel.parent
            else:
                assert dst.read_bytes()==v
        try:
            make_collection(src,out)
            raise AssertionError("overwrote a populated collection")
        except ValueError:
            pass
        bad=sheets/"7580.wallpaper"/"Wallpaper.plist"
        meta=plistlib.loads(bad.read_bytes())
        meta["productTypes"]=["iPhone16,2"]
        bad.write_bytes(plistlib.dumps(meta))
        try:
            make_collection(src,root/"wrong")
            raise AssertionError("accepted a descriptor from a different phone")
        except ValueError:
            pass
        print("PASS 4 D83 descriptors, original images, unchanged animations, stale and foreign bundle rejection")


if __name__=="__main__":
    test()
