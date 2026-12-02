"""Replay the regional helper against the frozen 023 measurement inputs."""
from __future__ import annotations

from hashlib import file_digest
from pathlib import Path
from types import SimpleNamespace

import argparse
import json
import sys

import numpy as np


sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from human_eye_plugin.local_refine_measure import compensate, extend_keep_center


RUNS = Path("D:/HumanEye/runs")
OLD = RUNS / "M6-PLUGIN-DENT-MEASURE-AND-VIEW-023"


def read(path):
    return json.loads(path.read_bytes())


def mesh(data, local):
    matrix = data["matrix"]
    return SimpleNamespace(points=local, base=data["local"], authored=None, faces=data["triangles"],
                           loops=data["loops"], polygons=data["polygons"], matrix=matrix,
                           world=local @ matrix[:3, :3].T + matrix[:3, 3])


def support(original, proof, edges, lengths):
    eligible = np.zeros(len(original.points), dtype=bool)
    eligible[proof["transition_vertices"]] = True
    pair = eligible[edges]
    inside = pair.all(axis=1)
    boundary = np.unique(edges[pair[:, 0] != pair[:, 1]])
    i, j = edges[inside].T
    seeds = proof["source_vertices"]
    scale = proof["units_m"]
    distance = np.full(len(eligible), np.inf)
    distance[seeds] = np.linalg.norm(original.world[seeds] -
                                   np.asarray(proof["barycentric"]) @ original.world[seeds], axis=1) * scale
    for _ in range(len(distance)):
        previous = distance.copy()
        np.minimum.at(distance, i, previous[j] + lengths[inside])
        np.minimum.at(distance, j, previous[i] + lengths[inside])
        if np.array_equal(previous, distance):
            break
    allowed = eligible & (distance < proof["max_radius_m"])
    allowed[boundary] = False
    return allowed.astype(np.float64)


def check(family, case, budget, expected):
    root = OLD / "measurement_assets_002" / family
    native = root / case / "reopen/NATIVE.npz"
    with np.load(native, allow_pickle=False) as arrays:
        data = dict(arrays)
    proof = read(root / case / "REGISTRATION.json")
    observed = read(OLD / f"runtime/measure_003/{family}_{case}_samepose/REVIEW_SERVICE.json")
    reference = root / "APPROVED_SURFACE.json"
    actual = read(reference)
    with reference.open("rb") as stream:
        digest = file_digest(stream, "sha256").hexdigest()
    config = dict(observed["local_refine"]["measurement"])
    config["reference"] = {"path": str(reference), "sha256": digest, "source_blend": str(root / "Reference.blend")}
    original = mesh(data, data["local"])
    edges = np.unique(np.sort(original.faces[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2), axis=1), axis=0)
    lengths = np.linalg.norm(original.world[edges[:, 0]] - original.world[edges[:, 1]], axis=1) * proof["units_m"]
    weights = support(original, proof, edges, lengths)
    inverse = np.linalg.inv(original.matrix[:3, :3]).T
    common = actual["object_name"], actual["mesh_name"], actual["pose_keys"], "archive", weights, edges, lengths, .00102, .55, .000002
    old_delta, old = compensate(config, proof, original, *common)
    assert old["status"] == "proposed"
    selected = mesh(data, (original.points + old_delta @ inverse).astype(np.float32))
    saved = None
    if family == "face":
        saved = RUNS / (
            "M6-PLUGIN-REFINE-VISIBLE-CHANGE-025/face_engineering_001/independent_native_scoring/NATIVE.npz")
        with np.load(saved, allow_pickle=False) as observed_saved:
            assert np.array_equal(observed_saved["local"], selected.points)
    permission = {"extra_total_mm": budget, "vertices": proof["transition_vertices"]}
    delta, result = extend_keep_center(config, proof, original, selected, *common, permission=permission)
    assert result["status"] == "proposed", result.get("reason")
    extension = (selected.points + delta @ inverse).astype(np.float32)
    assert np.array_equal(extension[weights > 0], selected.points[weights > 0])
    assert len(result["forecast_newly_within_vertices"]) == expected, result["forecast_newly_within_vertices"]
    tiny_delta, insufficient = extend_keep_center(config, proof, original, selected, *common,
                                                    permission={**permission, "extra_total_mm": .01})
    assert tiny_delta is None and insufficient["status"] == "unchanged"
    assert insufficient["reason"] == "local_refine_periphery_additional_motion_exceeds_permission"
    _, no_motion = extend_keep_center(config, proof, original, selected, *common,
                                      permission={**permission, "extra_total_mm": 0.0})
    assert no_motion["status"] == "unchanged"
    assert no_motion["reason"] == "local_refine_periphery_no_additional_motion_authorized"
    _, no_reference = extend_keep_center(None, proof, original, selected, *common, permission=permission)
    assert no_reference["reason"] == "no_authorized_corresponding_reference"
    no_visibility_delta, no_visibility = extend_keep_center(
        config, proof, original, selected, *common, permission=permission,
        visible=lambda ids: np.zeros_like(ids, dtype=bool))
    assert no_visibility_delta is None and no_visibility["status"] == "insufficient_evidence"
    assert no_visibility["reason"] == "local_refine_periphery_no_visible_connected_outward_deficit"
    assert no_visibility["region_counts"]["authorized_without_native_visibility_witness"] > 0
    visible_delta, visible = extend_keep_center(config, proof, original, selected, *common, permission=permission,
                                               visible=lambda ids: np.ones_like(ids, dtype=bool))
    assert np.array_equal(visible_delta, delta)
    assert visible["projected_key_sha256"] == result["projected_key_sha256"]
    return {**result, "measurement": result["measurement"]["statistics"],
            "verified_025_saved_baseline": str(saved) if saved else None,
            "insufficient_budget": insufficient["reason"], "zero_budget": no_motion["reason"],
            "missing_reference": no_reference["reason"], "simulated_all_occluded": no_visibility["reason"],
            "simulated_all_visible": visible["status"]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    output = {
        "method": "Archived input/reference validation, pure native rounding forecast, no Blender preview or save.",
        "face": check("face", "s61", 3.60, 14),
        "richie": check("richie", "s21", .85, 1),
    }
    text = json.dumps(output, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if args.out:
        with args.out.open("x", encoding="utf8", newline="\n") as stream:
            stream.write(text)
    print({case: {"extra_mm": row["extra_total_displacement_mm"],
                  "newly_within": len(row["forecast_newly_within_vertices"])}
           for case, row in output.items() if isinstance(row, dict)})


if __name__ == "__main__":
    main()
