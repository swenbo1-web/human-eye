"""Freeze the original read-only task, archived source and the two real public requests."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
from pathlib import Path

import numpy as np


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PRIVATE = HERE / "private"
ORIGINAL = Path("D:/he_m1_m2_source_region_scoped_measurement_consumption_001/slots/B1")
PRODUCT = "ba79e2f1ca79f4651a3acaef90988fef9a1a9fc6"
TASK = "1bf82282685d5335e0682b6174b44e17cc69928a"
TASK_ROOT = "verification/m1_m2_source_region_scoped_measurement_consumption_001"
CONTRACT = "ead70d0cfb46a5ce7a964fe108c983f1abd1d1e8"
BLEND = "614684bb54bcbea6f2494fe704a0f77dd2a607fdba115a391686abdb362b8a7d"
TERMINAL = "c4071507c394c1c41f5831eb1f84060f8eee6298008b2a5a90da6c6372882264"
CYCLE = "M6-SAME-FRAME-SCOPED-BATCH-034"
LABELS = ("high", "low")
MEASURE_ORDERS = ("AB", "BA") * 3
COLD_ORDER = "BA"


def pin(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as stream:
        return {"path": str(path), "bytes": path.stat().st_size,
                "sha256": hashlib.file_digest(stream, "sha256").hexdigest()}


def read(path):
    return json.loads(Path(path).read_bytes())


def save(path, value):
    with Path(path).open("x", encoding="utf8", newline="\n") as out:
        json.dump(value, out, indent=2, ensure_ascii=False, allow_nan=False)
        out.write("\n")


def ver(reference):
    assert pin(reference["path"]) == reference
    return Path(reference["path"])


def extract(folder, commit, source):
    raw = subprocess.check_output(["git", "show", commit + ":" + source], cwd=ROOT)
    dest = folder / Path(source).name
    with dest.open("xb") as stream:
        stream.write(raw)
    return {"git": commit, "source_path": source, "file": pin(dest)}


def fingerprint(value, dtype):
    return hashlib.sha256(np.asarray(value, dtype=dtype).tobytes(order="C")).hexdigest()


def freeze():
    out = PRIVATE / "inputs"
    out.mkdir(parents=True)
    prompt = extract(out, TASK, TASK_ROOT + "/inputs/PROMPT.txt")
    truth = extract(out, TASK, TASK_ROOT + "/truth.py")
    contract = extract(out, CONTRACT, "docs/M6_SAME_FRAME_SCOPED_BATCH_034_TASK.md")
    terminal = pin(ORIGINAL / "initial_capture" / "TERMINAL_SOURCE.json")
    asset = pin(ORIGINAL / "native" / "input.blend")
    assert (terminal["sha256"], asset["sha256"]) == (TERMINAL, BLEND)
    terminal_doc = read(terminal["path"])
    spec = importlib.util.spec_from_file_location("_frozen_034_original_truth", truth["file"]["path"])
    original_truth = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(original_truth)
    target, reference = original_truth.TARGET, original_truth.REFERENCE
    source = terminal_doc["source"]
    assert source["asset_sha256"] == BLEND and source["frame"] == source["scale_length"] == 1
    assert source["subframe"] == 0.0
    rows = {obj["name"]: obj for obj in terminal_doc["objects"]}
    assert set(rows) == {target, reference} and rows[target]["visible_get"] and not rows[reference]["visible_get"]
    points_and_triangles = [original_truth.arrays(rows[name]) for name in (target, reference)]
    original_sizes = [(len(points), len(faces)) for points, faces in points_and_triangles]
    assert original_sizes == [(27304, 53264), (8, 12)]
    regions = {label: original_truth.infer(label, original_truth.BOXES[label], *points_and_triangles)
               for label in LABELS}
    assert not set(regions["high"]["triangle_ids"]).intersection(regions["low"]["triangle_ids"])
    requests_raw = pin(ORIGINAL / "PUBLIC_REQUESTS.jsonl")
    lines = [json.loads(line) for line in Path(requests_raw["path"]).read_bytes().splitlines() if line]
    asks = []
    for label, line in zip(LABELS, lines, strict=True):
        args = line["request"]["params"]["arguments"]
        assert args == {"include_image": False, "query": {"mode": "source_region_measurement",
            "reference": {"name": reference}, "region": {"object": {"name": target},
            "world_box_m": original_truth.BOXES[label]}, "requested_facts": ["surface_proximity"]}}
        asks.append(line["request"]["params"])
    assert len(asks) == 2 and all(ask["name"] == "human_eye_scene_observe" for ask in asks)
    q = {"mode":"source_region_measurement_batch", "reference":{"name": reference},
         "region":{"object":{"name": target}, "world_boxes_m":[original_truth.BOXES[k] for k in LABELS]},
         "requested_facts":["surface_proximity"]}
    objects = {name: {"visible_get": row["visible_get"], "matrix_world": row["matrix_world"],
        "evaluated_world_f64_le_sha256": fingerprint(row["evaluated"]["vertices_world_m"], "<f8"),
        "native_faces_i32_le_sha256": fingerprint(row["evaluated"]["triangles"], "<i4"),
        "vertex_count": len(row["evaluated"]["vertices_world_m"]),
        "triangle_count": len(row["evaluated"]["triangles"])}
        for name, row in rows.items()}
    to_save = {"schema": "m6-034-frozen-input-v1", "cycle_id": CYCLE,
        "implementation_base": "5d07d638ce6638a3e927370b37ae511d82b3472f", "product_base": PRODUCT,
        "contract": contract, "prompt": prompt, "historical_truth": truth,
        "asset": asset, "terminal": terminal, "historical_public_requests": requests_raw, "objects": objects,
        "target": target, "reference": reference, "regions": regions, "labels": list(LABELS),
        "requests_A": asks, "request_B": {"name": "human_eye_scene_observe",
                                        "arguments": {"include_image": False, "query": q}},
        "frame": 1, "subframe": 0.0, "scale_length": 1.0, "threshold_m": 0.300, "nearer": "high",
        "production_budget_s": 30.0, "orders": list(MEASURE_ORDERS), "cold_order": COLD_ORDER,
        "metric": "from send of first business request through decoding last complete tool body"}
    save(out / "FROZEN.json", to_save)
    print(pin(out / "FROZEN.json"))


def load():
    frozen = read(PRIVATE / "inputs" / "FROZEN.json")
    for label in ("asset", "terminal", "historical_public_requests"):
        ver(frozen[label])
    for label in ("contract", "prompt", "historical_truth"):
        ver(frozen[label]["file"])
    return frozen


if __name__ == "__main__":
    freeze()
