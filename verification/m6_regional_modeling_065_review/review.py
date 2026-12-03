"""Audit 065 from its raw ordinary wire, native geometry, references and fixed Git source."""

import hashlib
import json
import re
import subprocess
from pathlib import Path

import numpy as np


HERE = Path(__file__).resolve().parent
RUNS = Path("D:/HumanEye/runs")
ROOT = RUNS / "M6-PLUGIN-REGIONAL-MODELING-DIAGNOSIS-065"
PRODUCT = "4b27f8dff29aa17cfdfa1a3a8f84446a116b3547"


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inventory_and_product():
    path = ROOT / "RAW_INVENTORY.json"
    assert digest(path) == "e8fc8e9270ae724f69abdd2043643cc4687fc061d0e0783997eca698777d08e6"
    inventory = read(path)
    names = set()
    for row in inventory["files"]:
        p = (ROOT / row["relative"]).resolve()
        assert p.is_relative_to(ROOT) and p == Path(row["path"]).resolve() and p not in names
        assert p.stat().st_size == row["bytes"] and digest(p) == row["sha256"]
        names.add(p)
    folder = ROOT / "candidate_B_003"
    product = read(folder / "PRODUCT.json")["product"]
    assert product["commit"] == PRODUCT
    src = folder / "src"
    hashes = {x["path"]: x["sha256"] for x in product["identity"]["source_files"]}
    hashes["pyproject.toml"] = digest(src / "pyproject.toml")
    listing = subprocess.check_output(["git", "ls-tree", "-rz", PRODUCT, "--", *hashes], cwd=HERE.parents[1])
    git_files = dict((p.decode(), h.split()[-1].decode()) for h, p in (
        pair.split(b"\t", 1) for pair in listing.rstrip(b"\0").split(b"\0")))
    for name, sha in hashes.items():
        data = (src / name).read_bytes()
        assert hashlib.sha256(data).hexdigest() == sha
        git_hash = hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
        assert git_hash == git_files[name]
    return {"raw_files": len(names), "bytes": sum(p.stat().st_size for p in names),
            "inventory_sha256": digest(path), "product_files_bound_to_git": len(hashes),
            "runtime_sha256": product["identity"]["source_sha256"]}


def wire(slot):
    archived = read(slot / "ACTUAL_DIAGNOSIS.json")
    tx, rx = ([json.loads(line) for line in (slot / "ordinary" / f"{side}.jsonl").read_text(
        encoding="utf-8").splitlines() if line] for side in ("TX", "RX"))
    request, = [f for f in tx if f.get("params", {}).get("name") == "human_eye_regional_modeling"]
    assert request["params"]["arguments"] == archived["arguments"]
    response, = [f["result"] for f in rx if f.get("id") == request["id"]]
    assert not response["isError"] and len(response["content"]) == 1
    body = json.loads(response["content"][0]["text"])
    assert body == archived["body"] and body["writes"] == 0
    return body


def face(slots):
    eye = slots["fengchi_v21_face"]["candidates"]
    grid = read(RUNS / "M6-PLUGIN-REFINE-OPPOSITE-EYE-048/registration/BASE_POINTS.json")
    samples = np.asarray([c["front"]["world"] for row in grid["target"] for c in row if c["status"] == "measured"])
    assert len(samples) == 286 and len(eye) == 1
    distance = np.linalg.norm(samples[:, 1:] - np.asarray(eye[0]["world_xyz"])[1:], axis=1).min() * 1000
    assert slots["controlled_face_current"]["candidates"] == slots["controlled_face_normal"]["candidates"]
    assert slots["controlled_face_normal"]["candidates"] == slots["controlled_face_lighting"]["candidates"]
    source = RUNS / "M6-PLUGIN-DENT-REPAIR-022/fixture_face/private_scoring"
    with np.load(source / "before_damaged/GEOMETRY.npz") as base, np.load(source / "PRIVATE_NATIVE_TARGETS.npz") as truth:
        offsets = truth["ideal_world_displacement"]
        actual = []
        for candidate in slots["controlled_face_current"]["candidates"]:
            ref = candidate["source"]
            corners = base["faces"][ref["native_triangle"]]
            actual.append(float(np.linalg.norm(np.asarray(ref["barycentric"]) @ offsets[corners]) * 1000))
        coords = base["points"][truth["native_damage_mask"]] @ base["matrix"][:3, :3].T + base["matrix"][:3, 3]
    result = {"wind_projected_distance_mm": float(distance), "controlled_selected_true_offset_mm": actual,
              "controlled_true_peak_mm": float(np.linalg.norm(offsets, axis=1).max() * 1000)}
    configs = read(ROOT / "face/intake/FROZEN_CASES_001.json")
    for case, world in [("fengchi_v21_face", samples), ("controlled_face_current", coords)]:
        opt = configs[case]["case"]["settings"]
        matrix, size = np.asarray(opt["camera_matrix"]), np.asarray(opt["resolution"])
        xy = size / 2 + (world - matrix[:3, 3]) @ matrix[:3, :2] * [1, -1] * max(size) / opt["orthographic_scale"]
        inside = lambda r: np.all((xy >= r[:2]) & (xy < r[2:]), axis=1)
        assert inside(opt["crop"]).all()
        protected = np.any([inside(box["rect"]) for box in opt["protected_rects"]], axis=0)
        result[case] = {"in_coarse_view": len(xy), "outside_protection_rectangles": int((~protected).sum()),
                        "reopened_seed_disposition": read(HERE / f"{case}.json")["target_seed_counts"]}
    return result


