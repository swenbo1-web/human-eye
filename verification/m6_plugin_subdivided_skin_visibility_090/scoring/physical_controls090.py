"""Cross-check actual registered isolated Blender scenes and the normal edit guard."""
from argparse import ArgumentParser
import json
from pathlib import Path

import numpy as np

from rays090 import ROOT, RaySet, MATE_MM, ENUMERATION_DEPTH_MM, assert_that, checked, pin, read, save
from freeze090 import VIEWS
from trial090 import arrays, measured_gui_state, raw_engineering_calls


FIXTURE = ROOT/"gallery/c02/PAIR_INDEX.json"
SAFE_TIE_MM = .00015
EXPECTED = {"current_front","current_behind","historical_scene_front","historical_scene_behind",
            "historical_shell_front","historical_shell_behind","historical_shell_tie"}


def read_geometry(path):
    with np.load(path,allow_pickle=False) as n:
        return {name:n[name] for name in n.files}


def depth_proof(ray,point,allowed,optics):
    hits=ray.first_layers(point,optics)
    own=[row for row in hits if row["triangle"] in allowed and abs(row["offset_from_material_point_mm"])<=MATE_MM]
    other=[row for row in hits if row["triangle"] not in allowed]
    first=min(own,key=lambda row: row["offset_from_material_point_mm"])
    outsider=min(other,key=lambda row: row["offset_from_material_point_mm"],default=None)
    margin=outsider["offset_from_material_point_mm"]-first["offset_from_material_point_mm"] if outsider else None
    outcome=ray.verify(point,allowed,[0],optics)
    return {**outcome,"first_incident":first,"first_nonincident":outsider,
            "first_nonincident_minus_incident_depth_mm":margin,
            "guard_can_treat_exact_as_clear":margin is None or margin>SAFE_TIE_MM}


def physical(case,entry,built,expected):
    path=checked(entry["actual_full_fixture_truth"])
    truth=read(path)
    side=truth["relative_to"]
    reference=expected[side]
    positions=built["development_geometry_validation_only"]["positions"][side]
    actual=read_geometry(checked(truth["complete_native_arrays"]))
    original=read_geometry(checked(reference["native"]))
    n=len(original["triangles"])
    rays=RaySet(actual["world"],actual["triangles"],actual["material_slots"],1.,
                actual["polygons"],actual["object_index"])
    gallery=read(checked(entry["gallery"]))["cases"]["artec"]["sources"][side]
    object_id,=[int(owner) for owner,row in truth["native_object_name_by_id"].items() if row["name"]==gallery["object_name"]]
    start=truth["native_object_name_by_id"][str(object_id)]["vertex_offset"]
    vertex=positions["native_vertex"]
    actual_vertex=start+vertex
    allowed=set(map(int,rays.incident_on(actual_vertex)))
    point=np.asarray(truth["exact_endpoint_world"])
    original_rows=np.flatnonzero(rays.objects==object_id)[:n]
    assert_that(truth["actual_saved_reopened"] and pin(checked(truth["persisted_fixture"]))==gallery["source"] and
                np.array_equal(rays.world[actual_vertex],point) and np.array_equal(original["world"],rays.world[start:start+len(original["world"])]) and
                np.array_equal(original["triangles"],rays.faces[original_rows]-start) and
                np.array_equal(original["material_slots"],rays.material[original_rows]),
                "Foreground control modifies original skin instead of only adding independent foreground")
    extra=np.setdiff1d(np.arange(len(rays.faces)),original_rows)
    genuine_extra=not np.isin(rays.faces[extra],np.arange(start,start+len(original["world"]))).any()
    assert_that(genuine_extra and len(extra)==2 and np.all(rays.material[extra]==0) and np.all(rays.material[list(allowed)]==0),
                "Layer control is not two actually present, disconnected same-slot triangles")
    saved_views=gallery["views"]
    for name in VIEWS:
        assert_that(all(saved_views[name][key]==truth["fixed_cameras"][name][key] for key in ("world_camera","scale","full_resolution")),
                    "Control used a different ordinary camera")
    exact_by_view={name:depth_proof(rays,point,allowed,saved_views[name]) for name in VIEWS}
    witnesses=[]
    for sample in positions["same_material_interior_witnesses"]:
        surface=int(sample["expected_polygon"])
        world=np.asarray(sample["world"])
        allowed_face=set(map(int,np.flatnonzero((rays.polygons==surface)&(rays.objects==object_id))))
        assert_that(len(allowed_face)==1,"Independent native interior target is no longer one original polygon")
        witnesses.append({view:rays.verify(world,allowed_face,[0],saved_views[view]) for view in VIEWS})
    both_visible=sum(all(v["status"]=="verified_first_linked_surface" for v in row.values()) for row in witnesses)
    assert_that(both_visible==truth["actual_point_ray_control"]["both_views_clear_interior"]==10,
                "Near-vertex controls obscured a surface interior or lost pre-frozen witnesses")
    front,oblique=(exact_by_view[view] for view in VIEWS)
    physical_state=truth["physical_state"]
    if physical_state=="front":
        assert_that(front["first_nonincident_minus_incident_depth_mm"]<-ENUMERATION_DEPTH_MM and
                    not front["guard_can_treat_exact_as_clear"] and oblique["guard_can_treat_exact_as_clear"] and
                    not truth["actual_point_ray_control"]["exact_point"][0]["expected_original_first"] and
                    truth["actual_point_ray_control"]["exact_point"][1]["expected_original_first"],
                    "A first-layer foreguard scene is not an exact-vertex-only positive occlusion")
    elif physical_state=="behind":
        assert_that(all(x["guard_can_treat_exact_as_clear"] for x in exact_by_view.values()) and
                    all(x["expected_original_first"] for x in truth["actual_point_ray_control"]["exact_point"]),
                    "A behind-vertex control actually covers the skin")
    else:
        assert_that(all(not x["guard_can_treat_exact_as_clear"] and abs(x["first_nonincident_minus_incident_depth_mm"])<=SAFE_TIE_MM
                        for x in exact_by_view.values()),"A genuine disconnected at-depth ambiguity did not occur")
    return {"case":case,"source":side,"control_kind":physical_state,"shape_owner_fixture":truth["geometry"],
            "native_exact_vertex":vertex,"original_incident_triangles":sorted(allowed),
            "two_extra_native_triangles":extra.tolist(),"observation":{"raw":pin(path),"native":truth["complete_native_arrays"],
              "gallery":entry["gallery"],"actual_opened_source":truth["persisted_fixture"],"scoped_source_coverage":gallery["rendered_meshes"],
              "exact_by_role":exact_by_view,"blender_exact_and_interior":truth["actual_point_ray_control"],
              "separate_first_layer_exact_count":both_visible,"ten_two_view_interior_witnesses":witnesses}}


