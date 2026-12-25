"""Read an Android DTBO image and report GPU overrides and 13T panel modes.

Only Python's standard library is required. This tool never applies an overlay,
edits an image, programs registers, or treats static DT values as measured FPS.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct


class InvalidTree(ValueError):
    pass


def _range(data, start, size):
    if start < 0 or size < 0 or start > len(data) or size > len(data) - start:
        raise InvalidTree("Truncated or out-of-range DT data")
    return data[start:start + size]


def _words(data):
    if len(data) % 4:
        raise InvalidTree("Unaligned cell property")
    return list(struct.unpack(">" + "I" * (len(data) // 4), data))


def _strings(data):
    if not data or data[-1] != 0:
        raise InvalidTree("Unterminated string property")
    try:
        return data[:-1].decode("utf-8").split("\0")
    except UnicodeDecodeError as error:
        raise InvalidTree("Invalid UTF-8 DT string") from error


def parse_fdt(data):
    """Decode flattened-tree nodes, checking token, name and section bounds."""
    fields = struct.unpack(">10I", _range(data, 0, 40))
    magic, total, off_struct, off_strings, _, version, compatible, _, nstrings, nstruct = fields
    if magic != 0xD00DFEED or total < 40 or total > len(data) or version < 17 or compatible > 17:
        raise InvalidTree("Unsupported FDT header")
    blob = data[:total]
    if off_struct < 40 or off_strings < 40 or off_struct % 4:
        raise InvalidTree("Invalid FDT section offsets")
    structure = _range(blob, off_struct, nstruct)
    strings = _range(blob, off_strings, nstrings)
    if max(off_struct, off_strings) < min(off_struct + nstruct, off_strings + nstrings):
        raise InvalidTree("Overlapping FDT sections")
    nodes, stack, at = {}, [], 0
    while at < len(structure):
        op = _words(_range(structure, at, 4))[0]
        at += 4
        if op == 1:  # FDT_BEGIN_NODE
            end = structure.find(b"\0", at)
            if end < 0:
                raise InvalidTree("Unterminated node name")
            try:
                name = structure[at:end].decode("utf-8")
            except UnicodeDecodeError as error:
                raise InvalidTree("Invalid node name") from error
            if "/" in name or (not stack and (name or nodes)):
                raise InvalidTree("Invalid root or node name")
            stack.append(name)
            path = "/".join(stack) or "/"
            if path in nodes:
                raise InvalidTree("Duplicate node")
            nodes[path] = {}
            at = (end + 4) & ~3
        elif op == 2:  # FDT_END_NODE
            if not stack:
                raise InvalidTree("Unbalanced node end")
            stack.pop()
        elif op == 3:  # FDT_PROP
            if not stack:
                raise InvalidTree("Property outside a node")
            size, offset = _words(_range(structure, at, 8))
            at += 8
            if offset >= len(strings):
                raise InvalidTree("Invalid property name offset")
            end = strings.find(b"\0", offset)
            if end < 0:
                raise InvalidTree("Unterminated property name")
            try:
                name = strings[offset:end].decode("utf-8")
            except UnicodeDecodeError as error:
                raise InvalidTree("Invalid property name") from error
            props = nodes["/".join(stack) or "/"]
            if not name or name in props:
                raise InvalidTree("Empty or duplicate property")
            props[name] = _range(structure, at, size)
            at = (at + size + 3) & ~3
        elif op == 9:  # FDT_END
            if stack or "/" not in nodes:
                raise InvalidTree("Unbalanced tree")
            return nodes
        elif op != 4:  # FDT_NOP
            raise InvalidTree("Unknown FDT token")
    raise InvalidTree("Missing FDT_END")


def audit(data):
    magic, total, header_size, entry_size, count, entries_at, page_size, version = struct.unpack(
        ">8I", _range(data, 0, 32))
    if magic != 0xD7B7AB1E or version != 0 or header_size < 32 or entry_size < 32:
        raise InvalidTree("Unsupported Android DTBO header")
    if total < header_size or total > len(data) or entries_at < header_size:
        raise InvalidTree("Invalid DTBO size or table offset")
    blob = data[:total]
    _range(blob, entries_at, count * entry_size)
    entries, ranges = [], []
    panel_fields = {
        "width": "qcom,mdss-dsi-panel-width",
        "height": "qcom,mdss-dsi-panel-height",
        "refresh_hz": "qcom,mdss-dsi-panel-framerate",
        "dsi_clock_hz": "qcom,mdss-dsi-panel-clockrate",
        "transfer_us": "qcom,mdss-mdp-transfer-time-us",
    }
    gpu_fields = {
        "qcom,bus-table-ddr", "qcom,gpu-freq", "qcom,gmu-freq-table",
        "qcom,gmu-perf-ddr-bw", "qcom,speed-bin", "qcom,initial-pwrlevel",
        "qcom,chipid", "qcom,ubwc-mode",
    }
    for i in range(count):
        size, offset, ident, revision, *custom = struct.unpack(
            ">8I", _range(blob, entries_at + i * entry_size, 32))
        if offset < entries_at + count * entry_size:
            raise InvalidTree("DTBO payload overlaps table")
        if any(max(offset, a) < min(offset + size, b) for a, b in ranges):
            raise InvalidTree("Overlapping DTBO payloads")
        ranges.append((offset, offset + size))
        nodes = parse_fdt(_range(blob, offset, size))
        root = nodes["/"]
        item = {
            "index": i, "size": size, "offset": offset,
            "id": ident, "revision": revision, "custom": custom,
            "model": _strings(root["model"]) if "model" in root else [],
            "project_ids": _words(root.get("oplus,project-id", b"")),
            "board_ids": _words(root.get("qcom,board-id", b"")),
            "gpu_power_overrides": [], "gpu_fixup_references": [],
            "native_panel_modes": [],
        }
        for path, props in nodes.items():
            if path == "/__fixups__" and "msm_gpu" in props:
                item["gpu_fixup_references"] = _strings(props["msm_gpu"])
            fields = {name: _words(value) for name, value in props.items() if name in gpu_fields}
            if fields and not path.startswith(("/__fixups__", "/__symbols__", "/__local_fixups__")):
                item["gpu_power_overrides"].append({"path": path, "properties": fields})
            if "qcom,mdss-dsi-panel-width" not in props:
                continue
            values = {}
            for key, name in panel_fields.items():
                if name in props:
                    cells = _words(props[name])
                    if len(cells) != 1:
                        raise InvalidTree("Unexpected panel cell count")
                    values[key] = cells[0]
            if values.get("width") == 1216 and values.get("height") == 2640:
                item["native_panel_modes"].append({
                    "path": path, **values,
                    "default": "qcom,mdss-dsi-timing-default" in props,
                })
        entries.append(item)
    return {
        "image_sha256": hashlib.sha256(data).hexdigest(),
        "declared_size": total, "file_size": len(data), "page_size": page_size,
        "entries": entries,
        "scope": "Static overlay audit; base DT and runtime state are separate inputs. No FPS conclusion.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    text = json.dumps(audit(args.image.read_bytes()), ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(text, encoding="utf-8")
    else:
        print(text, end="")


if __name__ == "__main__":
    main()