def football(slots, brief):
    delta = read(ROOT / "private_score/FOOTBALL_DELTA_001.json")
    previous = read(HERE.parent / "m6_modeling_task_families/SOURCE_CHECK.json")
    groups = slots["richie_sock"]["geometric_boundary_candidates"]
    truth = set(delta["sock"]["incident_native_v7_triangles"])
    overlap = {i: truth.intersection(g["native_incident_triangles"]) for i, g in enumerate(groups, 1)}
    ranks = sorted(k for k, v in overlap.items() if v)
    assert len(truth) == 44 and set.union(*overlap.values()) == truth
    simple = brief["geometric_boundary_candidates"]
    assert all(all(full[k] == value for k, value in summary.items()) for full, summary in zip(groups, simple))
    assert len(simple) + brief["omitted_boundary_candidates"] == len(groups)
    assert previous["original_football_project_files"]["Richie"]["added_triangles"] == delta["sock"]["v8_added_triangles"]
    knees = slots["finch_knee"]["both_knees"]
    native = read(ROOT / "fold/independent_002/WITNESSES.json")["witnesses"]
    reweighted = set(delta["fold"]["v8_weight_rows_changed"])
    difference = []
    for side, group in knees.items():
        independent = {tuple(g["edge"]): g for g in native[side]}
        for seen in group["candidates"]:
            pair = tuple(seen["source_edge"])
            assert set(pair) <= reweighted
            difference.extend(np.abs(np.asarray(seen["rest_ready_flex_lengths_mm"]) - independent[pair]["actual_lengths_mm"]))
    assert max(difference) < .001
    foreground = read(ROOT / "fold/physical_occluder_002/OCCLUDER.json")
    return {"sock_ranks_with_prior_repair": ranks, "sock_groups": len(groups), "sock_default_groups": len(simple),
            "sock_splits": slots["richie_sock"]["split_index_oppositely_oriented_skin_pairs"],
            "sock_prior_witnesses": len(truth), "knee_visible_edges": {
                s: k["coverage"]["visible_in_both_poses"] for s, k in knees.items()},
            "knee_representative_groups": {s: len(k["candidates"]) for s, k in knees.items()},
            "knee_left_rest_ready_flex_mm": knees["left"]["candidates"][0]["rest_ready_flex_lengths_mm"],
            "eight_representative_length_max_difference_mm": float(max(difference)),
            "knee_left_with_front_object": foreground["new_visible_coverage"]["visible_in_both_poses"]}


if __name__ == "__main__":
    seal = inventory_and_product()
    slots = {p.parent.name: wire(p) for p in (ROOT / "ordinary/diagnosis_002").glob("*/B")}
    assert len(slots) == 6
    brief = wire(ROOT / "ordinary/brief_001/richie_sock/B")
    lifecycle = [read(p) for p in (ROOT / "ordinary").glob("*/*/*/RESULT.json")]
    assert len(lifecycle) == 17
    assert all(r["stdio_exit"]["exit_code"] == 0 and r["blender_exit"]["exit_code"] == 0
               and r["blender_exit"]["released_port"] and r["blender_exit"]["owned_copy_unchanged"]
               and r["blender_exit"]["source_unchanged"] for r in lifecycle)
    failures = [re.findall(r"^FAIL: (.+)$", (ROOT / f"UNIT_FINAL_{arm}.log").read_text(
        encoding="utf8").split("Ran 43 tests")[0], flags=re.MULTILINE) for arm in ("A", "B")]
    assert len(failures[0]) == 2 and failures[0] == failures[1]
    print(json.dumps({"seal": seal, "face": face(slots), "football": football(slots, brief),
                      "ordinary_final_receipts": len(slots) + 1, "ordinary_slots_closed": len(lifecycle),
                      "same_existing_failures": failures[0]}, indent=2, allow_nan=False))
