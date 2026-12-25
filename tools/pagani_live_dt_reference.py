"""Validate the historical PKX110 live tree before taking a fresh snapshot."""
import hashlib
import os
import re
import subprocess
import tempfile
from pathlib import Path


REFERENCE_PATH = Path("private/pkx110-live-reference.dtb")
LEGACY_PATH = Path("private/ios27-24B119/build/dsu-test/20261215-084524/live.dtb")
REFERENCE_SHA256 = "ebe572b258dc72b690b3ae5a4ee18f525a0dd0260a39a47eb88e37bb4751c8e4"
LEGACY_SHA256 = "85e72ebb59573dc54a8e0b6144ebf330397f36e57a09be741a37161fe2bf2bb7"
CANONICAL_SHA256 = "7aa6c667b31ecda2605becd20e354c4ca68d1c85fe48c430a7e6cc299da33d4c"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(data):
    key = b"oplusboot.mode="
    offset = 2810
    end = offset + len(key) + 7
    if data.count(key) != 1 or data[offset:end] not in (key+b"normal ", key+b"reboot "):
        raise ValueError("Unexpected Android boot reason")
    data = data[:offset] + key + b"normal " + data[end:]
    tag = b"qcom,resource-manager-rpc@"
    if data.count(tag) != 1:
        raise ValueError("RPC node missing or ambiguous")
    i = data.index(tag)
    if (len(data) != 1340745 or b"gunyah-resource-manager\0" not in data[i+42:i+140] or
        not re.fullmatch(b"[0-9a-f]{16}", data[i+26:i+42]) or
        data[i+140:i+148].hex().encode() != data[i+26:i+42]):
        raise ValueError("Unexpected 13T tree layout")
    return data[:i+26] + data[i+42:i+140] + data[i+156:]


def load_reference(root):
    root = Path(root)
    reference = None
    legacy = None
    preferred = root / REFERENCE_PATH
    original = root / LEGACY_PATH
    if preferred.exists():
        reference = preferred.read_bytes()
        if digest(reference) != REFERENCE_SHA256:
            raise ValueError("Unexpected persistent reference tree")
        if digest(canonical(reference)) != CANONICAL_SHA256:
            raise ValueError("Unexpected persistent reference canonical tree")
    if original.exists():
        legacy = original.read_bytes()
        if digest(legacy) != LEGACY_SHA256:
            raise ValueError("Unexpected original reference tree")
        if digest(canonical(legacy)) != CANONICAL_SHA256:
            raise ValueError("Unexpected original reference canonical tree")
        if reference is not None and canonical(legacy) != canonical(reference):
            raise ValueError("Reference trees disagree")
    if reference is not None:
        return reference
    if legacy is not None:
        return legacy
    raise FileNotFoundError("Missing pinned historical PKX110 live DT reference")


def read_live(serial):
    return subprocess.check_output(
        ["adb", "-s", serial, "exec-out", "su", "-c", "cat /sys/firmware/fdt"],
        timeout=10,
    )


def refresh(root, target, serial, reader=None):
    target = Path(target)
    old = target.read_bytes()
    baseline = load_reference(root)
    expected = canonical(baseline)
    if canonical(old) != expected:
        raise ValueError("Unexpected differences in the saved live DT require review")
    new = (reader or read_live)(serial)
    if canonical(new) != expected:
        raise ValueError("Unexpected differences in the live DT require review")
    if target.read_bytes() != old:
        raise ValueError("Saved live DT changed during refresh")
    temporary = None
    try:
        fd, temporary = tempfile.mkstemp(prefix="."+target.name+".", dir=target.parent)
        with os.fdopen(fd, "wb") as stream:
            stream.write(new)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
        temporary = None
    finally:
        if temporary is not None:
            os.unlink(temporary)
    return digest(new)
