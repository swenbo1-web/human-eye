"""Read the frozen 021 delivery and independently reproduce its native edge evidence."""

from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import sys

import numpy as np


COMMIT = "f8197111a991da97b94e1275f42a344ca06f0222"
BASE = "5f61ec79c0976edbaae50c7594da91e48f9ddcc6"


def checked(ref):
    path = Path(ref["path"])
    data = path.read_bytes()
    assert len(data) == ref["bytes"]
    assert hashlib.sha256(data).hexdigest() == ref["sha256"], path
    return path


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def native(ref, *keys):
    with np.load(checked(ref), allow_pickle=False) as data:
        return {key: data[key] for key in (keys or tuple(data.files))}


def git(root, *args):
    return subprocess.check_output(("git", "-C", str(root), *args))


def main(delivery):
    root = delivery.parent.parent
    private = delivery / "private"
    assert git(root, "rev-parse", f"{COMMIT}^").decode().strip() == BASE
    files = git(root, "diff-tree", "--no-commit-id", "--name-only", "-r", "-z", COMMIT)
    names = [name.decode("utf-8") for name in files.split(b"\0") if name]
    for name in names:
        assert (root / name).is_relative_to(delivery)
        assert (root / name).read_bytes() == git(root, "cat-file", "blob", f"{COMMIT}:{name}")

    index = read(delivery / "INDEX.json")
    for filename, key in (("SEALED.json", "hash_of_private_seal"),
                          ("INVENTORY.json", "hash_of_private_inventory")):
        assert hashlib.sha256((private / filename).read_bytes()).hexdigest() == index[key]
    inventory = read(private / "INVENTORY.json")
    members = [checked(ref) for ref in inventory["members"]]
    assert len(set(members)) == inventory["count"]
    source = read(private / "BINDING.json")["archives"]
    rest = native(read(private / "PLAN.json")["baseline_snapshot"])
    sleeve_archive = Path(source["base"]["path"]).parent.parent / "sleeve_rebuild"
    cap_archive = read(sleeve_archive / "sleeve_false_caps.json")
    sleeve_mapping = read(sleeve_archive / cap_archive["source_mesh_mapping"])
    cap_polygons = set(cap_archive["all_polygon_indices_to_remove"])
    offsets = rest["poly_offsets"]
    polygon_rows = range(len(offsets) - 1)
    assert [p["index"] for p in sleeve_mapping["polygons"]] == list(polygon_rows)
    for i, polygon in enumerate(sleeve_mapping["polygons"]):
        assert sorted(polygon["vertices"]) == sorted(rest["poly_vertices"][offsets[i]:offsets[i + 1]].tolist())
    native_triangles = Counter((int(p), tuple(sorted(map(int, face))))
        for p, face in zip(rest["triangle_polygon_ids"], rest["faces"], strict=True))
    archive_triangles = Counter((row["polygon_index"], tuple(sorted(row["vertices"])))
                                for row in sleeve_mapping["triangles"])
    assert native_triangles == archive_triangles
    original = native(source["binding_data"], "weights")["weights"].astype(np.float32)
    archive = native(source["shoulder_baseline"], "weights", "poses", "pose_names")
    expected_poses = dict(zip(archive["pose_names"], archive["poses"], strict=True))
    expected_weights = {
        "original": original,
        "historical": archive["weights"].astype(np.float32),
    }
    assert np.array_equal(expected_weights["historical"],
                          native(source["candidate_data"], "weights")["weights"].astype(np.float32))
    plan = read(private / "PLAN.json")
    regions = native(plan["regions"])
    edges = rest["edges"]
    delta = np.diff(rest["vertices_local"][edges].astype(np.float64), axis=1)[:, 0]
    length = np.linalg.norm(delta, axis=1)
    y, z = regions["source"][:, 1:].T
    mask = (regions["component_ids"] == 1) & (abs(y) > 0.055) & (z > 0.62) & (z < 0.75)
    rows = np.flatnonzero(mask[edges].all(axis=1) & (length > 0.03))
    support = regions["allowed_weights"]
    execution = read(private / "EXECUTED.json")
    published = read(private / "EVALUATION.json")["conditions"]
    witness = read(private / "ACTUAL_INTERSECTION_WITNESSES.json")["results"]
    result, actual_keys, original_positions = {}, {}, {}
    significant_arrays = set(rest) - {"weights", "weights_float32"}
    for condition, evidence in execution["conditions"].items():
        receipt = read(checked(evidence["independent_evaluation"]))
        snapshot = native(receipt["snapshot"])
        assert set(snapshot) == set(rest)
        for key in significant_arrays:
            assert snapshot[key].dtype == rest[key].dtype
            assert snapshot[key].tobytes() == rest[key].tobytes(), (condition, key)
        weights = snapshot["weights_float32"]
        if condition in expected_weights:
            assert np.array_equal(weights, expected_weights[condition])
        change = (weights != original).any(axis=1)
        changed_edges_outside = int((change & ~support)[edges[rows]].any(axis=1).sum())
        result[condition] = {"changed": int(change.sum()), "outside_roi": int((change & ~support).sum()),
                             "armpit_edge_endpoints_affected_outside_roi": changed_edges_outside, "poses": {}}
        for pose in receipt["poses"]:
            name = pose["pose"]
            data = native(pose["arrays"], "vertices", "skin_matrices_armature", "faces", "triangle_polygon_ids")
            assert np.array_equal(data["skin_matrices_armature"], expected_poses[name]), name
            if condition == "original":
                original_positions[name] = data["vertices"]
            elif condition == "smooth":
                assert np.array_equal(data["vertices"][~support], original_positions[name][~support])
            edge_diff = np.diff(data["vertices"][edges[rows]], axis=1)[:, 0]
            ratios = np.linalg.norm(edge_diff, axis=1) / length[rows]
            metric = {"p95_stretch_ratio": np.percentile(ratios, 95), "maximum_stretch_ratio": ratios.max(),
                      "p05_compression_ratio": np.percentile(ratios, 5)}
            recorded = published[condition][name]["edge_regions"]["historical_armpit"]
            assert rows.tolist() == recorded["scored_edge_rows"]
            for key, value in metric.items():
                assert abs(value - recorded[key]) < 1e-10, (condition, name, key)
            result[condition]["poses"][name] = metric
            actual_keys[(condition, name)] = Counter((int(p), tuple(sorted(map(int, face))))
                for p, face in zip(data["triangle_polygon_ids"], data["faces"], strict=True))
    for condition, poses in witness.items():
        for name, record in poses.items():
            pairs = [tuple(pair) for domain in record["by_domain"].values()
                     for pair in domain["new_proper_triangles_exact_on_actual_before_and_after"]]
            assert len(set(pairs)) == len(pairs) == record["confirmed_new_proper_pairs_lower_bound"]
            for row in {row for pair in pairs for row in pair}:
                key = (int(rest["triangle_polygon_ids"][row]), tuple(sorted(map(int, rest["faces"][row]))))
                assert actual_keys[("original", name)][key] == actual_keys[(condition, name)][key] == 1
            result[condition]["poses"][name]["triangle_bound_witness_pairs"] = len(pairs)
            touching_cap = sum(any(int(rest["triangle_polygon_ids"][i]) in cap_polygons for i in pair)
                               for pair in pairs)
            result[condition]["poses"][name]["witness_pairs_touching_archived_caps"] = touching_cap
            result[condition]["poses"][name]["witness_pairs_without_archived_caps"] = len(pairs) - touching_cap

    cost = read(private / "COSTS.json")
    outer_stages = ("read_and_bind_archives_wall_s", "native_archive_inspect_process_wall_s",
                    "freeze_domains_and_cameras_wall_s", "freeze_then_smoothed_weights_wall_s",
                    "native_conditions_outer_wall_s", "exact_score_outer_wall_s",
                    "native_independent_identity_verification_s", "actual_triangle_identity_subset_verification_s",
                    "presentation_outer_wall_s")
    outer_with_closeout = sum(cost[key] for key in outer_stages) + read(private / "SEALED.json")["closeout_verification_wall_s"]
    print(json.dumps({"commit": COMMIT, "verified_git_blobs": len(names), "verified_private_members": len(members),
                      "verified_private_member_bytes": sum(p.stat().st_size for p in members),
                      "historical_armpit_edge_count": len(rows),
                      "cross_checked_historical_cap_polygon_count": len(cap_polygons),
                      "cross_checked_polygon_mapping_rows": len(polygon_rows),
                      "cross_checked_triangle_mapping_rows": len(sleeve_mapping["triangles"]),
                      "author_nonoverlapping_outer_stages_with_closeout_s": outer_with_closeout,
                      "result": result}, indent=2, allow_nan=False))


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(strict=True))
