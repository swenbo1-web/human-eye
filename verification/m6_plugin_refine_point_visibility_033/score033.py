"""Read ordinary 033 receipts and independently compare full native coordinate arrays."""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

import fixtures033
from run033 import ROOT, pin, put, read, previous

BASIS = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-CENTER-TRANSITION-032")
COUNT = {"face": 68, "richie": 3}
TOOLS = "ordinary"


def tool(leaf, name):
    path = leaf/(name+".json")
    if not path.is_file():
        return None
    row = read(path)
    return {**row["clock"], "wall_s": (row["clock"]["received_ns"]-row["clock"]["start_ns"])/1e9,
            "error": row["isError"], "status": row["result"].get("status")}


def decoded(leaf, name):
    path = leaf/(name+"_DECODED.json")
    return read(path) if path.is_file() else None


def audit_points(family, reg, detector, before_ray, after_ray):
    points = detector.get("points")
    if not points or not before_ray or "inspection_rays" not in before_ray:
        return None
    medium = previous.row(family)["expected"]["medium_native"]
    with np.load(medium["arrays"]["path"]) as arrays:
        triangles, polygons = arrays["triangles"], arrays["polygons"]
    counts = {}
    for endpoint, ray, amount, field in (
            ("before", before_ray, "before_signed_residual_mm", "before_source_face_witness"),
            ("after", after_ray or before_ray, "signed_residual_mm", "source_face_witness")):
        verified, structural_failures, confirmed_behind, uncertain, disagree, independent_clear = 0, [], [], [], [], 0
        for row in points:
            point = row["source_vertex"]
            native = ray["inspection_rays"][str(point)]
            status = fixtures033.witness_status(native, reg["object_name"])
            exact = row[field]
            if status == "visible_native_position":
                independent_clear += 1
                if exact is None:
                    disagree.append(point)
            if status == "unknown_foreign_foreground" and row[amount] is not None:
                confirmed_behind.append(point)
            if status != "visible_native_position" and row[amount] is not None:
                uncertain.append({"point": point, "independent_ray": status, "owner": native["owner"],
                                  "gap_mm": native["front_gap_mm"]})
            if exact is None:
                continue
            face = exact["source_triangle"]
            matching = (exact["source_vertices"] == triangles[face].tolist()
                        and exact["source_polygon"] == polygons[face]
                        and point in triangles[face]
                        and exact["barycentric"] == [float(v==point) for v in triangles[face]])
            if not matching:
                structural_failures.append(point)
            verified += int(matching)
        counts[endpoint] = {"rows": len(points), "verified_native_witnesses": verified,
                            "structural_failures": structural_failures, "independently_visible": independent_clear,
                            "independently_visible_but_missing": disagree, "confirmed_behind": confirmed_behind,
                            "published_with_nonconfirming_independent_ray": uncertain}
    return counts


def compare(family, leaf, case, stage, row, before_ray, after_ray):
    before = np.load(leaf/"SELECTED_MEDIUM_ARRAYS.npz")
    file_after = leaf/"ACTUAL_TRIAL_ARRAYS.npz"
    after = np.load(file_after) if file_after.is_file() else before
    reg = read(Path(previous.row(family)["registration"]["path"]))
    ids = np.flatnonzero(np.any(before["evaluated"] != after["evaluated"], axis=1))
    changed = set(map(int, ids))
    changed_key = set(map(int, np.flatnonzero(np.any(before["key"] != after["key"], axis=1))))
    source_changes = int(np.any(before["source"] != after["source"], axis=1).sum())
    allowed = set(previous.row(family)["center_permission"]["vertices"])
    hard = set().union(*reg["hard_regions"].values())
    result = {"changed_ids": ids.tolist(), "changed_native_vertices": len(changed),
              "authored_and_evaluated_ids_match": changed == changed_key,
              "source_vertex_changes": source_changes,
              "hard_changes": sorted(changed & hard), "outside_changes": sorted(changed - allowed),
              "native_before": pin(leaf/"SELECTED_MEDIUM_ARRAYS.npz"),
              "native_after": pin(file_after) if file_after.is_file() else None}
    point = row["target_vertex"]
    detail = leaf/"READ_DETECTION_POINTS.json"
    review = read(detail)["result"] if detail.is_file() else stage.get("retained_review")
    cases = (("before", before_ray), ("after", after_ray))
    result["independent_target_visibility"] = {k: fixtures033.witness_status(x["target"], reg["object_name"])
                                               for k, x in cases if x is not None}
    result["independent_center_visibility"] = {k: fixtures033.witness_status(x["center"], reg["object_name"])
                                               for k, x in cases if x is not None}
    if point is not None:
        result["target_vertex"] = point
        medium = previous.row(family)["expected"]["medium_native"]
        matrix = np.load(medium["arrays"]["path"])["matrix"]
        local_delta = after["evaluated"][point].astype(np.float64)-before["evaluated"][point]
        result["target_movement_mm"] = float(np.linalg.norm(matrix[:3, :3]@local_delta)*reg["units_m"]*1000)
        result["target_changed_native"] = point in changed
    forecast = stage.get("measure", {}).get("transition", {})
    result["forecast"] = {k: forecast.get(k) for k in ("status", "reason", "changed_vertices", "writable_vertices",
                                                      "center", "solve_wall_ns", "visibility_before") if k in forecast}
    response = stage.get("preview", {})
    result["preview_refusal"] = (response.get("reason") or response.get("error")) if not file_after.exists() else None
    if review and (detector := review.get("transition_detection")):
        result["detected_center"] = detector.get("center")
        result["coverage"] = detector.get("inspection_counts")
        result["classification"] = detector.get("residual_counts")
        result["checks"] = review.get("checks", {}).get("status")
        result["motion"] = detector.get("motion")
        result["scoped_coordinate_checks"] = detector.get("coordinate_checks")
        result["contact"] = {key: {"status": item.get("status"), "keys": list(item)}
                             for key, item in review.get("checks", {}).items()
                             if "contact" in key and isinstance(item, dict)}
        result["detected_target"] = next((p for p in detector.get("points", []) if p["source_vertex"] == point), None)
        result["point_visibility_work"] = detector.get("point_visibility_work")
        result["detector_wall_ns"] = detector.get("work", {}).get("actual_read_wall_ns")
        result["independent_point_audit"] = audit_points(family, reg, detector, before_ray, after_ray)
    automatic = response.get("transition_detection")
    if automatic:
        result["automatic"] = {k: automatic.get(k) for k in ("status", "inspection_counts", "point_visibility_work", "work")}
    if case == "open" and file_after.is_file():
        archived = np.load(BASIS/"scoring"/(family+"_candidate_native")/"NATIVE.npz")
        result["equal_to_prior_032_all_evaluated_coordinates"] = np.array_equal(after["evaluated"], archived["local"])
        result["equal_to_prior_032_move_count"] = len(ids) == COUNT[family]
        if family == "face":
            selected_path = leaf/"SELECTED_MEDIUM_MEASURE.json"
            if selected_path.is_file():
                old = read(selected_path)["result"]["points"]
            else:
                actual_032 = Path(previous.row(family)["expected"]["baseline_full_measure"]["path"])
                old = read(actual_032)["selected_measure"]["points"]
            point_row = next(p for p in old if p["vertex"] == 7030)
            result["exterior_7030"] = {"previous": point_row, "changed_in_trial": 7030 in changed}
    return result