def ordinary(leaf,independent):
    result=read(leaf/"RESULT.json")
    calls={row["tag"]:row for row in raw_engineering_calls(leaf)}
    preparation=calls["GENUINE_MEDIUM_PREPARATION"]
    reply=preparation["body"]
    coverage=reply.get("assessment",{}).get("material_vertex_visibility") or reply.get("material_vertex_visibility")
    side=independent["source"]
    vertex=independent["native_exact_vertex"] if side=="current" else 36316
    phase={"terminal":pin(leaf/"RESULT.json"),"true_ordinary_prep":preparation["detailed_receipt"],
           "wire_preparation":preparation["wire"],"wall_ns":preparation["packet_received_ns"],
           "actual_status":reply["status"],"current_corner_for_motion":vertex,"coverage":coverage}
    assert_that(reply["writes"]==reply["moved_vertex_count"]==0 and not list((leaf/"delivery").glob("*.blend")),
                "A guard case consumed write permission or saved private geometry")
    if reply["status"]!="prepared":
        assert_that(measured_gui_state(leaf/"SOURCE_BEFORE.json")==measured_gui_state(leaf/"SOURCE_AFTER.json") and
                    "ORDINARY_MEDIUM_PREVIEW" not in calls and reply["trial_attempts_remaining"]==1,
                    "Rejected preparation managed a hidden preview or consumed an opportunity")
        if independent["shape_owner_fixture"]=="object" and side=="historical":
            assert_that(not coverage["complete_sources"] and reply["reason"]=="historical_full_visible_scene_unverified",
                        "The separate historical object was quietly excluded from full archive visibility")
        return {**phase,"verdict":"actual_preparation_refused_and_original_exact","actual_refusal":reply.get("reason"),
                "trial_attempts_remaining":reply["trial_attempts_remaining"]}
    preview=calls["ORDINARY_MEDIUM_PREVIEW"]
    if preview["body"]["status"]!="previewed":
        original,faces=arrays(leaf/"ACTUAL_NATIVE_BEFORE.npz")
        restored,again=arrays(leaf/"REFUSED_PREVIEW_RESTORED.npz")
        assert_that(np.array_equal(original,restored) and np.array_equal(faces,again) and
                    measured_gui_state(leaf/"SOURCE_BEFORE.json")==measured_gui_state(leaf/"SOURCE_AFTER.json") and
                    (independent["control_kind"]=="behind" or vertex in coverage["held_vertices"]),
                    "Missed exact blocked vertex or failed to restore the original after a refused actual attempt")
        return {**phase,"verdict":"actual_preview_refused_original_exact","preview_attempt":preview["detailed_receipt"],
                "source_unchanged":result["source_unchanged"],"native_array_recovery":pin(leaf/"REFUSED_PREVIEW_RESTORED.npz"),
                "reason":preview["body"].get("reason") or preview["body"].get("error")}
    before,faces=arrays(leaf/"ACTUAL_NATIVE_BEFORE.npz")
    active,shown_faces=arrays(leaf/"ACTUAL_NATIVE_PREVIEW.npz")
    rolled,rolled_faces=arrays(leaf/"ACTUAL_NATIVE_RESTORED.npz")
    motion=float(np.linalg.norm(active[vertex]-before[vertex]))
    assert_that(np.array_equal(faces,shown_faces) and np.array_equal(faces,rolled_faces) and np.array_equal(rolled,before) and
                calls["ACTUAL_REVERT_AND_VERIFY"]["body"]["current_state"]["exact"] and
                measured_gui_state(leaf/"SOURCE_BEFORE.json")==measured_gui_state(leaf/"SOURCE_AFTER.json"),
                "Even a safely held occluded corner did not restore the original scene")
    assert_that(motion==0. if independent["control_kind"] in {"front","tie"} else motion>0.,
                "Kept the incorrect diagnostic tip or produced no positive behind control")
    if independent["control_kind"]=="behind":
        expected,original_faces=arrays(ROOT/"engineering/s01/B_dev"/"ACTUAL_NATIVE_PREVIEW.npz")
        assert_that(np.array_equal(active[:len(expected)],expected) and np.array_equal(faces[:len(original_faces)],original_faces),
                    "Behind-layer positive did not exactly match the independently admissible clear trial")
    else:
        assert_that(vertex in coverage["held_vertices"] and coverage["vertices_with_interior_witness"]>coverage["certified_vertices"],
                    "Ordinary assessment did not distinguish the exact held tip from its genuine nearby interior witnesses")
    if len(before)>150002:
        assert_that(np.array_equal(active[150002:],before[150002:]),"One of the independent same-object display-shell vertices moved")
    return {**phase,"verdict":"actual_motion_fixed_and_reverted" if motion==0 else "actual_background_allowed_and_reverted",
            "exact_corner_motion_mm":motion,"actual_motion_vertices":int(np.count_nonzero(np.any(active!=before,axis=1))),
            "actual_preview":preview["detailed_receipt"],"actual_revert":calls["ACTUAL_REVERT_AND_VERIFY"]["detailed_receipt"],
            "own_snapshot":pin(leaf/"ACTUAL_NATIVE_PREVIEW.npz")}


def main(generation,destination):
    pair=read(FIXTURE)
    construction=read(checked(pair["construction"]))
    assert_that(set(pair["pairs"])==EXPECTED,"Frozen controlled sources changed")
    legacy=ROOT/"engineering_inputs/PAIRS.json"
    original=read(checked(read(legacy)["pairs"]["dev"]["gallery"]))["cases"]["artec"]["sources"]
    observations={case:physical(case,config,construction,original) for case,config in pair["pairs"].items()}
    if generation:
        observations={case:{**report,"ordinary_trial_or_refusal":ordinary(generation/("B_"+case),report)}
                      for case,report in observations.items()}
    save(destination,{"registered_exact_two_view_fixture_index":pin(FIXTURE),"physical_source_cases":observations,
                      "ordinary_results_joined":bool(generation),"maximum_distinct_safe_guard_depth_mm":SAFE_TIE_MM,
                      "scope":"Independent numerical enumeration of the physically saved and re-opened 090 control scenes"})
    print(json.dumps(pin(destination)))


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("--generation",type=Path)
    cli.add_argument("--out",type=Path,required=True)
    args=cli.parse_args()
    main(args.generation,args.out)
