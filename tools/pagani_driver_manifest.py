"""Describe the exact locally built UI driver before constructing its RAM root."""
import hashlib
import json
from pathlib import Path
import re
import sys


FILES = ("libannibaleair.dylib", "HakiosMetal.bundle/Info.plist",
         "HakiosMetal.bundle/HakiosMetal")
ARCHIVE = "5ba412434d4727f7990a4e58f90d432b7dbfefe14b3744c1cf8020590e3ad272"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate_folder(folder, stage):
    if (folder.parent != stage or
            not re.fullmatch(r"metal\.[A-Za-z0-9]{8}", folder.name)):
        raise ValueError("Expected a local Metal build receipt")


def validate_data(folder, data):
    if (not isinstance(data, dict) or set(data) != {"format", "files", "archive"} or
            type(data["format"]) is not int or data["format"] != 1 or
            not isinstance(data["files"], dict) or
            set(data["files"]) != set(FILES) or data["archive"] != ARCHIVE):
        raise ValueError("Unexpected Metal receipt")
    for name, expected in data["files"].items():
        if (not isinstance(expected, str) or not re.fullmatch("[0-9a-f]{64}", expected) or
                digest(folder/"lib"/name) != expected):
            raise ValueError("Metal build changed: " + name)
    if digest(folder/"src/annibalemetal_archive.inc") != ARCHIVE:
        raise ValueError("Review binary archive support")


def load(path, stage):
    path = Path(path).resolve(strict=True)
    stage = Path(stage).resolve(strict=True)
    folder = path.parent
    if path.name != "graphics.json":
        raise ValueError("Expected a local Metal build receipt")
    validate_folder(folder, stage)
    data = json.loads(path.read_bytes())
    validate_data(folder, data)
    return folder/"lib", data["files"]


def write(folder):
    folder = Path(folder).resolve(strict=True)
    validate_folder(folder, folder.parent)
    data = dict(format=1, files={name: digest(folder/"lib"/name) for name in FILES},
                archive=digest(folder/"src/annibalemetal_archive.inc"))
    # Validate before replacing any previous receipt on an unsuccessful rebuild.
    validate_data(folder, data)
    path = folder/"graphics.json"
    path.write_text(json.dumps(data, indent=2)+"\n")
    load(path, folder.parent)
    return path


if __name__ == "__main__":
    print(write(sys.argv[1]))
