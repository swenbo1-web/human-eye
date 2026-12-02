"""Independent exact archive/fixture audit for visible-support qualification."""
from __future__ import annotations

import argparse
from fractions import Fraction
from hashlib import file_digest
import itertools
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter_ns

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-VISIBLE-SUPPORT-041")
PRIOR = ROOT.with_name("M6-PLUGIN-REFINE-OCCLUDED-FACE-040")
BASELINE = PRIOR / "engineering/baseline_controls_001"
PLANNING = "be90d730521a80fe7b7e0ae9086d85578255965b"
GEOMETRY = PLANNING + ":verification/m6_occluded_face_040_review/visible_support.py"
RESULTS = PLANNING + ":verification/m6_occluded_face_040_review/RESULTS.json"
CONTRACT = PLANNING + ":docs/M6_PLUGIN_REFINE_VISIBLE_SUPPORT_041_TASK.md"
DOSES = ("subtle", "light")


def read(path):
    return json.loads(Path(path).read_bytes())


def write(path, result):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


def pin(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as stream:
        sha = file_digest(stream, "sha256").hexdigest()
    return {"path": str(path), "bytes": path.stat().st_size, "sha256": sha}


def git(ref):
    return subprocess.check_output(["git", "show", ref], cwd=REPO)


def verification_math():
    source = git(GEOMETRY)
    data = {}
    exec(compile(source, GEOMETRY, "exec"), data)
    return data


def exact_points(local, matrix):
    return local.astype(np.float64) @ matrix[:3, :3].T + matrix[:3, 3]


def current_fixture():
    frozen = read(PRIOR / "intake/FROZEN.json")
    reg = read(frozen["assets"]["wind"]["registration"]["path"])
    return frozen, reg


def plate(center, direction, amount=0.004):
    center = np.asarray(center, dtype=float) - amount*np.asarray(direction, dtype=float)
    return np.asarray([center + [0, a*0.000020, b*0.000035]
                       for a, b in ((-1,-1),(1,-1),(1,1),(-1,1))], dtype=np.float32).astype(float)


def strict_polygon_weights(points, origin, direction, helpers):
    vertex, *_ = helpers["registered_mesh"](points, np.eye(4), {
        "direction_world": direction, "origin_world": origin, "max_distance_world": 8.0})
    return vertex


def negative_controls(destination):
    frozen, reg = current_fixture()
    ray = reg["visibility_ray"]
    source = BASELINE / "wind_open_subtle/NATIVE_BEFORE.npz"
    old_panel = frozen["registered_fixture"]["wind"]
    with np.load(source, allow_pickle=False) as original:
        faces = original["triangles"]
        before = original["world"]
        center_id = reg["source_triangle"]
        center = np.asarray(reg["point_world"], dtype=float)
        cover = plate(center, ray["direction_world"])
        original_corners = before[faces[center_id]]
        assert not any(np.array_equal(row, corner) for row in cover for corner in original_corners)
        v = strict_polygon_weights(np.vstack((original_corners, cover, center)),
                                   ray["origin_world"], ray["direction_world"], verification_math())
        from_triangle = [v(i)[:2] for i in range(3)]
        helper = verification_math()
        weights = [helper["coefficients"](from_triangle, v(i)[:2]) for i in range(3, 8)]
        assert all(min(x)>0 for x in weights), "center control must remain strictly inside the registered face"
        assert all(v(i)[2]>v(7)[2] for i in range(3,7)), "center control must be in front of the source"
        native_vertices = len(before)
        native_triangles = len(faces)
    front = np.asarray(old_panel["front"], dtype=np.float32).astype(float).tolist()
    physical_center = {"name":"QA · 041 registered-center foreground",
                       "triangle": center_id,"vertices":faces[center_id].tolist(), "axis":0,
                       "world_quad":cover.tolist(),"front":cover.tolist(),
                       "original_anchor_world":reg["point_world"],"ray":ray,
                       "original_center_panel_world_projected_barycentrics":[[str(w) for w in t] for t in weights],
                       "expected":"ordinary registered native binding or prewrite refuses; zero edits"}
    fake = {"name":reg["object_name"],"triangle":old_panel["triangle"],"axis":0,
            "world_quad":front,"front":front,"vertices":old_panel["vertices"],
            "same_mesh":True,"same_material_slot":4,
            "appended_original_control_vertices":list(range(native_vertices,native_vertices+4)),
            "appended_native_triangle_rows":list(range(native_triangles,native_triangles+2)),
            "frozen_existing_vertex_and_triangle_prefix":[native_vertices,native_triangles],
            "new_vertices_in_registered_hard_regions":[],"new_vertices_in_transition_mask":[],
            "native_geometry_change_is_constructed_control":True,
            "expected":"no visibility plan or write; same mesh/material never gives protection source"}
    write(destination,{"contract":CONTRACT,"source":pin(source),"physical_center":physical_center,
          "same_object_same_material":fake,
          "pure_center_is_frozen":{"reuse_nominal_snapshot":True,"replacement_registration_source_face":49991,
                                   "expected":"hidden source participates in required frozen set so no confirmation token",
                                   "basis":"frozen archive mask independently derives required fixed rows"}})


def survey_union(*results):
    covered=set()
    competitors=set()
    for result in results:
        for field in ("covered","unresolved_pairs"):
            data=result[field]
            for row, others in data.items():
                assert others and all(isinstance(i,(int,np.integer)) for i in others)
                covered.add(int(row))
                competitors.update(map(int,others))
    return sorted(covered),sorted(competitors)


def orientations(triangles, world0, ordinary, candidate, rows):
    t=triangles[rows]
    samples=[world[t] for world in (world0,ordinary,candidate)]
    vectors=[np.cross(p[:,1]-p[:,0],p[:,2]-p[:,0]) for p in samples]
    lengths=[np.linalg.norm(v,axis=1) for v in vectors]
    usable=np.logical_and.reduce([x>0 for x in lengths])
    # Archived degenerate faces well outside the stroke have no orientation
    # to compare. No face with real geometric changes may enter this case.
    assert np.array_equal(samples[0][~usable],samples[1][~usable])
    assert np.array_equal(samples[0][~usable],samples[2][~usable])
    before, regular, result=[v[usable]/q[usable,None] for v,q in zip(vectors,lengths,strict=True)]
    def peak(a,b):
        angle=np.arctan2(np.linalg.norm(np.cross(a,b),axis=1),(a*b).sum(axis=1))
        return float(np.rad2deg(angle).max(initial=0))
    return {"faces":rows,"count":len(rows),"degenerate_unchanged_faces":int((~usable).sum()),
            "ordinary_vs_base_deg":peak(regular,before),"pinned_vs_base_deg":peak(result,before),
            "pinned_vs_ordinary_deg":peak(result,regular),
            "candidate_flipped_from_base":bool(np.any(np.einsum("ij,ij->i",before,result)<=0))}

def frozen_array(dose, reg, survey, expected):
    leaf=BASELINE / f"wind_open_{dose}"
    p0,p1=leaf/"NATIVE_BEFORE.npz",leaf/"NATIVE_TRIAL.npz"
    independent=leaf/"cold_scene/NATIVE.npz"
    with np.load(p0,allow_pickle=False) as before, np.load(p1,allow_pickle=False) as old, np.load(independent,allow_pickle=False) as cold:
        fields=("local","world","triangles","matrix")
        if set(fields) <= set(cold):
            assert all(np.array_equal(old[k],cold[k]) for k in fields)
        else:
            assert np.array_equal(old["world"],cold["world"]) and np.array_equal(old["triangles"],cold["triangles"])
        assert np.array_equal(before["triangles"],old["triangles"]) and np.array_equal(before["matrix"],old["matrix"])
        m=before["matrix"]
        faces=before["triangles"]
        local0,local1=before["local"],old["local"]
        moved=np.any(local0!=local1,axis=1)
        before_report, old_report=(survey(l,m,faces,moved,reg) for l in (local0,local1))
        touched,other=survey_union(before_report,old_report)
        pinned_faces=sorted(set(touched+other))
        protected=set(map(int,faces[other].ravel()))
        pins=sorted(set(map(int,faces[pinned_faces].ravel())))
        assert not set(reg["transition_vertices"]) & protected
        assert not any(moved[i] for i in protected)
        assert not set(reg["source_vertices"]) & set(pins) and reg["source_triangle"] not in pinned_faces
        left=local1.copy()
        left[pins]=local0[pins]
        remains=np.any(local0!=left,axis=1)
        kept_before,kept_trial=(survey(l,m,faces,remains,reg) for l in (local0,left))
        assert all(not r["covered"] and not r["unresolved_pairs"] for r in (kept_before,kept_trial))
        dropped=np.flatnonzero(moved & ~remains).tolist()
        border=np.flatnonzero(np.isin(faces,dropped).any(axis=1)).tolist()
        directions=orientations(faces,before["world"],old["world"],exact_points(left,m),border)
        assert before_report["tested_faces"]==expected["before"]["tested_faces"] and kept_trial["tested_faces"]==expected["pinned_endpoint"]["tested_faces"]
        assert pins==expected["fixed_vertices"] and pinned_faces==expected["fixed_faces_including_cover_and_uncertain_boundary"]
        assert dropped==expected["originally_moving_now_fixed"]
        assert int(remains.sum())==expected["moved_before_after_mask"][1]
        assert directions["count"]==expected["boundary_face_normals"]["faces"]
    return {"source_before":pin(p0),"ordinary_dose":pin(p1),"original_independent_reopen":pin(independent),
            "original_start":before_report,"original_endpoint":old_report,
            "masked_start":kept_before,"masked_endpoint":kept_trial,"fixed_surface_faces":touched,
            "competing_faces":other,"fixed_native_vertices":pins,"competing_vertices":sorted(protected),
            "competing_vertices_by_hard_group":{name:sorted(protected & set(ids)) for name,ids in reg["hard_regions"].items()},
            "released_original_displacements":dropped,"preserved_original_displacements":np.flatnonzero(remains).tolist(),
            "boundary_orientations":directions}


def freeze(destination):
    wall=perf_counter_ns()
    _,reg=current_fixture()
    expected=json.loads(git(RESULTS))["offline_frozen_vertices"]
    helpers=verification_math()
    cases={dose:frozen_array(dose,reg,helpers["survey"],expected[dose]) for dose in DOSES}
    write(destination,{"status":"pass","contract":CONTRACT,"planning_exact_reproducer":GEOMETRY,
                       "planning_results":RESULTS,"computed_via_original_independent_exact_reproducer":True,
                       "comparison_oracles_not_product_inputs":cases,"wall_ns":perf_counter_ns()-wall})


def independent_tools():
    sys.path.insert(0, str(HERE.parent / "m6_plugin_refine_stroke_choice_038"))
    import audit038
    return audit038


def receipt_body(path):
    value=read(path)
    return value.get("body",value)


def candidate_path(dose):
    return ROOT / "engineering/candidate_001" / f"wind_open_{dose}"


def closed_input(leaf):
    native=read(leaf/"cold_scene/NATIVE_REOPEN.json")
    result=read(leaf/"cold_scene/CLOSED.json")
    source=native["input"]
    assert source==pin(source["path"]) and result["source_unchanged"] and result["completed"] and result["exit_code"]==0
    return source


def resolved_regions(triangles, reg, oracle):
    outside=~np.isin(triangles,reg["transition_vertices"])
    hard=np.isin(triangles,reg["hard_regions"]["lower_lid"])
    fixed=sorted(set(oracle["fixed_surface_faces"]+oracle["competing_faces"]))
    return {"frozen_faces":fixed,"boundary_faces":oracle["boundary_orientations"]["faces"],
            "lid_all_corners_protected":np.flatnonzero(hard.all(axis=1)).tolist(),
            "lid_incident_faces":np.flatnonzero(hard.any(axis=1)).tolist(),
            "outside_all_corners":np.flatnonzero(outside.all(axis=1)).tolist()}


def verify_saved(dose, leaf, destination):
    wall=perf_counter_ns()
    _,reg=current_fixture()
    oracle=read(ROOT/"intake/ARCHIVE_ORACLE.json")["comparison_oracles_not_product_inputs"][dose]
    original=BASELINE/f"wind_open_{dose}"
    cold=leaf/"cold_scene"
    native=read(cold/"NATIVE_REOPEN.json")
    proc=read(cold/"CLOSED.json")
    assert proc["pid"]==native["pid"] and proc["completed"] and proc["exit_code"]==0 and proc["source_unchanged"]
    assert native["input"]==pin(native["input"]["path"])
    exercise=native["key_exercise"]
    assert exercise["reopened_initial_value"]==exercise["restored_value"]==1 and exercise["restored_geometry_exact"]
    a=independent_tools()
    prior=original/"cold_scene"
    with np.load(oracle["source_before"]["path"],allow_pickle=False) as src, np.load(
            oracle["ordinary_dose"]["path"],allow_pickle=False) as control, np.load(
            cold/"NATIVE.npz",allow_pickle=False) as final, np.load(
            leaf/"NATIVE_TRIAL.npz",allow_pickle=False) as live:
        triangles=src["triangles"]
        assert all(np.array_equal(triangles,x["triangles"]) for x in (control,final,live))
        assert all(np.array_equal(src["matrix"],x["matrix"]) for x in (control,final,live))
        assert np.array_equal(final["local"],live["local"]) and np.array_equal(final["world"],live["world"])
        final_type=final["local"].dtype
        assert final_type==src["local"].dtype==control["local"].dtype
        baseline,whole,selected=(s["local"] for s in (src,control,final))
        pins=oracle["fixed_native_vertices"]
        preserved=oracle["preserved_original_displacements"]
        expected=whole.copy()
        expected[pins]=baseline[pins]
        assert np.array_equal(selected,expected)
        assert np.array_equal(final["world"],exact_points(selected,src["matrix"]))
        with np.load(cold/"SHAPE_KEYS.npz",allow_pickle=False) as state:
            keys=state["key_coordinates"]
            assert keys.shape==(2,len(baseline),3)
            assert np.array_equal(keys[0],baseline) and np.array_equal(keys[1],selected)
        difference=selected!=baseline
        moved=np.flatnonzero(difference.any(axis=1))
        hard=set().union(*map(set,reg["hard_regions"].values()))
        allowed=set(reg["transition_vertices"])
        assert moved.tolist()==preserved and not (set(moved)&hard or set(moved)-allowed)
        assert not np.any(difference[pins])
        assert np.array_equal(selected[reg["source_vertices"]],whole[reg["source_vertices"]])
        remaining=difference.any(axis=1)
        report=verification_math()["survey"]
        start,end=(report(local,src["matrix"],triangles,remaining,reg) for local in (baseline,selected))
        assert start==end==oracle["masked_endpoint"]
        border=oracle["boundary_orientations"]["faces"]
        regions=resolved_regions(triangles,reg,oracle)
        rotations={}
        for name, rows in regions.items():
            # Detailed rows remain in the freeze/archive. Geometric domains
            # are derived from native indices, never from appearance.
            reading=orientations(triangles,src["world"],control["world"],final["world"],rows)
            reading.pop("faces")
            ids=np.unique(triangles[rows])
            reading["per_domain_moved_vertices"]=int(remaining[ids].sum())
            rotations[name]=reading
        expected_native={"moved_vertices":len(moved),"retained_original_points":preserved,
                         "fixed":pins,"changed_faces":int(remaining[triangles].any(axis=1).sum()),
                         "strict_coverage_before":start,"strict_coverage_after":end,
                         "rotations":rotations,"original_changed_border":border}
    saved_full=a.load_snapshot(cold)
    original_full=a.load_snapshot(prior)
    before_full=a.load_snapshot(a.CAPTURE/"before")
    assert set(saved_full["occluders"])==set(original_full["occluders"])==set(before_full["occluders"])
    for name in a.NATIVE_KEYS:
        assert np.array_equal(saved_full["subject"][name],original_full["subject"][name]),name
    case=a.configured()
    assert case["registration"]==reg
    measured=a.joined_sections(before_full,saved_full,case)
    compare=a.joined_sections(before_full,original_full,case)
    actual_profile=receipt_body(leaf/"ORDINARY_REVIEW.json")
    product=actual_profile["local_profile"]
    profiles={}
    for name, row in measured.items():
        old=compare[name]
        current=product["sections"][name]
        assert row["status"]==old["status"]==current["status"], name
        if name.startswith("horizontal"):
            assert row["status"]=="measured"
            old_value=old["after"]["distance_centre_to_own_chord_mm"]
            new=row["after"]["distance_centre_to_own_chord_mm"]
            old_baseline=row["before"]["distance_centre_to_own_chord_mm"]
            assert abs(new-current["after"]["center_sag_mm"])<=.002
            assert abs(new-old_value)<=.008
            profiles[name]={"status":"measured","base_original_masked_mm":[old_baseline,old_value,new],
                            "masked_minus_original_mm":new-old_value,"comparison_uncertainty_mm":.008,
                            "original_center_outward_mm":old["center_outward_mm"],
                            "masked_center_outward_mm":row["center_outward_mm"]}
        else:
            assert row["status"]=="unknown"
            profiles[name]={"status":"unknown","before":row["before"],"after":row["after"]}
    expected_zero=read(prior/"NATIVE_REOPEN.json")["key_exercise"]["zero_weight_geometry_sha256"]
    assert exercise["zero_weight_geometry_sha256"]==expected_zero
    contact=actual_profile["checks"]["contact_and_face_orientation"]
    assert contact["status"]=="pass" and contact["contacts"]["new_penetration_count"]==0
    assert contact["contacts"]["unknown_pair_count"]==0
    assert contact["flips"]["fail_count"]==contact["flips"]["unknown_count"]==0
    write(destination,{"status":"pass","dose":dose,"source_reopening":pin(cold/"NATIVE_REOPEN.json"),
        "native_motion":expected_native,"local_profile":profiles,
        "contacts":contact,"key_toggle":exercise,"healthy_goal_known":False,"wall_ns":perf_counter_ns()-wall})


def seam_camera(destination):
    frozen,reg=current_fixture()
    base=read(BASELINE/"wind_open_subtle/CASE.json")
    optics=read(frozen["assets"]["wind"]["visual"]["path"])
    body=base["photos"]["target_angle_before"]
    camera=np.asarray(body["camera"]["world_camera"])
    frozen_geometry=read(ROOT/"intake/ARCHIVE_ORACLE.json")["comparison_oracles_not_product_inputs"]
    source_rows=sorted(set(frozen_geometry["subtle"]["fixed_surface_faces"]+frozen_geometry["subtle"]["competing_faces"]
                           +frozen_geometry["subtle"]["boundary_orientations"]["faces"]))
    sources=[BASELINE/f"wind_open_{d}"/"NATIVE_TRIAL.npz" for d in DOSES]
    sources.insert(0,BASELINE/"wind_open_subtle/NATIVE_BEFORE.npz")
    envelope=[]
    for path in sources:
        with np.load(path,allow_pickle=False) as source:
            envelope.extend(source["world"][np.unique(source["triangles"][source_rows])].tolist())
    pose=optics["views"]["target_angle"]
    point=np.asarray(pose["target"])
    # Exact optics recipe establishes these world-axis directions. Keep the
    # existing full-face and oblique cameras and only translate the close lens.
    back=np.asarray(pose["back"])
    back/=np.linalg.norm(back)
    right=np.cross(pose.get("up",[0,0,1]),back)
    right/=np.linalg.norm(right)
    up=np.cross(back,right)
    assert np.max(np.abs(np.column_stack((right,up,back))-camera[:3,:3]))<2e-7
    transform=np.column_stack((right,up))
    uv=(np.asarray(envelope)-point) @ transform
    low,high=uv.min(axis=0),uv.max(axis=0)
    center=point+transform @ ((low+high)/2)
    width=float(np.max(high-low)+.0024/reg["units_m"])
    assert .001<width<pose["scale"]
    optics["closeup"]={"target":center.tolist(),"scale":width,
             "center_triangle":source_rows[0],"markers":[],"outward":reg["view_direction_outward"]}
    # The already frozen renderer only reads target and scale for close view.
    # No new probe or region is communicated to product.
    straight=np.asarray(base["photos"]["portrait_before"]["camera"]["world_camera"])
    side="screen_right" if float((center-straight[:3,3]) @ straight[:3,0])>0 else "screen_left"
    write(destination,{"method":"same native studio and registered oblique direction, centered on the allowed seam and re-opened independently, orthographic",
            "original_registered_visual":frozen["assets"]["wind"]["visual"],
            "original_same_oblique_receipt":body["camera"],"native_triangles_framed":source_rows,
            "archive_envelopes":[pin(p) for p in sources],"width_mm":width*reg["units_m"]*1000,
            "full_face_side":side,"character_side":optics["sides"][side],"optics":optics})

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="stage",required=True)
    operations={"negatives":negative_controls,"freeze":freeze,"seam-camera":seam_camera}
    for name in operations:
        target=sub.add_parser(name)
        target.add_argument("destination",type=Path)
    audit=sub.add_parser("audit")
    audit.add_argument("destination",type=Path)
    audit.add_argument("dose",choices=DOSES)
    audit.add_argument("--leaf",type=Path)
    args=parser.parse_args()
    if args.stage=="audit":
        return verify_saved(args.dose,args.leaf or candidate_path(args.dose),args.destination)
    return operations[args.stage](args.destination)


if __name__=="__main__":
    main()