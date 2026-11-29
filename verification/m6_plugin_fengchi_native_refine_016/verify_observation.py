"""Reconcile the actual 016 observer wire, native views and visible pixels."""
from __future__ import annotations

import argparse
from base64 import b64decode
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
from PIL import Image

from observe016 import image_digest, read, save


def pixels(path):
    with Image.open(path) as image:
        return np.asarray(image.convert("RGB"))


def observer_wire(entry, image):
    wire = entry / "MCP_OUT.bin"
    events = [json.loads(line) for line in (entry / "WIRE.jsonl").read_bytes().splitlines()]
    data = wire.read_bytes()
    wanted = image_digest(image)["sha256"]
    for row in events:
        if row["method"] != "tools/call":
            continue
        offset = row["output_offset"]
        frame = json.loads(data[offset:offset + row["output_bytes"]])
        for block in frame["result"]["content"]:
            if block["type"] == "image":
                if sha256(b64decode(block["data"], validate=True)).hexdigest() == wanted:
                    return row
    raise ValueError("private_observation_image_missing_from_real_wire")


def verify_observer(entry):
    output = []
    for work in sorted(p for p in entry.iterdir() if p.is_dir()):
        native_path = work / "NATIVE_OBSERVED.json"
        if not native_path.is_file():
            continue
        native = read(native_path)
        result = {"native": image_digest(native_path), "status": native["status"]}
        if native["status"] != "observed":
            output.append(result)
            continue
        encoding = read(work / "ENCODE.json")
        image = work / "EYE_SHEET.png"
        board = pixels(image)
        raw = observer_wire(entry, image)
        assert image_digest(image) == encoding["image"]
        processed = 0
        crops = []
        for index, crop in enumerate(encoding["crops"]):
            r, c = divmod(index, 4)
            x, y = 274 + 209*c, 51 + 234*r
            a, b, e, f = crop["window_px"]
            source = work / crop["full_frame"]
            assert image_digest(source) == crop["full_image"]
            expected = pixels(source)[b:f, a:e]
            actual = board[y:y + f - b, x:x + e - a]
            assert expected.shape == actual.shape and np.array_equal(expected, actual)
            processed += expected.size
            crops.append({**crop, "board_window_px": [x, y, x + e - a, y + f - b]})
        result.update(version=native["live_version_sha256"], body_mode=native["mode"],
                      untouched_native_and_view=native["same_native_geometry_normals_material_bindings_and_view_state"],
                      application_outbound_bytes=raw["output_bytes"], crop_values_matched=processed,
                      exact_source_crops=crops, native_render_count=native["render_count"],
                      geometry_capture_ns=native["native_capture_ns"], encode_ns=encoding["wall_ns"],
                      native_wall_ns=native["wall_ns"], native_cpu_ns=native["cpu_ns"], image=encoding["image"])
        output.append(result)
    return output


def check_preflight(preflight, out):
    raw = read(preflight)
    assert raw["status"] == "pass" and raw["model_submissions"] == 0
    folder = preflight.parent / "B" / "observer"
    successful = [rows for item in folder.iterdir() if item.is_dir() and (rows := verify_observer(item))]
    proof, = successful
    default, compare = proof
    assert default["body_mode"] == "material" and compare["body_mode"] == "compare_geometry"
    assert default["version"] != compare["version"]
    assert default["untouched_native_and_view"] and compare["untouched_native_and_view"]
    assert [len(x["exact_source_crops"]) for x in proof] == [4, 8]
    save(out, {"status": "pass", "preflight": image_digest(preflight), "actual_B": proof,
               "both_observation_versions_verified": True, "native_layers_only_developer_smoke": True})
    print(image_digest(out), flush=True)


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--preflight", type=Path, required=True)
    args.add_argument("--out", type=Path, required=True)
    parsed = args.parse_args()
    check_preflight(parsed.preflight, parsed.out)
