"""Read only the sealed 027 files. Use the installed NumPy interpreter with -I -B."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
import tarfile

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "m6_sparse_refine_target_026_review"), str(HERE)]
from audit import arrays, checked, mark_equations
from verify_delivery import blob_id, git, hash_file, read, trees
from model_calls import audit_slots, check_light

ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-JOINT-REFINE-TARGET-027")
REPO = Path("D:/CodexStorage/worktrees/m6-model-selection/hefe")
FOLDER = "verification/m6_plugin_joint_refine_target_027"
PARENT = "eb4214a9d0434a644e68dabd4d00a1f974cb4912"
FIRST = "0885b0b0cfe93e3cf4116958a399c04b5a33d018"
PRODUCT = "982a3b96a82f9fc1eca89351c7e9773cc156b1f6"
DELIVERY = "cab27dad33909b24127739fe3fbff6e84ae4c691"
INVENTORY = "d7437284911d47c9f61f6c6262b56d3a0a0fb8521afbb3fd97b4cb6d4ddca034"


def verify_files(raw, repo):
    evidence = read(repo / FOLDER / "EVIDENCE.json")
    inventory_path = checked(evidence["inventory"])
    assert evidence["parent"] == PARENT and inventory_path == raw / "RAW_INVENTORY.json"
    assert hash_file(inventory_path) == INVENTORY
    inventory = read(inventory_path)
    seen = set()
    size = 0
    for row in inventory["files"]:
        path = checked(row)
        assert path.is_relative_to(raw) and path == (raw / row["relative"]).resolve() and path not in seen
        seen.add(path)
        size += row["bytes"]
    assert size == inventory["file_bytes"] and len(seen) == inventory["entries"]
    for name, pin in evidence["primary_evidence"].items():
        assert checked(pin) == raw / name and raw / name in seen
    for child, parent in ((FIRST, PARENT), (PRODUCT, FIRST), (DELIVERY, PRODUCT)):
        assert git(repo, "rev-parse", child + "^").decode().strip() == parent
    commits = {}
    for name, commit in (("candidate", FIRST), ("candidate_recovery", PRODUCT)):
        product = read(raw / name / "PRODUCT.json")
        ids = product["product"]["identity"]
        assert commit == product["commit"] == product["product"]["commit"]
        tree = trees(repo, commit)
        with tarfile.open(checked(product["archive"])) as archive:
            for row in ids["source_files"]:
                path = row["path"]
                data = archive.extractfile(path).read()
                assert sha256(data).hexdigest() == row["sha256"] and tree[path] == blob_id(data)
                assert data == (raw / name / "src" / path).read_bytes()
        commits[name] = {"commit": commit, "sha256": ids["source_sha256"], "files": len(ids["source_files"])}
    assert commits["candidate_recovery"]["sha256"] == "e91704471abd34de667d046e2be38432dbb10adb5cc05e1cfcb7e091a999591c"
    tree = trees(repo, DELIVERY)
    changes = git(repo, "diff", "--name-only", PRODUCT, DELIVERY).decode().splitlines()
    assert changes and all(p.startswith(FOLDER + "/") and tree[p] == blob_id((repo / p).read_bytes()) for p in changes)
    for row in evidence["source_files"]:
        assert tree[FOLDER + "/" + row["relative"]] == blob_id(checked(row).read_bytes())
    return {"sha256": INVENTORY, "count": len(seen), "bytes": size, "git_files": len(changes), "sources": commits}


def actual_mesh(raw, case, public):
    archive = raw / "engineering/live_002" / case
    quality = read(raw / "scoring" / case / "QUALITY.json")
    score = read(checked(quality["actual"]))
    old_score = read(checked(quality["original_026"]))
    private = read(checked(score["before_input"]))
    before = arrays(private["native_before"]["arrays"])
    truth = arrays(private["score_truth"])
    old = arrays(old_score["independent_reopen"]["arrays"])
    actual = arrays(score["independent_reopen"]["arrays"])
    lane = read(archive / "RESULT.json")
    verify = read(checked(quality["reopen"]))
    readback = verify["verification"]["readback"]
    independent = read(checked(score["independent_reopen"]["proof"]))
    assert checked(lane["delivery"]) == checked(score["source"])
    assert verify["saved_file"]["sha256"] == independent["source_sha256"] == lane["delivery"]["sha256"]
    assert len({independent["pid"], readback["pid"], verify["save_receipt"]["saved_host_pid"]}) == 3
    assert all(readback["checks"].values()) and check_local_hash(actual) == readback["evaluated_positions_sha256"]
    for grid in (old, actual, truth):
        for key in ("triangles", "matrix", "polygons", "loops"):
            np.testing.assert_array_equal(grid[key], before[key])
    reg = read(checked(public["registration"]))
    scale = reg["units_m"] * 1000
    axis = np.asarray(reg["view_direction_outward"], dtype=float)
    axis /= np.linalg.norm(axis)
    guide, = [g for g in read(checked(public["sparse_targets"]))["guides"] if g["target_id"] == public["target_id"]]
    proposal = read(archive / "PREVIEW.json")["business"]
    detail = proposal["surface_estimate"]
    assert proposal["evaluated_geometry_sha256"] == readback["restored_geometry_sha256"]
    ids, m, limits = mark_equations(guide, detail["evidence"], before, axis, scale)
    outside = ~np.isin(np.arange(len(before["local"])), ids)
    for key in ("local", "world"):
        assert old[key][outside].tobytes() == actual[key][outside].tobytes()
    hard = np.unique(np.concatenate(list(reg["hard_regions"].values())))
    for mask in (hard, before["weights"] == 0):
        assert before["local"][mask].tobytes() == actual["local"][mask].tobytes()
    shifts = (actual["world"] - before["world"]) * scale
    magnitude = np.linalg.norm(shifts, axis=1)
    observed = m @ (shifts[ids] @ axis)
    tail = np.max(np.abs(limits - observed[:, None]), axis=1)
    normal = np.linalg.norm(truth["world"] - before["world"], axis=1) * scale <= 0.003
    assert magnitude[normal].max() <= 0.003
    old_mm = np.linalg.norm(old["world"] - before["world"], axis=1).sum() * scale
    desired = {r["triangle"]: r["desired_operator_step_mm"] for r in private["valid_target_intent"]["points"]}
    errors = np.array([desired[row["triangle"]] for row in guide["points"]]) - observed
    np.testing.assert_allclose(errors, [r["independent_intent_residual_mm"] for r in quality["marks"]], atol=1e-8)
    np.testing.assert_allclose(magnitude.sum() - old_mm, quality["dose_delta_mm"], atol=1e-8)
    contacts = read(archive / "REVIEW.json")["business"]["checks"]["contact_and_face_orientation"]
    assert contacts["status"] == "pass" and contacts["contacts"]["completed"] and all(
        contacts["contacts"][key] == 0 for key in ("new_penetration_count", "unknown_pair_count", "new_boundary_touch_count"))
    assert contacts["flips"]["fail_count"] == contacts["flips"]["unknown_count"] == 0
    assert magnitude.max() < detail["strength_cap_mm"] and lane["gui_close"]["exit_code"] == 0
    first = reg["source_vertices"]
    center = np.array(reg["barycentric"])
    remaining = [float(center @ ((truth["world"] - g["world"])[first] @ axis) * scale) for g in (before, actual)]
    return {"hits": int(np.count_nonzero(np.abs(errors) <= 0.105)), "count": len(errors), "errors_mm": errors.tolist(),
            "center_remaining_before_after_mm": remaining, "public_worst_case_mm": tail.tolist(), "outside_equal": int(outside.sum()),
            "total_mm": magnitude.sum(), "change_in_total_mm": magnitude.sum()-old_mm, "peak_mm": magnitude.max(),
            "normal_moved_over_3um": int(np.count_nonzero(magnitude[normal] > 0.003)), "endpoint_checks": contacts["status"],
            "reopen_count": 2, "delivery_sha256": lane["delivery"]["sha256"], "wall_s": lane["wall_ns"]/1e9}


def check_local_hash(grid):
    return sha256(grid["local"].astype("<f4").tobytes()).hexdigest()


def exercise(raw):
    from human_eye_plugin.local_refine import LocalRefinement
    from human_eye_plugin.local_refine_sparse_profile import propose

    frozen = read(raw / "intake/FROZEN.json")
    cases = {case: actual_mesh(raw, case, read(checked(frozen["rows"][case]))) for case in ("face", "holdout", "new_config")}
    assert [(v["hits"], v["count"]) for v in cases.values()] == [(3, 3), (2, 2), (2, 2)]
    controls = {}
    for case in ("normal", "no_target", "conflict", "external_edit", "shared_infeasible"):
        lane = read(raw / "engineering/live_002" / case / "RESULT.json")
        assert lane["gui_close"]["process_reaped"] and lane["gui_close"]["exit_code"] == 0 and not lane.get("delivery")
        controls[case] = lane["status"]
    shared = read(raw / "engineering/live_002/shared_infeasible/CONTROL.json")
    assert shared["original_restored"]["base_evaluated_geometry_exact"] and not shared["denied"]["wrote_shape_key"]
    assert shared["denied"]["existing_preview_ref"] == shared["compatible_preview"]["preview_ref"]
    app = read(raw / "runtime/app_qualification_001/RESULT.json")
    assert len(app["slots"]) == 3 and all(s["status"] == "pass" for s in app["slots"])
    slots, light_calls = audit_slots(raw, LocalRefinement)
    trial = check_light(raw, light_calls, arrays, checked, propose)
    return {"geometry": cases, "engineering_no_write_controls": controls, "zero_model_client_preflights": 3,
            "model": slots, "offline_strength_recheck": trial}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, default=ROOT)
    parser.add_argument("--repo", type=Path, default=REPO)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    raw = args.raw.resolve()
    pins = verify_files(raw, args.repo)
    sys.path.insert(0, str(raw / "candidate_recovery/src"))
    results = {"delivery": DELIVERY, "inventory": pins, **exercise(raw)}
    output = json.dumps(results, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if args.out:
        args.out.write_bytes(output.encode("utf8"))
    else:
        print(output, end="")
