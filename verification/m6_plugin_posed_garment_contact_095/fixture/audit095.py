"""Match ordinary product witnesses to the independently reopened 095 arrays."""
from argparse import ArgumentParser
from fractions import Fraction
from hashlib import file_digest
import json
from pathlib import Path

import numpy as np
from PIL import Image


RAW = Path("D:/HumanEye/runs/M6-PLUGIN-POSED-GARMENT-CONTACT-095").resolve()


def read(path):
    return json.loads(path.read_bytes())


def pin(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as stream:
        return {"path": str(path), "sha256": file_digest(stream, "sha256").hexdigest(), "bytes": path.stat().st_size}


def linked(artifact):
    actual = pin(artifact["path"])
    assert actual == artifact, artifact["path"]
    return Path(actual["path"])


def truth(case):
    if case == "foreground":
        home = RAW / "fixture/foreground_002/private"
        return home / "SCORE.json", home / "WORLD_ARRAYS.npz"
    home = RAW / "fixture/oracle_001" / case
    return home / "SCORE.json", home / "WORLD_ARRAYS.npz"


def remapped(source, side, arrays, frame, origin, factor):
    t = int(source["triangle"])
    matches = np.flatnonzero(arrays[side + "_rows"] == t)
    assert len(matches) == 1, (side, t)
    i = int(matches[0])
    faces, polys = arrays[side + "_triangles"], arrays[side + "_polygons"]
    assert source["vertices"] == faces[i].tolist() and source["polygon"] == int(polys[i])
    xyz = arrays[side + "_points_" + frame][faces[i]]
    grid = np.array([[float(begin + Fraction(co) / factor) for begin, co in zip(origin, row, strict=True)]
                     for row in source["world_local_exact"]])
    assert np.max(np.abs(xyz-grid)) <= 2.e-13, (side, xyz, grid)
    bary = np.asarray(source["barycentric"])
    point = np.asarray(source["point_world_m"])
    encoded = np.array([float(begin + Fraction(co) / factor)
                        for begin, co in zip(origin, source["point_local_exact"], strict=True)])
    assert np.max(np.abs(point-encoded)) <= 2.e-13
    residual = float(np.linalg.norm(bary @ xyz - point))
    assert np.isfinite(bary).all() and bary.min() >= -1.e-9 and abs(bary.sum() - 1.) <= 1.e-9
    assert residual <= 2.e-12, (side, t, residual)
    return t, xyz, point, residual


def pair(sample, witness, arrays, frame, expected_pair):
    coordinates = sample["coordinate_frame"]
    origin = [Fraction(c) for c in coordinates["world_origin_m_exact"]]
    factor = int(coordinates["local_coordinate_grid_per_metre"])
    roles = ("sleeve", "arm")
    result = {side: remapped(witness[side], side, arrays, frame, origin, factor) for side in roles}
    i, j = (result[side][0] for side in roles)
    sep_mm = np.linalg.norm(result["sleeve"][2] - result["arm"][2]) * 1000
    relation = witness["relation"]
    if relation == "transverse_crossing":
        assert expected_pair is not None and sep_mm <= 1.e-9
        edge = witness["edge_proof"]
        picks = [hit for hit in expected_pair["edge_proofs"] if
                 hit["edge_owner"] == edge["edge_owner"] and hit["edge"] == edge["edge_corner_indices"]]
        assert len(picks) == 1
        other = picks[0]
        assert abs(other["t"] - edge["edge_parameter"]) <= 1.e-10
        assert np.max(np.abs(np.subtract(other["barycentric"], edge["target_barycentric"]))) <= 1.e-9
        assert np.max(np.abs(np.subtract(other["endpoint_signed_mm"], edge["endpoint_plane_mm"]))) <= 1.e-8
    if relation == "positive_gap":
        assert abs(sep_mm - witness["distance_mm"]) <= 1.e-9
    if relation == "boundary_contact":
        assert sep_mm <= 1.e-9
    return {"sleeve": i, "arm": j, "relation": relation, "pair_separation_mm": float(sep_mm),
            "max_barycentric_world_residual_m": max(result[side][3] for side in roles)}


def compare(sample, expected, arrays):
    f = sample["frame"]
    frame = str(int(f)) if f == int(f) else str(f)
    assert sample["pose_sha256"] == expected["pose_sha256"]
    covered = sample["pair_coverage"]
    assert sample["status"] == "observed" and covered["complete"]
    assert covered["possible"] == expected["pair_count"] == covered["pruned_by_exact_boxes"] + covered["evaluated"]
    private = {(row["sleeve_triangle"], row["arm_triangle"]): row for row in expected["strict_crossings"]}
    actual = {(row["sleeve"]["triangle"], row["arm"]["triangle"]): row for row in sample["witnesses"]
              if row["relation"] == "transverse_crossing"}
    assert set(private) == set(actual) and sample["crossing_pairs"] == len(private)
    assert sample["coplanar_overlap_pairs"] == sample["marginal_intersection_pairs"] == 0
    classification = expected["classification"]
    assert sample["boundary_touch_pairs"] == int(classification == "touching")
    clearance = sample["clearance"]
    if classification == "separated":
        assert clearance["status"] == "above_near_threshold"
        assert expected["distance_mm"] > clearance["strictly_greater_than_mm"] == 1.
    if classification == "near":
        assert clearance["status"] == "measured_positive_near_gap"
        assert abs(clearance["distance_mm"] - expected["distance_mm"]) <= 1.e-8
    pairs = []
    for witness in sample["witnesses"]:
        key = (witness["sleeve"]["triangle"], witness["arm"]["triangle"])
        pairs.append(pair(sample, witness, arrays, frame, private.get(key)))
    return {"frame": f, "classification": classification, "crossing_pairs": len(private),
            "exact_touch_pairs": sample["boundary_touch_pairs"], "independent_minimum_mm": expected["distance_mm"],
            "ordinary_clearance": clearance, "pair_accounting_complete": True, "verified_witnesses": pairs,
            "two_view_actual_first_layers": sample["captured_views"]}


def photos(reply):
    ids = reply["value"].get("originals_delivery", {}).get("files", [])
    wire = reply["images"]
    assert len(ids) == len(wire)
    for photo, observed in zip(ids, wire, strict=True):
        path = Path(photo["path"]).resolve(strict=True)
        assert path.is_relative_to(RAW) and pin(path)["sha256"] == photo["sha256"] == observed["sha256"]
        assert path.stat().st_size == photo["bytes"] == observed["bytes"]
        with Image.open(path) as im:
            im.load()
            assert im.size == (1024, 1024) and im.format == "PNG"
    return ids


def audit(lane, case, early=False):
    receipt = read(lane)
    if not early:
        assert receipt["status"] == "candidate_observed" and receipt["preserved_native_state"]
    else:
        assert receipt["status"] == "driver_failure"
    assert receipt["asset_unchanged"] and receipt["owned_close"]["process_reaped"]
    assert not receipt["owned_close"]["released_port"]["owned_listener"]
    facts_path, arrays_path = truth(case)
    facts = read(facts_path)
    assert linked(facts["world_arrays"]) == arrays_path.resolve()
    original = receipt.get("asset") or receipt.get("input")
    if original:
        assert pin(original["path"]) == facts["source"]
    summaries = ({"short_range": pin(lane.parent / "ACTUAL_SHORT_POSE_CONTACT.json")}
                 if early else receipt["evidence_summaries"])
    audit = {}
    with np.load(arrays_path, allow_pickle=False) as arrays:
        for name in ("short_range", "full_range", "photos"):
            if name not in summaries:
                continue
            raw_report = linked(summaries[name])
            packet = read(raw_report)
            value = packet["value"]
            assert not packet["is_error"] and value["read_only"] and value["writes"] == 0
            assert not value["coverage"]["continuous_check"] and value["scene_restoration"]["exact_state_verified"]
            compare_rows = []
            for sample in value["samples"]:
                f = sample["frame"]
                label = str(int(f)) if f == int(f) else str(f)
                compare_rows.append(compare(sample, facts["frames"][label], arrays))
            audit[name] = {"ordinary": summaries[name], "compared_samples": compare_rows, "photos_reopened": photos(packet)}
    frame_mid = [x for x in audit["short_range" if early else "full_range"]["compared_samples"] if x["frame"] == 49.5][0]
    if case == "foreground":
        by_view = frame_mid["two_view_actual_first_layers"]
        front = [row for view in by_view if view["view"] == "front" for row in view["first_layers"]]
        assert len(front) == 7 and all(row["first_hit_object"] == "Foreground"
                                       and row["status"] == "registered_witness_behind_visible_surface" for row in front)
    if case == "midpose":
        assert frame_mid["crossing_pairs"] == 7 and len(audit["short_range"]["photos_reopened"]) == 6
    return {"natural_eligible": not early and case == "midpose", "case": case, "native_receipt": pin(lane),
            "product": receipt["product"], "independent_reference": pin(facts_path), "cold_arrays": pin(arrays_path),
            "all_witnesses_recomputed": True, "all_pose_hashes_match": True, "verified": audit}


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=("original", "midpose", "foreground", "touch", "gap"))
    parser.add_argument("actual", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--early-wire", action="store_true")
    args = parser.parse_args()
    leaf, target = args.actual.resolve(strict=True), args.output.resolve()
    assert leaf.is_relative_to(RAW / "engineering") and target.is_relative_to(RAW / "fixture")
    result = audit(leaf, args.case, early=args.early_wire)
    with target.open("x", encoding="utf8", newline="\n") as out:
        json.dump(result, out, ensure_ascii=False, indent=2, allow_nan=False)
        out.write("\n")
    print(pin(target))