def summarize(family, case, leaf):
    status = read(leaf/"RESULT.json")
    result = {"status": status["status"], "result": pin(leaf/"RESULT.json"),
              "owned_gui": status.get("gui_close"), "wall_s": status["wall_ns"]/1e9}
    names = ("BOUND", "SELECTED_MEDIUM", "SELECTED_MEDIUM_MEASURE", "TRANSITION_READ", "ACTUAL_TRANSITION_PREVIEW", "READ_DETECTION_POINTS",
             "READ_RETAINED_MEDIUM", "COMPLETE_WIRE", "CLOSEUP_WIRE", "SAME_DRAFT_AFTER_PHOTOS",
             "COMMIT_WITHOUT_PHOTOS", "SELECTED_AND_SAVED", "PRODUCT_VERIFY_REOPEN", "RESTORE_SELECTED_MEDIUM", "OLD_TRIAL_STALE",
             "STRICT_READ", "STRICT_WRITE", "STALE_SCOPE_DETECTION", "UNPERMITTED_EXTERNAL_SAVE")
    result["tools"] = {n: value for n in names if (value := tool(leaf, n)) is not None}
    result["deliveries"] = [pin(p) for p in sorted((leaf/"delivery").glob("*.blend"))]
    result["closed_clients"] = {directory: read(path)
                                for directory in ("ordinary", "independent_product_reopen")
                                if (path := leaf/directory/"CLOSED.json").is_file()}
    if "stage" not in status:
        return result
    stage = read(leaf/"STAGE.json")
    row = fixtures033.plan().get(family, {}).get(case)
    if row is not None:
        result["independent_before_bind_ray"] = decoded(leaf, "BEFORE_ORDINARY_BIND")
        if (leaf/"SELECTED_MEDIUM_ARRAYS.npz").is_file():
            result.update(compare(family, leaf, case, stage, row, decoded(leaf, "ACTUAL_SELECTED_MEDIUM_RAY"),
                                  decoded(leaf, "ACTUAL_TRIAL_RAY")))
    if case == "external":
        before = np.load(stage["actual_native_before"]["path"])
        after = np.load(stage["actual_native_after"]["path"])
        result["external_edit_changed"] = np.flatnonzero(np.any(before["evaluated"] != after["evaluated"], axis=1)).tolist()
    if case == "occluded":
        result["broad_8061"] = read(leaf/"OCCLUSION_DETECTOR_RESULT.json")
    return result


def run(arm, candidate, out):
    inventory = {}
    for name, generation in (("A", arm), ("B", candidate)):
        loc = ROOT/"engineering"/generation
        parts = read(loc/"RESULT.json")
        inventory[name] = {"product": parts["product"], "controls": {}}
        for row in parts["cases"]:
            family, case = row["family"], row["case"]
            item = summarize(family, case, loc/(family+"_"+case))
            inventory[name]["controls"][family+":"+case] = item
            print(name, family, case, item["status"], item.get("changed_native_vertices"), item.get("target_movement_mm"))
    out.parent.mkdir(parents=True, exist_ok=False)
    put(out, inventory)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original")
    parser.add_argument("candidate")
    parser.add_argument("out", type=Path)
    opts = parser.parse_args()
    run(opts.original, opts.candidate, opts.out)
