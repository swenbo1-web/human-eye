"""Read sealed 022 geometry and recompute the Face measurements, without Blender or a solver."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np


def read_json(path):
    return json.loads(path.read_bytes().decode("utf-8-sig"))


def native(path):
    with np.load(path, allow_pickle=False) as data:
        points = data["points"].astype(np.float64)
        matrix = data["matrix"]
        return points @ matrix[:3, :3].T + matrix[:3, 3], data["faces"]


def fit_ring(points, triangles, registration, writable):
    # Independent shortest-path relaxation on the admitted edges in units of the registered radius.
    relative = (points - registration["point_world"]) / registration["max_radius_m"]
    axis = np.array(registration["view_direction_outward"])
    assert np.isclose(np.linalg.norm(axis), 1)
    planar_r = np.linalg.norm(relative - np.outer(relative @ axis, axis), axis=1)
    admitted = writable & (planar_r <= 1.12)
    seed = np.argmin(np.where(admitted, np.linalg.norm(relative, axis=1), np.inf))
    assert seed in registration["source_vertices"]
    directed = np.concatenate([triangles[:, [0, 1]], triangles[:, [1, 2]], triangles[:, [2, 0]]])
    edges = np.unique(np.sort(directed[admitted[directed].all(axis=1)], axis=1), axis=0)
    a, b = edges.T
    lengths = np.linalg.norm(relative[a] - relative[b], axis=1)
    distance = np.full(len(points), np.inf)
    distance[seed] = np.linalg.norm(relative[seed])
    for _ in range(len(edges) + 1):
        next_dist = distance.copy()
        np.minimum.at(next_dist, a, distance[b] + lengths)
        np.minimum.at(next_dist, b, distance[a] + lengths)
        if np.array_equal(next_dist, distance):
            break
        distance = next_dist
    else:
        raise AssertionError("Shortest paths did not converge")
    return (distance < 1.60) & (planar_r >= 0.62)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="The sealed M6-PLUGIN-DENT-REPAIR-022 directory")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    root = args.archive.resolve(strict=True)
    inventory = root / "RAW_INVENTORY.json"
    digest = hashlib.sha256(inventory.read_bytes()).hexdigest()
    assert digest == "bb59d409352b740dbe54f3c4deff739126052746451368e48c41bdc052395d56"
    files = read_json(inventory)["files"]
    for item in files:
        data = (root / item["relative"]).read_bytes()
        assert len(data) == item["bytes"] and hashlib.sha256(data).hexdigest() == item["sha256"]
    assert len({item["relative"] for item in files}) == len(files) == 513

    folder = root / "fixture_face"
    score_dir = folder / "private_scoring"
    registration = read_json(folder / "damaged" / "REGISTRATION.json")
    assert registration["units_m"] == 1
    before, triangles = native(score_dir / "before_damaged" / "GEOMETRY.npz")
    reference, reference_faces = native(score_dir / "before_reference" / "GEOMETRY.npz")
    after, after_faces = native(score_dir / "score_001" / "damaged_fixed" / "GEOMETRY.npz")
    normal, normal_faces = native(score_dir / "before_normal" / "GEOMETRY.npz")
    assert all(np.array_equal(triangles, other) for other in (reference_faces, after_faces, normal_faces))
    assert np.array_equal(normal, reference)
    face = triangles[registration["source_triangle"]]
    assert face.tolist() == registration["source_vertices"]
    weights = np.array(registration["barycentric"])
    assert np.all(weights >= 0) and np.isclose(sum(weights), 1)
    assert np.linalg.norm(weights @ before[face] - registration["point_world"]) <= 2e-6
    shortfall = reference - before
    actual_gap = weights @ shortfall[face] @ registration["view_direction_outward"] * 1000
    damaged = np.any(shortfall != 0, axis=1)
    writable = np.zeros(len(before), dtype=bool)
    writable[registration["transition_vertices"]] = True
    protected = np.zeros(len(before), dtype=bool)
    for region in registration["hard_regions"].values():
        protected[region] = True
    writable &= ~protected
    ring = fit_ring(before, triangles, registration, writable)
    error_mm = np.linalg.norm(shortfall, axis=1) * 1000
    after_mm = np.linalg.norm(reference - after, axis=1) * 1000
    baseline_rms = float(np.sqrt(np.mean(error_mm[damaged]**2)))
    fixed_rms = float(np.sqrt(np.mean(after_mm[damaged]**2)))
    # Bound for the original 314-point score. Every writable point is hypothetically exact.
    irreducible_sq = np.sum(error_mm[damaged & ~writable]**2)
    rms_floor = float(np.sqrt(irreducible_sq / damaged.sum()))
    moved = np.any(before != after, axis=1)
    assert not np.any(moved & (~writable | ~damaged))
    live = read_json(root / "runtime" / "face_repair_001" / "RESULT.json")["preview"]
    estimate = live["surface_estimate"]
    assert live["status"] == "no_repair" and live["wrote_shape_key"] is False
    assert int(ring.sum()) == estimate["shoulder_samples"]
    rows = dict(
        inventory_sha256=digest, verified_inventory_members=len(files),
        true_damaged_points=int(damaged.sum()), touched_by_fixed_lift=int(moved.sum()),
        unchanged_normal_points=int((~damaged).sum()), hard_protected_damage=int((damaged & protected).sum()),
        damage_outside_writable_including_hard=int((damaged & ~writable).sum()),
        damage_inside_writable=int((damaged & writable).sum()),
        reference_anchor_gap_mm=float(actual_gap), estimated_anchor_gap_mm=estimate["anchor_gap_mm"],
        reported_min_resolvable_mm=estimate["minimum_resolvable_gap_mm"],
        ring_points=int(ring.sum()), damaged_ring_points=int((ring & damaged).sum()),
        before_damage_rms_mm=baseline_rms, fixed_lift_damage_rms_mm=fixed_rms,
        fixed_lift_reduction_pct=100 * (1 - fixed_rms / baseline_rms),
        best_possible_damage_rms_lower_bound_with_original_protection_mm=rms_floor,
        max_immutable_damage_mm=float(error_mm[damaged & ~writable].max()),
        scope="Reference available to this independent scoring script only. The theoretical floor is not a repaired draft.",
    )
    result = json.dumps(rows, indent=2, allow_nan=False) + "\n"
    if args.output:
        args.output.write_bytes(result.encode("utf-8"))
    else:
        print(result, end="")


if __name__ == "__main__":
    main()
