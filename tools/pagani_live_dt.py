"""Allow per-boot RPC IDs and the two observed normal Android boot reasons."""
import argparse
from pathlib import Path
from pagani_live_dt_reference import canonical, refresh as checked_refresh

root = Path(__file__).resolve().parents[1]
path = root/"private/ios27-24B119/build/dsu-test/live.dtb"


def refresh(target, serial):
    return checked_refresh(root, target, serial)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--serial", required=True)
    print("PKX110 DT verified, only RPC identifiers and normal/reboot may change",
          refresh(path, parser.parse_args().serial))
