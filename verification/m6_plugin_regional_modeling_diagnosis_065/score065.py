"""Score frozen ordinary receipts against independent sources kept out of candidate calls."""

from pathlib import Path
from time import perf_counter_ns

import numpy as np

from run065 import ROOT, need, pin, put, read


def actual(name):
    path = ROOT / "ordinary/diagnosis_002" / name / "B/ACTUAL_DIAGNOSIS.json"
    call = read(path)
    need(not call["is_error"] and call["body"]["writes"] == 0, "Unqualified actual ordinary diagnosis")
    return call["body"], pin(path)


def face_truth():
    damaged, damaged_pin = actual("controlled_face_current")
    normal, normal_pin = actual("controlled_face_normal")
    light, light_pin = actual("controlled_face_lighting")
    truth = ROOT.with_name("M6-PLUGIN-DENT-REPAIR-022") / "fixture_face/private_scoring"
    endpoints = truth / "before_damaged/GEOMETRY.npz"
    targets = truth / "PRIVATE_NATIVE_TARGETS.npz"
    verdicts = []
    with np.load(endpoints, allow_pickle=False) as mesh, np.load(targets, allow_pickle=False) as target:
        world = mesh["points"] @ mesh["matrix"][:3, :3].T + mesh["matrix"][:3, 3]
        motion = target["ideal_world_displacement"]
        damaged_vertices = target["native_damage_mask"]
        for mark in damaged["candidates"]:
            address = mark["source"]
            corners = mesh["faces"][address["native_triangle"]]
            weights = np.asarray(address["barycentric"])
            position = weights @ world[corners]
            source_error = np.linalg.norm(position - mark["world_xyz"]) * 1000
            need(source_error < .05, "The controlled-face material point identity changed")
            hit = float(weights @ damaged_vertices[corners])
            ideal = float(np.linalg.norm(weights @ motion[corners]) * 1000)
            verdicts.append({"rank": mark["rank"], "native_triangle": address["native_triangle"],
                             "source_recheck_error_mm": float(source_error), "material_point_damage_support": hit,
                             "private_ideal_displacement_mm": ideal,
                             "current_only_estimate_mm": mark["current_surface_inward_estimate_range_mm"]})
        peak = float(np.max(np.linalg.norm(motion, axis=1)) * 1000)
        domain_size = int(damaged_vertices.sum())
    return {"inputs": [damaged_pin, normal_pin, light_pin, pin(endpoints), pin(targets)],
            "new_normal_raw_candidates": len(normal["candidates"]), "new_light_only_raw_candidates": len(light["candidates"]),
            "full_candidate_records_equal_across_all_three": damaged["candidates"] == normal["candidates"] == light["candidates"],
            "damaged_and_normal_have_different_native_geometry": (
                damaged["native_binding"]["base_geometry_sha256"] != normal["native_binding"]["base_geometry_sha256"]),
            "normal_and_light_only_same_native_geometry": (
                normal["native_binding"]["base_geometry_sha256"] == light["native_binding"]["base_geometry_sha256"]),
            "private_damaged_points": domain_size, "private_peak_damage_depth_mm": peak, "ranked_truth": verdicts,
            "ranks_on_actual_damaged_support": [item["rank"] for item in verdicts
                                                 if item["private_ideal_displacement_mm"] > .003]}


def eye_truth():
    candidate, receipt = actual("fengchi_v21_face")
    root = ROOT.with_name("M6-PLUGIN-REFINE-OPPOSITE-EYE-048")
    archive = root / "native/base/NATIVE.npz"
    grid_path = root / "registration/BASE_POINTS.json"
    patch = [cell["front"]["world"] for row in read(grid_path)["target"] for cell in row
             if cell.get("status") == "measured" and cell.get("front") and cell["front"].get("owner") == "subject"]
    score = []
    with np.load(archive, allow_pickle=False) as source:
        for mark in candidate["candidates"]:
            address = mark["source"]
            xyz = np.asarray(mark["world_xyz"])
            from_triangle = np.asarray(address["barycentric"]) @ source["world"][source["triangles"][address["native_triangle"]]]
            source_error = float(np.linalg.norm(xyz - from_triangle) * 1000)
            nearest_mm = float(np.min(np.linalg.norm(np.asarray(patch)[:, 1:] - xyz[1:], axis=1)) * 1000)
            score.append({"rank": mark["rank"], "native_triangle": address["native_triangle"],
                          "source_recheck_error_mm": source_error, "nearest_archived_under_eye_yz_mm": nearest_mm,
                          "hits_archived_patch_with_half_mm_margin": nearest_mm <= .5 and source_error < .05})
    return {"inputs": [receipt, pin(archive), pin(grid_path)], "archived_confirmed_sample_count": len(patch),
            "ranked_truth": score, "candidate_has_authorized_ideal_target": False}


def football_truth(path):
    truth = read(path)
    sock, sock_pin = actual("richie_sock")
    fold, fold_pin = actual("finch_knee")
    actual_boundaries = set(truth["sock"]["incident_native_v7_triangles"])
    sock_ranks = []
    covered = set()
    for rank, group in enumerate(sock["geometric_boundary_candidates"], 1):
        overlap = actual_boundaries.intersection(group["native_incident_triangles"])
        if overlap:
            covered.update(overlap)
            sock_ranks.append({"rank": rank, "side": group["character_side"], "neighbors": len(overlap),
                               "classification": group["classification"]})
    changed_weights = set(truth["fold"]["v8_weight_rows_changed"])
    changed_shape = set(truth["fold"]["v8_original_rest_rows_changed"])
    fold_overlap = {side: [] for side in fold["both_knees"]}
    for side, knee in fold["both_knees"].items():
        for mark in knee["candidates"]:
            corners = {int(vertex) for triangle in mark["source_triangle_vertices"] for vertex in triangle}
            fold_overlap[side].append({"pre_visibility_rank": mark["rank_in_original_posterior_screen"],
                                       "source_edge": mark["source_edge"],
                                       "candidate_ends_reweighted_in_v8": len(changed_weights.intersection(mark["source_edge"])),
                                       "visible_face_corners_reweighted_in_v8": len(changed_weights & corners),
                                       "visible_face_corners_changed_in_v8_rest": len(changed_shape & corners)})
    return {"pins": [pin(path), sock_pin, fold_pin],
            "sock": {"prior_closed_edge_incident_source_triangles": len(actual_boundaries),
                     "prior_incident_source_triangles_found_in_any_ranked_group": len(covered),
                     "v8_adjacent_ranked_groups": sock_ranks,
                     "ranked_protected_openings": [rank for rank, group in enumerate(sock["geometric_boundary_candidates"], 1)
                                                   if group["classification"] == "circumferential_opening_protect"]},
            "fold": {"prior_changed_weight_rows": len(changed_weights), "prior_changed_rest_rows": len(changed_shape),
                     "visible_source_candidates_with_posthoc_v8_overlap": fold_overlap}}


if __name__ == "__main__":
    start = perf_counter_ns()
    directory = ROOT / "private_score"
    result = {"controlled_face": face_truth(), "fengchi_face": eye_truth(),
              "football": football_truth(directory / "FOOTBALL_DELTA_001.json")}
    result["scoring_wall_ns"] = perf_counter_ns() - start
    put(directory / "ACTUAL_SCORES_001.json", result)
