"""Read the local device selection without publishing its identifier."""
import os
from pathlib import Path
import re


def required_serial():
    value = os.environ.get("PAGANI_SERIAL", "").strip()
    config = Path(__file__).resolve().parents[1] / "private/device-serial.txt"
    if not value and config.is_file():
        value = config.read_text().strip()
    if not re.fullmatch(r"[A-Za-z0-9._:-]{4,128}", value):
        raise RuntimeError("Set PAGANI_SERIAL or private/device-serial.txt for this lab tool")
    return value
