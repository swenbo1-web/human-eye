"""Ground 3D counterpart proposals in the fixed complete-scene cameras."""

from collections import Counter
from math import isfinite

import numpy as np

VISIBLE = "verified_visible_native_surface"
BUDGET = {
    "first_packet": 4,
    "open_in_order": 2,
    "pair_checks": 3,
    "surface_samples_per_side": 12,
    "ray_addresses": 192,
    "required_usable_addresses": 3,
    "first_pixel_max_spacing_ratio": 1.75,
    "same_material_point_tolerance_m": 1e-5,
}


def address(row):
    return row["yaw"], *row["pixel_rc"]


def is_subject(row, source):
    return (row["status"] == VISIBLE and row.get("source_object_id") == source[0]
            and row.get("source_uid") == source[1])


def usable(row, plan, point_m, face_row, faces, source):
    if not is_subject(row, source) or not 0 <= int(row["triangle"]) < len(faces):
        return False
    if np.linalg.norm(np.asarray(row["xyz_world"]) - point_m) > plan["meters_per_pixel"] * BUDGET["first_pixel_max_spacing_ratio"]:
        return False
    actual = int(row["triangle"])
    return actual == face_row or len(np.intersect1d(faces[face_row], faces[actual], assume_unique=True)) >= 2


def stage_grounding(method_result, baseline, record, optical):
    world, faces, _ = record["geometry"]
    source = record["body"]["source_object_id"], record["body"]["source_uid"]
    baseline_rows = baseline["public"]
    cache = {}
    pairs = []
    selected = []
    exhausted = False

    def cast(where):
        nonlocal exhausted
        key = where["yaw"], where["row"], where["column"]
        if key not in cache:
            if len(cache) >= BUDGET["ray_addresses"]:
                exhausted = True
                return {"yaw": key[0], "pixel_rc": list(key[1:]), "status": "counterpart_ray_budget"}
            cache[key] = optical.probe(*key)
        return cache[key]

    def examine(side):
        center = side["center"]
        samples = [sample for sample in side["samples"] if
                   (sample["point_m"], sample["triangle_index"]) != (center["point_m"], center["triangle_index"])]
        samples = samples[:BUDGET["surface_samples_per_side"]]
        records = []
        found = []
        accepted_addresses = set()
        open_hit = None
        for ordinal, point in enumerate([center, *samples]):
            xyz = np.asarray(point["point_m"], dtype=np.float64)
            face = int(point["triangle_index"])
            if xyz.shape != (3,) or not np.isfinite(xyz).all() or not 0 <= face < len(faces):
                raise ValueError("method proposed a malformed current source point")
            options = list(optical.project(xyz))
            for where in options:
                pitch = float(where["meters_per_pixel"])
                if not isfinite(pitch) or pitch <= 0:
                    raise ValueError("registered view pixel pitch is invalid")
            options.sort(key=lambda p: (max(abs(p["subpixel_rc"][i] - p["pixel_rc"][i])
                                            for i in range(2)), p["yaw"]))
            for where in options:
                key = where["yaw"], where["row"], where["column"]
                hit = cast(where)
                good = usable(hit, where, xyz, face, faces, source)
                records.append({"sample": ordinal, "proposed": point, "projection": where,
                                "actual_full_scene_hit": hit, "bound_to_current_source": bool(good)})
                if good and ordinal == 0 and open_hit is None:
                    open_hit = hit
                if good and key not in accepted_addresses:
                    if all(np.linalg.norm(np.asarray(obs["xyz_world"]) - hit["xyz_world"])
                           > BUDGET["same_material_point_tolerance_m"] for obs in found):
                        accepted_addresses.add(key)
                        found.append(hit)
                        break
                if exhausted:
                    break
            # The selected centers have priority over more samples and later pairs.
            if ordinal == 0 and open_hit is None:
                break
            if exhausted or len(found) >= BUDGET["required_usable_addresses"] + 3:
                break
        passed = open_hit is not None and len(found) >= BUDGET["required_usable_addresses"]
        return {"passed": passed, "center_witness": open_hit, "witnesses": found, "rays": records,
                "reason": "qualified" if passed else ("current_center_unverified" if open_hit is None
                                                       else "insufficient_distinct_source_addresses")}

    def same_source_patch(witnesses, held):
        near = []
        for row in held["witnesses"] + held["cross_view_witnesses"]:
            if not is_subject(row, source):
                continue
            point = np.asarray(row["xyz_world"])
            tri = int(row["triangle"])
            if not 0 <= tri < len(faces):
                continue
            for witness in witnesses:
                other = int(witness["triangle"])
                if address(row) == address(witness):
                    return True
                if (tri == other or len(np.intersect1d(faces[tri], faces[other], assume_unique=True)) >= 2):
                    if np.linalg.norm(point - witness["xyz_world"]) <= .003:
                        near.append((address(row), address(witness)))
        return len({p[0] for p in near}) >= 2 and len({p[1] for p in near}) >= 2

    for pair_id, pair in enumerate(method_result["pairs"][:BUDGET["pair_checks"]], 1):
        if len(pair["sides"]) != 2 or pair["attribution"] != "unresolved":
            raise ValueError("counterpart cannot assume which of the two surfaces changed")
        evaluated = [examine(side) for side in pair["sides"]]
        pairs.append({"pair_id": pair_id, "pair_score_m": pair["pair_score_m"],
                      "attribution": "unresolved", "sides": evaluated})
        for side_number, result in enumerate(evaluated, 1):
            if not result["passed"]:
                continue
            start = result["center_witness"]
            witnesses = [start] + [w for w in result["witnesses"] if address(w) != address(start)]
            original = [i for i, row in enumerate(baseline_rows, 1) if same_source_patch(witnesses, row)]
            selected.append({"basis": "three_dimensional_counterpart", "key": ["counterpart", pair_id, side_number],
                             "original_public_slots": original[:1],
                             "proposal": {"pair_id": pair_id, "side": side_number,
                                          "attribution": "unresolved", "artistic_defect_confirmed": False,
                                          "center": start, "witnesses": witnesses,
                                          "same_surface_other_views": [], "kind": "review_surface_difference",
                                          "pair_score_m": pair["pair_score_m"]},
                             "center_witness": start, "witnesses": witnesses, "cross_view_witnesses": []})
        if selected or exhausted:
            break
    for number, row in enumerate(baseline_rows, 1):
        if not any(number in b["original_public_slots"] for b in selected):
            selected.append({**row, "basis": "e5bae5b6", "original_public_slots": [number]})
    first_packet = [{**row, "ordinal": n} for n, row in enumerate(selected[:BUDGET["first_packet"]], 1)]
    opens = []
    actual_open_casts = 0
    for item in first_packet[:BUDGET["open_in_order"]]:
        recovered = None
        point = item.get("center_witness")
        if point is None:
            original = baseline["simulated_opens"]
            if len(original) >= item["original_public_slots"][0]:
                point = original[item["original_public_slots"][0] - 1]["point"]
            if point is None:
                seeds = item["proposal"]["witnesses"] + item["proposal"]["same_surface_other_views"]
                point = next((p for p in seeds if is_subject(p, source)), None)
        if point is not None:
            actual_open_casts += 1
            got = optical.probe(*address(point), fresh=True)
            if is_subject(got, source) and got["triangle"] == point["triangle"] and np.linalg.norm(
                np.asarray(got["xyz_world"]) - point["xyz_world"]
            ) <= BUDGET["same_material_point_tolerance_m"]:
                recovered = got
        opens.append({"ordinal": item["ordinal"], "key": item["key"], "basis": item["basis"],
                      "kind": "same_registered_sweep_ray_no_new_photo",
                      "status": "observed" if recovered is not None else "unknown", "point": recovered,
                      "view": optical.views[recovered["yaw"]].public() if recovered is not None else None})
    if any(row["basis"] == "three_dimensional_counterpart" for row in first_packet):
        reason = "visible_counterpart_suggestion"
    elif exhausted:
        reason = "counterpart_ray_budget_fallback"
    elif pairs:
        reason = "no_counterpart_with_full_scene_center_and_three_addresses"
    else:
        reason = method_result["stop_reason"]
    return {"public": first_packet, "simulated_opens": opens, "original_public": baseline_rows,
            "pair_checks": pairs, "stop_reason": reason, "grounding_work": {
                "new_first_layer_reads": len(cache), "simulated_open_reads": actual_open_casts,
                "ray_address_limit_reached": exhausted,
                "first_layer_status_counts": dict(Counter(hit["status"] for hit in cache.values())),
                "scene_subject_vertices": len(world), "scene_subject_triangles": len(faces),
                "actual_optical_scene_work": optical.work()}}
