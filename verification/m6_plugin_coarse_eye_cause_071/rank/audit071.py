"""Aggregate the locked rank results and verify same-mesh light and foreground controls."""
from statistics import median
import sys

import numpy as np

from compare071 import capture_directory, source, truth
from fixtures071 import ROOT, pin, put, read


def input_layer_change(normal, light):
    a, ax = source(normal)
    b, bx = source(light)
    exact = all(np.array_equal(a[x],b[x]) for x in ("points_world_mm","triangles","loops","polygons",
                                                   "triangle_corner_normals_world","material_index"))
    return {"exact_same_native_skin_arrays":exact,"light_configuration_actually_differs":ax["lights"]!=bx["lights"],
            "baseline_light_count":len(ax["lights"]),"light_control_count":len(bx["lights"]),
            "baseline":ax["actual_asset"],"light_control":bx["actual_asset"]}


def foreground_difference():
    a, ax = source("f02")
    b, bx = source("f06")
    shape,_,_=truth("f02",a,ax)
    key = lambda row: (row["side"],tuple(row["xy"]))
    definite = {key(row):row for row in ax["samples"] if row["state"]=="skin" and shape[row["native_triangle"]].any()}
    hidden = [row for row in bx["samples"] if key(row) in definite and row["state"]=="front_other_object"]
    return {"same_native_damaged_geometry":np.array_equal(a["points_world_mm"],b["points_world_mm"]),
            "clear_front_damage_samples":len(definite),"explicitly_first_hit_foreground":len(hidden),
            "explicit_foreground_damage_mass_px2":sum(row["area_px2"] for row in hidden),
            "first_hit_control_receipt":[{"front_xy":row["xy"],"quadrature_area_px2":row["area_px2"],
                "unobscured_source_triangle":definite[key(row)]["native_triangle"],"occluded_scene_state":row["state"]}
                for row in hidden],"source":bx["actual_asset"],"foreground_objects":[obj["name"] for obj in bx["sources"]
                                                                     if obj["type"]=="MESH" and obj["name"]!=bx["object_name"]]}


def summary(out):
    raw=read(out/"SCORES.json")
    rows={}
    for key,data in raw.items():
        if "truth" not in data:
            rows[key]=data
            continue
        a,b=data["A"],data["B"]
        den=data["truth"]
        results=read(data["locked_prediction"]["path"])
        rows[key]={"role":"normal_only" if key=="f03" else data["role"],
                   "native_awarded_references":data["locked_prediction"],
                   "whole_damage_mm2":den["total_native_triangle_area_mm2"],
                   "whole_damage_triangles":den["whole_damage_triangles"],
                   "whole_geometry_or_shading_damage_area_mm2":den["whole_damage_area_by_layer_mm2"],
                   "coarse_outside_mm2_proven":den["confirmed_outside_coarse_bands_triangle_area_mm2"],
                   "not_front_confirmed_in_band_mm2":den["in_box_not_sampled_as_visible_skin_triangle_area_mm2"],
                   "front_truth_px2":den["front_sampled_skin_damage_px2"],"paired_truth_px2":den["paired_sampled_skin_damage_px2"],
                   "capture_ms":results["capture_ns"]/1e6,"prepare_ms":results["A"]["feature_wall_ns"]/1e6,
                   "prepare_peak_traced_bytes":results["shared_peak_traced_bytes"],
                   "native_process_wall_ms":read(capture_directory(key)/"PROCESS.json")["wall_ns"]/1e6}
        for arm,stats in (("A",a),("B",b)):
            r=results[arm]
            rows[key][arm]={"first_region_hit":stats["first_region_hit"],"top3_hit":stats["top3_hit"],
                          "first_anchor_hit":stats["first_anchor_hit"],"scan_candidates":[p["source_triangle"] for p in r["candidates"]],
                          "unwarranted_layer_flags":sum(sum(r["unsupported_layer_flags"]) for r in stats["ranked_regions"]),
                          "selected_skin_px2":r["area_budget"]["allocated_px2"],
                          "wrong_defect_certifications":stats["wrong_defect_certifications"],
                          "protected_edits_proposed":stats["protected_edit_proposals"],
                          "area_precision":stats["projected_area_precision"],
                          "visible_area_recall":stats["front_visible_coarse_area_recall"],
                          "whole_area_recall":stats["full_damage_native_triangle_recall"],
                          "rank_ms":r["ranking_wall_ns"]/1e6}
    complete=[r for r in rows.values() if "truth" not in r and "A" in r]
    costs={role:{"median":median(r[role] for r in complete),"max":max(r[role] for r in complete)}
           for role in ("capture_ms","prepare_ms","prepare_peak_traced_bytes","native_process_wall_ms")}
    for arm in ("A","B"):
        costs[arm+"_rank_ms"]={"median":median(r[arm]["rank_ms"] for r in complete),
                              "max":max(r[arm]["rank_ms"] for r in complete)}
    decisions={"independent_face_test_replays":6,"independent_positive_conditions_without_opaque_foreground":["f02","f03","f04"],
               "positives_same_production_held":["t02"],"value_gate":"fail: no added held-out true damaged location or causal discrimination",
               "controls":{"same_native_mesh_light":[input_layer_change(a,b) for a,b in
                             (("d01","d05"),("d06","d08"),("f01","f05"))],"foreground":foreground_difference()},
               "results":rows,"costs":costs,"assessment":"keep rule as read-only inspection lead; physical cause explicitly unresolved"}
    print(put(out/"AUDIT.json",decisions))


if __name__=="__main__":
    summary(ROOT/sys.argv[1])
