"""Exact small profile controls plus read-only replay of the frozen native scene arrays."""
from __future__ import annotations

import argparse
from hashlib import file_digest
import json
from pathlib import Path

import numpy as np

from profile_section037 import compare_profiles


ROOT = Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-LOCAL-PROFILE-037")


def grid():
    values=np.array([-5,-2,0,2,5],dtype=np.float64)/1000
    xx,yy=np.meshgrid(values,values)
    world=np.column_stack((xx.ravel(),yy.ravel(),np.zeros(xx.size)))
    triangles=[]
    for y in range(4):
        for x in range(4):
            n=y*5+x
            triangles.extend(((n,n+1,n+6),(n,n+6,n+5)))
    faces=np.asarray(triangles,dtype=np.int32)
    center=int(np.flatnonzero(np.all(world==0,axis=1))[0])
    registered=int(np.flatnonzero(faces[:,0]==center)[0])
    return world,faces,center,registered


def scene(world,faces,*,slots=None,others=None):
    return {"subject":{"world":world,"triangles":faces,
                       "material_slots":np.zeros(len(faces),np.int32) if slots is None else slots},
            "occluders":{} if others is None else others}


def sheet(xlo,xhi,ylo,yhi,z):
    return {"world":np.array([[xlo,ylo,z],[xhi,ylo,z],[xhi,yhi,z],[xlo,yhi,z]],dtype=np.float64),
            "triangles":np.asarray([[0,1,2],[0,2,3]],np.int32)}


