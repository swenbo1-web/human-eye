"""Independently verify every reused stronger bound against frozen wire geometry."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import time
from collections import Counter
from fractions import Fraction
from pathlib import Path


HERE = Path(__file__).resolve().parent
REFERENCE = HERE.parent / "m6_bvh_witness_projection_029" / "oracle.py"


def artifact(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as stream:
        return {"path": str(path), "bytes": path.stat().st_size,
                "sha256": hashlib.file_digest(stream, "sha256").hexdigest()}


def load_json(path):
    return json.loads(Path(path).read_bytes())


def read_bound(key):
    numerator, denominator, exponent = key
    assert all(type(value) is int for value in key)
    assert (numerator > 0 and denominator > 0 and abs(exponent) <= 16384
            and numerator.bit_length() <= 4096 and denominator.bit_length() <= 4096)
    return Fraction(numerator, denominator) * Fraction(2) ** exponent


def triangle_source(obj):
    points, triangles = obj["vertices_world_m"], obj["triangles"]
    vertices = [tuple(map(Fraction, vertex)) for vertex in points]
    original = tuple(tuple(vertices[index] for index in row) for row in triangles)
    assert original and all(len(triangle) == 3 and len(triangle[0]) == 3 for triangle in original)
    return original


def integer_boxes(triangles, lattice):
    boxes = []
    for triangle in triangles:
        integral = [tuple(int(component * lattice) for component in point) for point in triangle]
        boxes.append(tuple((min(row), max(row)) for row in zip(*integral)))
    return boxes


def aabb_squared(box_a, box_b):
    return sum(max(a_lo - b_hi, b_lo - a_hi, 0) ** 2
               for (a_lo, a_hi), (b_lo, b_hi) in zip(box_a, box_b))


def proves_minimum(source_a, source_b, bound, triangle_distance):
    lattice = math.lcm(*(x.denominator for source in (source_a, source_b)
                         for tri in source for point in tri for x in point))
    checked_aabb = checked_exact = 0
    scaled_numerator = bound.numerator * lattice * lattice
    threshold = -(-scaled_numerator // bound.denominator)
    boxes_a, boxes_b = (integer_boxes(source, lattice) for source in (source_a, source_b))
    for i, triangle_a in enumerate(source_a):
        for j, triangle_b in enumerate(source_b):
            if aabb_squared(boxes_a[i], boxes_b[j]) >= threshold:
                checked_aabb += 1
                continue
            result, _, _ = triangle_distance(triangle_a, triangle_b)
            if result < bound:
                raise AssertionError(f"certificate above exact distance at triangle rows {i}, {j}")
            checked_exact += 1
    assert checked_aabb + checked_exact == len(source_a) * len(source_b)
    return {"original_triangle_pairs": checked_aabb + checked_exact,
            "verified_by_integer_aabb": checked_aabb, "verified_by_fraction_distance": checked_exact}


def run(used_path, mesh_path, output):
    """Use the largest bound per object pair to prove every logged use of that pair."""
    started, cpu = time.perf_counter_ns(), time.process_time_ns()
    index = load_json(used_path)
    used = index["rows"]
    assert isinstance(used, list)
    geometry = index["mesh_files"]
    assert set(geometry) == {"base027", "rail21", "assembly28"}
    meshes, original, audited_sequences = {}, {}, {}
    for scene, reference in sorted(geometry.items()):
        path = Path(reference["path"]).resolve(strict=True)
        assert path.is_relative_to(mesh_path.resolve(strict=True))
        assert artifact(path) == reference
        doc = load_json(path)
        assert doc["scene"] == scene
        objects = doc["objects"]
        original[scene] = doc["original_source"]
        named = {obj["name"]: obj for obj in objects}
        assert len(named) == len(objects)
        meshes[scene] = named
    spec = importlib.util.spec_from_file_location("_independent_fraction_029", REFERENCE)
    oracle = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(oracle)
    groups, uses = {}, Counter()
    receipts, current = [], None
    try:
        for row in used:
            current = row
            scene = row["scene"]
            assert [meshes[scene][name]["object_id"] for name in row["pair"]] == row["pair_ids"]
            sequence_ref = row["sequence"]
            sequence_path = sequence_ref["path"]
            if sequence_path not in audited_sequences:
                assert artifact(sequence_path) == sequence_ref
                sequence = load_json(sequence_path)
                assert sequence["status"] == "pass" and sequence["arm"] == "D" and sequence["scene"] == scene
                records = sequence["replay"]["records"]
                assert len(records) == 4 and all(t["source"]["sha256"] == original[scene]["sha256"] for t in records)
                audited_sequences[sequence_path] = sequence
            pair = tuple(sorted(row["pair"]))
            assert len(pair) == 2 and pair[0] != pair[1]
            bound = read_bound(row["lower_key"])
            tau = Fraction(row["threshold_m"])
            origin = read_bound(row["diagnostic"]["surface_negative_threshold_key"])
            assert tau >= 0 and origin < tau * tau < bound, row
            key = row["scene"], *pair
            if key not in groups or groups[key][0] < bound:
                groups[key] = (bound, row)
            uses[key] += 1
        prepared = {}
        for (scene, a, b), (bound, row) in sorted(groups.items()):
            current = dict(scene=scene, pair=[a, b], lower_key=row["lower_key"], uses=uses[scene, a, b])
            key = scene, a
            if key not in prepared:
                prepared[key] = triangle_source(meshes[scene][a])
            key = scene, b
            if key not in prepared:
                prepared[key] = triangle_source(meshes[scene][b])
            receipt = proves_minimum(prepared[scene, a], prepared[scene, b], bound, oracle.triangle_distance)
            receipts.append({**current, **receipt})
    except (AssertionError, KeyError, IndexError, ValueError) as error:
        result = {"status": "fail", "failure": current, "error": str(error)}
    else:
        result = {"status": "pass"}
    result.update(uses=len(used), object_pairs=len(groups), completed=receipts, wall_ns=time.perf_counter_ns()-started,
                  CPU_ns=time.process_time_ns()-cpu, inputs=artifact(used_path), geometry=geometry,
                  independent_oracle=artifact(REFERENCE), oracle_driver=artifact(__file__))
    with Path(output).open("x", encoding="utf8", newline="\n") as stream:
        json.dump(result, stream, indent=2, sort_keys=True)
        stream.write("\n")
    print(result["status"], len(receipts), "independently covered pairs", len(used), "logged uses")
    return int(result["status"] != "pass")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("used", type=Path)
    parser.add_argument("geometry", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    raise SystemExit(run(args.used, args.geometry, args.output))
