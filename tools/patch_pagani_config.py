"""Apply the verified OnePlus 13T bring-up settings to an OpenCore EFI folder."""
from __future__ import annotations

import argparse
import json
import plistlib
from pathlib import Path


APPLE_GUID = "7C436110-AB2A-4BBB-A880-FE41995C9F82"
BOOT_ARGS = (
    "-v cpus=1 bootcpu=0 console_screen=1 console_scale=2 "
    "launchd_unsecure_cache=1 thermal=0 gpu=0 metal=0 ufs=0 "
    "rtc=0 backlight=0 touchscreen=0"
)


def patch(path: Path) -> None:
    efi = path / "EFI"
    config_path = efi / "OC/config.plist"
    config = plistlib.loads(config_path.read_bytes())

    fastboot = config["Booter"]["Fastboot"]
    fastboot["Product"] = "sun"
    config["Booter"]["Loader"]["FramebufferBase"] = 0xFC800000

    uefi = config["UEFI"]
    uefi["PayloadBase"] = 0xE8000000
    uefi["Output"].update({"Width": 1216, "Height": 2640, "Stride": 1216})

    config["PlatformInfo"]["Generic"].update(
        {
            "SystemProductName": "iPhone16,1",
            "SystemName": "iPhone 15 Pro",
            "System": "iOS",
            "Build": "24B119",
        }
    )
    config["PlatformInfo"]["Phone"].update(
        {"Codename": "pagani", "MarketName": "OnePlus 13T"}
    )
    config["NVRAM"]["Add"][APPLE_GUID]["boot-args"] = BOOT_ARGS
    config["Misc"]["Debug"]["ReturnAfter"] = 0
    config["Misc"]["Security"]["AllowFlashWrite"] = False

    generated = config.get("#Generated", {}).get("Config")
    if isinstance(generated, dict):
        generated["Booter"]["Fastboot"]["Product"] = "sun"
        generated["Booter"]["Loader"]["FramebufferBase"] = 0xFC800000
        generated["UEFI"]["PayloadBase"] = 0xE8000000
        generated["UEFI"]["Output"].update(
            {"Width": 1216, "Height": 2640, "Stride": 1216}
        )
        generated["PlatformInfo"]["Generic"].update(
            {
                "SystemProductName": "iPhone16,1",
                "SystemName": "iPhone 15 Pro",
                "System": "iOS",
                "Build": "24B119",
            }
        )
        generated["PlatformInfo"]["Phone"].update(
            {"Codename": "pagani", "MarketName": "OnePlus 13T"}
        )
        generated["NVRAM"]["Add"][APPLE_GUID]["boot-args"] = BOOT_ARGS

    config_path.write_bytes(plistlib.dumps(config, fmt=plistlib.FMT_XML, sort_keys=False))

    display_path = path / "dump/display.json"
    if display_path.is_file():
        display = json.loads(display_path.read_text())
        display.update({"width": 1216, "height": 2640})
        display_path.write_text(json.dumps(display, indent=1) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("efi", type=Path)
    args = parser.parse_args()
    patch(args.efi)
    print(f"patched {args.efi}")


if __name__ == "__main__":
    main()
