"""Synthetic DTBO/FDT parser checks; no phone image or dtc is required."""
import struct
from pagani_dtbo_audit import InvalidTree, audit, parse_fdt


def words(*values):
    return struct.pack(">" + "I" * len(values), *values)


def fixture():
    names = bytearray()
    structure = bytearray()

    def begin(name):
        structure.extend(words(1) + name.encode() + b"\0")
        while len(structure) % 4:
            structure.append(0)

    def prop(name, data):
        off = len(names)
        names.extend(name.encode() + b"\0")
        structure.extend(words(3, len(data), off) + data)
        while len(structure) % 4:
            structure.append(0)

    begin("")
    prop("model", b"synthetic pagani\0")
    prop("oplus,project-id", words(24821))
    begin("fragment@0")
    begin("__overlay__")
    begin("gpu")
    prop("qcom,gpu-freq", words(525000000))
    structure.extend(words(2))
    begin("timing@120")
    for name, value in (("width", 1216), ("height", 2640), ("framerate", 120), ("clockrate", 1096000000)):
        prop("qcom,mdss-dsi-panel-" + name, words(value))
    prop("qcom,mdss-mdp-transfer-time-us", words(6800))
    prop("qcom,mdss-dsi-timing-default", b"")
    structure.extend(words(2, 2, 2, 2, 9))
    off_struct = 56  # Header and empty reserve map.
    off_strings = off_struct + len(structure)
    total = off_strings + len(names)
    dtb = words(0xD00DFEED, total, off_struct, off_strings, 40, 17, 16, 0, len(names), len(structure))
    dtb += b"\0" * 16 + structure + names
    image = words(0xD7B7AB1E, 64 + len(dtb), 32, 32, 1, 32, 4096, 0)
    image += words(len(dtb), 64, 0, 0, 0, 0, 0, 0) + dtb
    return image, dtb


def test():
    image, dtb = fixture()
    result = audit(image)
    entry = result["entries"][0]
    assert entry["project_ids"] == [24821]
    assert entry["gpu_power_overrides"][0]["properties"]["qcom,gpu-freq"] == [525000000]
    mode = entry["native_panel_modes"][0]
    assert mode["refresh_hz"] == 120 and mode["transfer_us"] == 6800 and mode["default"]
    assert mode["dsi_clock_hz"] == 1096000000
    assert "/fragment@0/__overlay__/gpu" in parse_fdt(dtb)
    rejected = 0
    # Truncations of headers, payload, structure and strings must all fail.
    for length in (0, 31, 32, 63, 64, 103, len(image) - 1):
        try:
            audit(image[:length])
        except InvalidTree:
            rejected += 1
        else:
            raise AssertionError("Accepted truncated image")
    for offset, value in ((0, 0), (16, 0xFFFFFFFF), (20, 0), (32, 0xFFFFFFFF), (36, 32), (64 + 12, 0xFFFFFFFF)):
        bad = bytearray(image)
        struct.pack_into(">I", bad, offset, value)
        try:
            audit(bad)
        except InvalidTree:
            rejected += 1
        else:
            raise AssertionError("Accepted malformed header")
    print(f"PASS DTBO/FDT GPU/panel extraction and {rejected} invalid/truncated images")


if __name__ == "__main__":
    test()