def control_cases():
    world,faces,center,registered=grid()
    yaw={"registered_triangle":registered,"barycentric":[1.,0.,0.],
         "allowed_vertices":np.ones(len(world),bool),"protected_vertices":np.zeros(len(world),bool),
         "outward_world":[0.,0.,1.],"tangent_axes_world":([1.,0.,0.],[0.,1.,0.]),
         "radius_m":.008,"units_m":1.,"scene_identity_verified":True,
         "material_drift_limit_mm":.02,"depth_uncertainty_mm":.002,"comparison_uncertainty_mm":.008}
    flat=scene(world,faces)
    tilted=world.copy(); tilted[:,2]=.2*world[:,0]+.1*world[:,1]
    bowl=world.copy(); bowl[:,2]=.1*np.abs(world[:,0])+.05*np.abs(world[:,1])
    raised=bowl+[0.,0.,.0004]
    center_trial=bowl.copy(); center_trial[center,2]+=.0003
    endpoint_trial=bowl.copy();endpoint_trial[np.abs(world[:,0])==.002,2]+=.0001
    # This panel does not meet t=0 or either chord endpoint. It lies between
    # them on the positive horizontal section at 0.864 to 0.876 mm.
    panel=sheet(.000864,.000876,-.00001,.00001,.001)
    folded=world.copy();folded[:,2]=-bowl[:,2]
    jitter=world.copy();jitter[center,2]+=.000005
    may=yaw["allowed_vertices"].copy()
    hard=yaw["protected_vertices"].copy()
    protected_vertex=int(np.flatnonzero(np.all(world[:,:2]==[.002,0.],axis=1))[0])
    may[protected_vertex]=False
    hard[protected_vertex]=True
    slot=np.zeros(len(faces),np.int32)
    slot[np.flatnonzero(np.any(faces==protected_vertex,axis=1))]=1
    slot[registered]=0
    overlap_world=np.vstack((world,world[faces[registered]]))
    overlapping_faces=np.vstack((faces,[[len(world),len(world)+1,len(world)+2]]))
    cases={
        "plane_is_zero":(flat,flat,{}),
        "tilt_is_zero":(flat,scene(tilted,faces),{}),
        "unchanged_geometry_no_normal_shading_assumption":(scene(bowl,faces),scene(bowl,faces),{}),
        "whole_patch_lift_is_not_shape_change":(scene(bowl,faces),scene(raised,faces),{}),
        "center_raises_its_own_chord":(scene(bowl,faces),scene(center_trial,faces),{}),
        "endpoint_motion_recomputes_chord":(scene(bowl,faces),scene(endpoint_trial,faces),{}),
        "signed_center_crosses_original_chord":(scene(bowl,faces),scene(folded,faces),{}),
        "submargin_shape_change_is_uncertain":(flat,scene(jitter,faces),{}),
        "narrow_foreground_between_landmark_rays":(scene(world,faces,others={"narrow_panel":panel}),
                                                  scene(world,faces,others={"narrow_panel":panel}),{}),
        "first_skin_at_equal_depth_is_unknown":(scene(world,faces,others={"coincident_layer":sheet(
           -.001,.001,-.001,.001,0.)}),flat,{}),
        "distinct_within_depth_error_is_unknown":(scene(world,faces,others={"near_layer":sheet(
           -.001,.001,-.001,.001,-.000001)}),flat,{}),
        "same_object_duplicate_is_unknown":(scene(overlap_world,overlapping_faces),
             scene(overlap_world,overlapping_faces),{"allowed_vertices":np.ones(len(overlap_world),bool),
                                                  "protected_vertices":np.zeros(len(overlap_world),bool)}),
        "source_protection_terminates_section":(flat,flat,{"allowed_vertices":may,"protected_vertices":hard}),
        "source_material_change_along_section_is_unknown":(scene(world,faces,slots=slot),
                                                            scene(world,faces,slots=slot),{}),
        "lateral_sightline_drift_is_not_same_material":(flat,scene(world+[.0001,0,0],faces),
                                                       {"barycentric":[.20,.30,.50]}),
        "missing_first_layer_capture_has_no_depth":(flat,flat,{"scene_identity_verified":False}),
    }
    found={k:compare_profiles(a,b,**{**yaw,**extra}) for k,(a,b,extra) in cases.items()}
    def h(case): return found[case]["sections"]["horizontal_radius_div_4"]
    def near(real,wanted): return abs(real-wanted)<1e-9
    assert h("plane_is_zero")["before"]["center_sag_mm"]==0.0
    assert near(h("tilt_is_zero")["after"]["center_sag_mm"],0.)
    assert h("unchanged_geometry_no_normal_shading_assumption")["shape_change"]=="within_error"
    assert near(h("whole_patch_lift_is_not_shape_change")["center_sag_decrease_mm"],0.)
    assert near(h("whole_patch_lift_is_not_shape_change")["center_outward_motion_mm"],.4)
    assert near(h("center_raises_its_own_chord")["center_sag_decrease_mm"],.3)
    assert near(h("endpoint_motion_recomputes_chord")["center_sag_decrease_mm"],-.1)
    assert near(h("signed_center_crosses_original_chord")["before"]["center_sag_mm"],.2)
    assert near(h("signed_center_crosses_original_chord")["after"]["center_sag_mm"],-.2)
    assert h("submargin_shape_change_is_uncertain")["shape_change"]=="within_error"
    assert h("narrow_foreground_between_landmark_rays")["before"]["reason"]=="foreign_first_layer"
    assert h("first_skin_at_equal_depth_is_unknown")["before"]["reason"]=="foreign_first_layer"
    assert h("distinct_within_depth_error_is_unknown")["before"]["reason"]=="first_layer_depth_ambiguous"
    assert h("same_object_duplicate_is_unknown")["status"]=="unknown"
    assert h("source_protection_terminates_section")["status"]=="unknown"
    assert h("source_material_change_along_section_is_unknown")["status"]=="unknown"
    assert h("lateral_sightline_drift_is_not_same_material")["reason"]=="same_sightline_material_point_drift_exceeds_limit"
    assert found["missing_first_layer_capture_has_no_depth"]["status"]=="unknown"
    assert all(v["writes"]==0 and v["reference_target_depth_mm"] is None for v in found.values())
    return found


