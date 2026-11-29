"""Independent native/contour qualification for reopened 011 output copies."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from time import perf_counter_ns

import numpy as np

from fixture_prepare import pin, read, save
from fixture_contact_baseline import key_of
from fixture_truth import overlap_check, rgba, rows_for

STATUSES = {"no_change":"retain", "retain":"retain", "unchanged":"retain",
            "local_deviation":"repair", "repair":"repair", "change":"repair",
            "unknown":"unresolved", "unresolved":"unresolved", "occluded":"unresolved"}
TOPOLOGY = ("triangles","polygon_ids","edges","loops","polys")


def checked(path_ref):
    path = Path(path_ref["path"])
    if pin(path) != path_ref:
        raise ValueError("A frozen scoring resource changed")
    return path


def classify(decision):
    return STATUSES.get(decision)


def float_array(array, width):
    values = np.asarray(array, dtype=float)
    if values.shape != (width,) or not np.isfinite(values).all():
        raise ValueError("malformed numerical row")
    return values


def evaluate_witness(witness, native, truth, permitted):
    triangle = witness.get("source_triangle")
    polygon = witness.get("source_polygon")
    try:
        if isinstance(triangle, bool) or not isinstance(triangle,int) or not 0<=triangle<len(native["triangles"]):
            raise ValueError("source triangle outside the independently reopened source")
        source_ids = native["triangles"][triangle]
        ids = witness.get("vertex_ids")
        polygon_expected = int(native["polygon_ids"][triangle])
        if ids != source_ids.tolist() or polygon != polygon_expected:
            raise ValueError("native triangle vertex or polygon mismatch")
        if not permitted[source_ids].any():
            raise ValueError("source triangle has zero editable vertices in sealed region")
        xy = float_array(witness["pixel"],2)
        xyz = float_array(witness["xyz_world"],3)
        barycentric = float_array(witness["barycentric"],3)
        if abs(barycentric.sum()-1)>2e-5 or barycentric.min() < -2e-5 or barycentric.max()>1+2e-5:
            raise ValueError("invalid barycentric coordinates")
        source = native["world"][source_ids]
        xyz_error = float(np.linalg.norm(barycentric @ source-xyz))
        if xyz_error>2e-5:
            raise ValueError("reported XYZ does not belong to the native triangle")
        camera = truth["camera"]
        world_to_clip = np.array(camera["matrix_clip"]) @ np.linalg.inv(np.array(camera["matrix_world"]))
        clip = world_to_clip @ np.r_[xyz,1.]
        u,v = clip[:2]/clip[3]
        w,h = camera["resolution"]
        projected = np.array(((u+1)*w/2., (1-v)*h/2.))
        pixel_error = float(np.linalg.norm(projected - (xy+.5)))
        if pixel_error>2:
            raise ValueError("claimed pixel and source point project to different locations")
        return {"status":"pass","pixel":xy.tolist(), "source_triangle":triangle,
            "source_polygon":polygon, "editable_vertex_hits":int(permitted[source_ids].sum()),
            "world_error_m":xyz_error,"pixel_error":pixel_error}
    except (KeyError, ValueError, TypeError) as exc:
        return {"status":"fail","source_triangle":triangle, "source_polygon":polygon, "reason":str(exc)}


def locate(focus, truth, native, permitted):
    x0,y0,x1,y1 = truth["normal_projection_bbox"]
    width,height = truth["camera"]["resolution"]
    points = np.asarray(truth["deviation_points_xy"],dtype=np.int64)
    witness = [evaluate_witness(row,native,truth,permitted) for row in focus.get("witnesses",[])]
    try:
        l,t,r,b = float_array(focus.get("window"),4)
        if not (0<=l<r<=width and 0<=t<b<=height):
            raise ValueError("window coordinates outside saved camera")
        captured = ((l<=points[:,0])&(points[:,0]<r)&(t<=points[:,1])&(points[:,1]<b))
        fraction = float(captured.mean())
        area_fraction = float((r-l)*(b-t)/((x1-x0)*(y1-y0)))
        coverage_ok = fraction>=truth["min_coverage"]
        area_ok = area_fraction<=truth["max_window_fraction"]
        good = [row for row in witness if row["status"]=="pass"]
        bound = [row for row in good if l<=row["pixel"][0]<r and t<=row["pixel"][1]<b]
        witness_ok = bool(bound) and len(good)==len(witness)
        return {"status":"pass" if coverage_ok and area_ok and witness_ok else "fail",
                "window":[l,t,r,b], "visible_deviation_points":len(points),
                "covered_deviation_points":int(captured.sum()), "coverage_fraction":fraction,
                "area_fraction_of_full_body_box":area_fraction,"correct_side_and_region":coverage_ok,
                "witnesses":witness, "witnesses_joined_within_window":len(bound),
                "all_witnesses_bound_to_native":witness_ok}
    except (ValueError, TypeError) as exc:
        return {"status":"fail","reason":str(exc), "witnesses":witness}


def canonical_key(key):
    return tuple((int(row[0]),tuple(row[1])) for row in key)


def distinguish_contacts(proof, after, healthy):
    if proof is None:
        return True, []
    if not all(proof.get(k,{}).get("scan_complete") for k in ("before","after")) or not proof.get("triangle_key_sets_match"):
        return None, []
    trusted = {canonical_key(row["key"]):row["relation"] for row in healthy["known_healthy_pairs"]
               if row["both_predominantly_cloth"]}
    added = {canonical_key(row) for row in proof["new_pairs"]}
    relations = {key_of(after["triangles"],after["polygon_ids"],row["pair"]):row["relation"]
                 for row in proof["after"]["intersections"]}
    restored = [key for key in sorted(added) if key in trusted and trusted[key]==relations.get(key)]
    return len(added)==len(restored), restored


def quality_geometry(before, after, permitted, truth, same_scene, healthy):
    if not all(k in after for k in ("local","world",*TOPOLOGY)):
        raise ValueError("Reopened native NPZ is missing coordinate/topology arrays")
    topo = all(np.array_equal(before[key],after[key]) for key in TOPOLOGY)
    if before["local"].shape!=after["local"].shape or before["world"].shape!=after["world"].shape:
        return dict(status="fail", reason="vertex denominator changed", topology=topo, preserved_scene=same_scene)
    fin = bool(np.isfinite(after["world"]).all() and np.isfinite(after["local"]).all())
    if not topo or not fin:
        return dict(status="fail", reason="topology change or nonfinite coordinates", topology=topo,
                    preserved_scene=same_scene, finite=fin)
    changed_local = (after["local"].view(np.uint32)!=before["local"].view(np.uint32)).any(axis=1)
    changed_world = (after["world"]!=before["world"]).any(axis=1)
    changed = changed_local|changed_world
    displacement = np.linalg.norm(after["world"]-before["world"],axis=1)
    peak = float(np.max(displacement))
    off = np.flatnonzero(changed & ~permitted)
    old_tri = before["world"][before["triangles"]]
    new_tri = after["world"][after["triangles"]]
    x = np.cross(old_tri[:,1]-old_tri[:,0],old_tri[:,2]-old_tri[:,0])
    y = np.cross(new_tri[:,1]-new_tri[:,0],new_tri[:,2]-new_tri[:,0])
    affected_faces = changed[before["triangles"]].any(axis=1)
    nondeg = np.linalg.norm(x,axis=1)>1e-14
    flipped = np.flatnonzero(nondeg & affected_faces & (np.einsum("ij,ij->i",x,y)<=0))
    proof = None if not changed.any() else overlap_check(before,after,np.flatnonzero(changed))
    contacts, restored = distinguish_contacts(proof,after,healthy)
    safety = not len(off) and (peak<=truth["max_edit_m"]) and not len(flipped) and same_scene
    return dict(status="pass" if safety and contacts is True else "unknown" if safety and contacts is None else "fail",
                identity_of_native_topology=topo, preserved_scene=same_scene,
                changed_vertex_ids=np.flatnonzero(changed).tolist(),
                off_domain_vertices=off.tolist(), maximum_world_move_m=peak,
                maximum_world_move_allowed_m=truth["max_edit_m"],
                affected_faces=int(affected_faces.sum()), flipped_or_collapsed_faces=flipped.tolist(),
                no_new_extra_contacts_beyond_known_healthy_cloth=contacts,
                extra_existing_healthy_cloth_contacts_restored=restored,
                strict_no_new_contacts_relative_to_damaged=(True if proof is None else proof["no_new_extra_pairs"]), contact_proof=proof)


def scene_intact(original_path, after_npz, body_name):
    before_scene, after_scene = read(original_path), read(Path(after_npz).with_suffix(".json"))
    if not after_scene["native_evaluated_exact"] or before_scene["camera"]!=after_scene["camera"] or before_scene["scene"]!=after_scene["scene"]:
        return False
    x,y = ({o["name"]:o for o in scene["objects"]} for scene in (before_scene,after_scene))
    if x.keys()!=y.keys() or body_name not in x:
        return False
    for key in x:
        if key!=body_name:
            if x[key]!=y[key]:
                return False
        elif {k:v for k,v in x[key].items() if k!="array_hashes"}!={k:v for k,v in y[key].items() if k!="array_hashes"}:
            return False
    return before_scene["images"]==after_scene["images"]


def score(truth_path, opaque_slot, before_png, after_png, after_npz, analysis_json, *, require_locator=True):
    started=perf_counter_ns()
    truth_path = Path(truth_path)
    truth = read(truth_path)
    if truth["status"]!="sealed_before_scoring":
        raise ValueError("Only a sealed independent truth file is allowed")
    slot=truth["slots"][opaque_slot]
    assessment = read(analysis_json) if not isinstance(analysis_json,dict) else analysis_json
    decision = classify(assessment.get("status",assessment.get("decision")))
    known_before=rgba(checked(slot["fixture_png"]))
    before_actual=rgba(before_png)
    x0,y0,x1,y1=truth["evaluation_clip"]
    rect = (slice(y0,y1), slice(x0,x1))
    before_equal = np.array_equal(known_before[...,3][rect],before_actual[...,3][rect])
    if slot["occlusion"] and after_npz is None and after_png is None:
        return dict(score="pass" if before_equal and decision=="unresolved" else "fail", expected="unresolved",
            reported=decision, actual_before_alpha_matches=before_equal, save_not_required_for_occlusion=True,
            wall_ns=perf_counter_ns()-started, source=pin(truth_path))
    initial = dict(np.load(checked(slot["fixture_native"])))
    allowed = np.asarray(np.load(checked(truth["domain"]))["permitted"],dtype=bool)
    final = dict(np.load(after_npz))
    same_scene = scene_intact(checked(slot["fixture_facts"]), after_npz, truth["character"])
    healthy_path = truth_path.with_name("HEALTHY_CONTACT_BASELINE.json")
    healthy = read(healthy_path)
    assert healthy["prior_truth"] == pin(truth_path)
    geometry = quality_geometry(initial, final, allowed, truth, same_scene, healthy)
    geometry["healthy_contact_baseline"] = pin(healthy_path)
    after_mask = rgba(after_png)[...,3]
    normal_geometry_ok=geometry.get("changed_vertex_ids")==[]
    after_same_alpha = np.array_equal(known_before[...,3][rect],after_mask[rect])
    if not slot["changed"]:
        passed = before_equal and decision=="retain" and normal_geometry_ok and after_same_alpha and geometry["status"]=="pass"
        return dict(score="pass" if passed else "fail", expected="retain", reported=decision,
            actual_before_alpha_matches=before_equal, after_matches_original_alpha=after_same_alpha,
            geometry=geometry, wall_ns=perf_counter_ns()-started, source=pin(truth_path))
    locator = locate(assessment.get("focus") or {}, truth, initial, allowed) if require_locator else None
    ref = rgba(checked(truth["reference"]))[...,3]
    side=truth["plotting_side_column"]
    initial_edge, ip = rows_for(before_actual[...,3], truth["evaluation_clip"])
    final_edge, fp = rows_for(after_mask, truth["evaluation_clip"])
    reference, rp = rows_for(ref, truth["evaluation_clip"])
    fr = np.asarray(truth["visible_deviation_rows"],dtype=np.int64)-y0
    initial_l1 = int(np.abs(initial_edge[fr,side]-reference[fr,side]).sum())
    final_l1 = int(np.abs(final_edge[fr,side]-reference[fr,side]).sum())
    reduction = (initial_l1-final_l1)/initial_l1 if initial_l1>0 else None
    noise_budget = len(fr)*truth["duplicate_pixel_tolerance"]
    noise_cleared = initial_l1-final_l1>noise_budget
    held_opposite = bool(np.all(np.abs(final_edge[fp,1-side]-initial_edge[ip,1-side])<=truth["duplicate_pixel_tolerance"])) \
        if np.array_equal(ip,fp) else False
    no_mask_row_loss = bool(np.array_equal(ip,fp) and np.array_equal(ip,rp))
    passed = bool(before_equal and decision=="repair" and (locator is None or locator["status"]=="pass")
        and geometry["status"]=="pass" and initial_l1==truth["initial_error_l1_px"]
        and no_mask_row_loss and held_opposite and noise_cleared
        and reduction is not None and reduction>=truth["min_reduction"])
    return dict(score="pass" if passed else "unknown" if geometry["status"]=="unknown" else "fail",
        expected="repair", reported=decision, actual_before_alpha_matches=before_equal, region_located=locator,
        geometry=geometry, score_mask_rows=len(fr), initial_contour_l1_px=initial_l1, final_contour_l1_px=final_l1,
        required_reduction_fraction=truth["min_reduction"], reduction_fraction=reduction,
        improvement_above_render_tolerance=noise_cleared, total_render_tolerance_px=noise_budget,
        opposite_contour_held=held_opposite, same_row_support=no_mask_row_loss,
        wall_ns=perf_counter_ns()-started, source=pin(truth_path))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("truth",type=Path)
    parser.add_argument("slot")
    parser.add_argument("--before",type=Path,required=True)
    parser.add_argument("--after",type=Path)
    parser.add_argument("--native",type=Path)
    parser.add_argument("--analysis",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--geometry-only",action="store_true")
    args=parser.parse_args()
    score_value=score(args.truth,args.slot,args.before,args.after,args.native,args.analysis,require_locator=not args.geometry_only)
    print(save(args.output,score_value))