def archived():
    from native037 import load,load_snapshot

    inputs=ROOT/"independent_freeze_001/CANDIDATE_INPUTS.json"
    plan=load(inputs)
    truth_path=ROOT/"independent_capture_001/ANALYTIC_SECTIONS.json"
    truth=load(truth_path)["cases"]
    book={}
    for family in ("wind","face"):
        item=plan["cases"][family]
        source=ROOT/"independent_capture_001"/family
        reg=item["registration"]
        limits=item["limits"]
        before=load_snapshot(source/"before")
        ids=np.arange(len(before["subject"]["world"]))
        protected=np.isin(ids,list(set().union(*reg["hard_regions"].values())))
        common={"registered_triangle":reg["source_triangle"],"barycentric":reg["barycentric"],
                "allowed_vertices":np.isin(ids,reg["transition_vertices"]),"protected_vertices":protected,
                "outward_world":item["outward"],"tangent_axes_world":{"horizontal":item["right"],"vertical":item["up"]},
                "radius_m":reg["max_radius_m"],"units_m":reg["units_m"],"scene_identity_verified":True,
                "material_drift_limit_mm":limits["material_drift_limit_mm"],
                "depth_uncertainty_mm":limits["position_uncertainty_mm"],
                "comparison_uncertainty_mm":limits["comparison_uncertainty_mm"]}
        book[family]={name:compare_profiles(before,load_snapshot(source/name),**common) for name in (
            ("subtle","light") if family=="wind" else ("trial",))}
        for state,pair in book[family].items():
            for name,detail in pair["sections"].items():
                direction,divisor=name.split("_radius_div_")
                target=direction+("_quarter" if divisor=="4" else "_half")
                for endpoint,stage in (("before","before"),("after",state)):
                    row=truth[family]["stages"][stage]["profiles"][target]
                    value=detail[endpoint]
                    assert (value["status"]=="measured")== (row["status"]=="measured")
                    if value["status"]=="measured":
                        assert abs(value["center_sag_mm"]-row["distance_centre_to_own_chord_mm"])<1.e-8
                        assert abs(value["lowest_relative_height_mm"]-row["minimum_relative_height_mm"])<1.e-8
        if family=="wind":
            proof=ROOT/"ordinary_host/stock_001/midgap/REAL_FIRST_HITS.json"
            independent=load(proof)
            plane=independent["foreground_mesh"]
            assert plane["polygon"]==[0,1,2,3] and independent["same_topology_before_bind"]
            assert all(row["visible_top"]==row["expected_skin"] for row in independent["rays"] if
                       row["offset_mm"]!=.87)
            assert next(row for row in independent["rays"] if row["offset_mm"]==.87)["visible_top"]==plane["name"]
            panel={"world":np.asarray(plane["world_vertices"],dtype=float),
                   "triangles":np.asarray([[0,1,2],[0,2,3]],dtype=np.int32)}
            blocked={**before,"occluders":{**before["occluders"],plane["name"]:panel}}
            covered=compare_profiles(blocked,blocked,**common)
            for divisor in (4,2):
                line=covered["sections"][f"horizontal_radius_div_{divisor}"]
                assert line["status"]=="unknown" and line["before"]["reason"]=="foreign_first_layer"
            book["_stock_midgap"]={"result":covered,"ordinary_first_hit_source":str(proof)}
    assert all(book["wind"]["subtle"]["sections"][f"horizontal_radius_div_{i}"]["status"]=="measured" for i in (4,2))
    assert all(book["wind"]["subtle"]["sections"][f"vertical_radius_div_{i}"]["status"]=="unknown" for i in (4,2))
    assert sum(item["status"]=="measured" for item in book["face"]["trial"]["sections"].values()) >= 1
    return {"cases":book,"input_freeze":str(inputs),"independent_continuous_oracle":str(truth_path)}


if __name__=="__main__":
    parser=argparse.ArgumentParser(__doc__)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    args.out.parent.mkdir(parents=True,exist_ok=True)
    payload={"synthetic":control_cases(),"archived_native":archived(),"renders":0,"model_calls":0,"blender_starts":0}
    with args.out.open("x",encoding="utf8") as file:
        json.dump(payload,file,indent=2,allow_nan=False)
    with args.out.open("rb") as file:
        print(str(args.out),file_digest(file,"sha256").hexdigest(),f"{len(payload['synthetic'])} analytic controls")
