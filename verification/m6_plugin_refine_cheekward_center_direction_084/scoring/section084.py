"""Independently measure center and far-end displacement on the sealed material surface."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

import numpy as np


HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1] / "m6_plugin_refine_selected_point_reinspection_083/scoring"))
from trial_images083 import pin,read,save,wire
from score079 import ScreenMesh,Source,Study


ROOT=Path("D:/HumanEye/runs/M6-PLUGIN-REFINE-CHEEKWARD-CENTER-DIRECTION-084")
CONTRACT="dd6af947f08af7b77cea5eee121c9e995dee46f2"
FROZEN="verification/m6_cheekward_center_direction_084"
PREFLIGHT_SHA="f3a1bc071859924ec798ec35ebe4a4d6f4e38534142e27c6e9779e4fa3d35bfe"
GAP=3.5
NATIVE_RAY_TOL_MM=.002
REPEAT_MM=.021


def frozen(name):
    raw=subprocess.check_output(["git","show",f"{CONTRACT}:{FROZEN}/{name}"],cwd=HERE.parents[2])
    if name=="PREFLIGHT.json" and sha256(raw).hexdigest()!=PREFLIGHT_SHA:
        raise ValueError("Frozen plan changed")
    return json.loads(raw)


def coherent(current,old,repeat=REPEAT_MM):
    if (len(current)!=8 or len(old)!=8 or not all(x is not None and np.isfinite(x) for x in [*current,*old])):
        return {"known":False,"reason":"missing_one_or_more_required_stations"}
    cur=np.asarray(current,dtype=float)
    ref=np.asarray(old,dtype=float)
    delta=ref-cur
    slope_current=(cur[-1]-cur[0])/GAP
    slope_history=(ref[-1]-ref[0])/GAP
    relative=(slope_current-slope_history)*GAP
    if abs(delta[0]-delta[-1]-relative)>3e-12:
        raise ArithmeticError("Center displacement does not equal far displacement plus relative slope")
    if abs(delta[0])<=repeat:
        decision="center_within_repeatability"
    elif delta[0]<-repeat:
        decision="center_history_is_inward_not_outward"
    elif np.max(np.abs(delta-delta[0]))<=repeat and abs(delta[-1])>repeat:
        decision="near_uniform_difference_no_identified_local_relief"
    elif relative<-repeat and delta[0]>repeat:
        decision="center_and_fixed_endpoint_slope_directions_conflict"
    elif abs(delta[-1])>repeat:
        decision="far_recovery_not_supported_by_center_only_assessment"
    elif relative<=repeat:
        decision="relative_center_effect_within_repeatability"
    else:
        decision="center_outward_supported_subject_to_scope_and_whole_stroke_checks"
    return {"known":True,"current_slope_mm_per_mm":float(slope_current),"historical_slope_mm_per_mm":float(slope_history),
            "current_outward_heights_mm":cur.tolist(),"historical_outward_heights_mm":ref.tolist(),
            "historical_minus_current_each_station_mm":delta.tolist(),"center_to_historical_mm":float(delta[0]),
            "far_to_historical_mm":float(delta[-1]),"relative_center_if_far_held_mm":float(relative),"repeatability_mm":repeat,
            "resulting_signed_shape_evidence":decision,"solver_authorization":False}


class PairedSection:
    def __init__(self,controlled=None):
        self.study=Study("artec",tolerance=NATIVE_RAY_TOL_MM)
        if not self.study.common or self.study.repeat!=REPEAT_MM:
            raise ValueError("The old Artec registration is no longer geometrically comparable")
        self.current=self.study.source["current"]
        self.historical=self.study.source["historical"]
        self.control=None
        if controlled:
            fixture=read(controlled / "FIXTURE.json")
            gallery=read(wire.checked(fixture["gallery"]))["cases"]["artec"]["sources"]
            rendered=read(wire.checked(fixture["authored"]))
            process=fixture["process"]
            owner=rendered["current"]
            if not (process["exit_code"]==0 and process["completed"] and process["native_read"] and process["pid"]==rendered["pid"] and
                    rendered["unchanged_historical_source"] and owner["render_native_digest_unchanged"] and
                    gallery["current"]["native"]==owner["native"] and gallery["current"]["source"]==owner["source"] and
                    gallery["historical"]["native"]==self.historical.data["native"] and gallery["historical"]["source"]==self.historical.data["source"]):
                raise ValueError("The actual controlled Blender archive did not declare a coherent reaped source")
            comparison=Source("current",gallery["current"])
            if not (comparison.data["frame"]==self.historical.data["frame"] and comparison.unit_mm==self.historical.unit_mm and
                    comparison.data["object_name"]==self.historical.data["object_name"] and
                    np.array_equal(comparison.triangles,self.historical.triangles) and np.array_equal(comparison.loops,self.historical.loops) and
                    np.array_equal(comparison.polygons,self.historical.polygons) and np.array_equal(comparison.slots,self.historical.slots)):
                raise ValueError("Controlled Blender geometry does not have the sealed material basis")
            self.current=comparison
            self.study.source["current"]=comparison
            moved=np.any(comparison.world!=self.historical.world,axis=1)
            self.control={"blender_fixture":pin(controlled / "FIXTURE.json"),"render_receipt":fixture["authored"],"current_source":owner["source"],
                          "current_native":owner["native"],"editor_independent_actual_moved_vertices":int(np.count_nonzero(moved)),
                          "compared_to_archived_old":self.historical.data["native"],"cold_control_declared_matches":owner["same_native_coordinates_and_faces"]}
        self.axis=self.study.direction
        self.faces=self.current.triangles

    def station(self,frozen_surface,rays,xy):
        hit,why=rays["front"].front_face(xy)
        if not hit:
            return {"known":False,"attempted_xy":xy.tolist(),"reason":why}
        row,weights,point=hit
        body={"known":False,"attempted_xy":xy.tolist(),"triangle":row,"polygon":int(frozen_surface.polygons[row]),
              "material_slot":int(frozen_surface.slots[row]),"ordered_vertices":self.faces[row].tolist(),
              "ordered_corner_loops":frozen_surface.loops[row].tolist(),"weights":weights.tolist(),"world_m":point.tolist()}
        if body["material_slot"] not in frozen_surface.allowed:
            return {**body,"reason":"first_surface_not_registered_skin"}
        oblique=rays["oblique"]
        second_xy=oblique.camera.project(point)
        other,why=oblique.front_face(second_xy)
        body["oblique_xy"]=second_xy.tolist()
        if not other:
            return {**body,"reason":why}
        second_row,_,world=other
        gap=float(np.linalg.norm(world-point)*frozen_surface.unit_mm)
        body.update(oblique_triangle=second_row,other_view_world_m=world.tolist(),oblique_reidentification_error_mm=gap)
        if row!=second_row or gap>NATIVE_RAY_TOL_MM:
            return {**body,"reason":"oblique_did_not_reconfirm_the_same_native_material_point"}
        return {**body,"known":True,"outward_height_mm":float(point@self.axis*frozen_surface.unit_mm)}

    def measure(self,current_xy,old_xy,feature,*,override_world_m=None,override_source=None):
        if feature=="cheekward_slope":
            offsets=np.stack([np.zeros(8),np.arange(8)*.5],axis=1)
        elif feature=="horizontal_relief":
            offsets=np.stack([np.arange(-7,8)*.5,np.zeros(15)],axis=1)
        else:
            raise ValueError("Requested section feature is not frozen")
        first=override_source or self.current
        images={role:first.screen(role) if override_world_m is None else ScreenMesh(override_world_m,self.faces,first.data["views"][role])
                for role in ("front","oblique")}
        old={role:self.historical.screen(role) for role in ("front","oblique")}
        tracks=[]
        pairs=[]
        for step_mm in offsets:
            now=self.station(first,images,np.asarray(current_xy)+step_mm/(images["front"].camera.pixel_pitch*first.unit_mm))
            then=self.station(self.historical,old,np.asarray(old_xy)+step_mm/(old["front"].camera.pixel_pitch*self.historical.unit_mm))
            slot={"step_in_front_raster_mm":step_mm.tolist(),"current_material_point":now,"historical_material_point":then}
            if not now["known"] or not then["known"]:
                pairs.append({**slot,"same_material":False,"why":"one_of_the_source_stations_is_unknown"})
                continue
            if not all(now[field]==then[field] for field in ("triangle","polygon","ordered_vertices","ordered_corner_loops","material_slot")):
                pairs.append({**slot,"same_material":False,"why":"native_order_or_first_surface_not_the_same"})
                continue
            known=np.asarray(then["ordered_vertices"])
            discrepancy=float(np.linalg.norm((np.asarray(now["weights"])-then["weights"]) @ self.historical.world[known])
                              *self.historical.unit_mm)
            valid=discrepancy<=NATIVE_RAY_TOL_MM
            pairs.append({**slot,"same_material":valid,"material_position_residual_mm":discrepancy,
                          "historical_minus_current_outward_mm":then["outward_height_mm"]-now["outward_height_mm"] if valid else None})
        for role in ("current_material_point","historical_material_point"):
            tracks.append([row[role].get("outward_height_mm") if row["same_material"] else None for row in pairs])
        a,b=tracks
        payload={"feature":feature,"target_pixel":current_xy,"historic_pixel":old_xy,"stations_per_surface":len(pairs),"paired_stations":sum(
                  row["same_material"] for row in pairs),"paired_native":pairs}
        if feature=="cheekward_slope":
            payload["decomposition"]=coherent(a,b)
        elif None not in [*a,*b]:
            payload["current_minus_historical_horizontal_relief_mm"]=(a[0]+a[-1]-b[0]-b[-1])/2.-a[7]+b[7]
        return payload

    def far_only(self):
        history_camera={role:self.historical.screen(role) for role in ("front","oblique")}
        origin=np.array([1002.5,570.])
        endpoint=origin+np.array([0.,GAP/(history_camera["front"].camera.pixel_pitch*self.historical.unit_mm)])
        far=self.station(self.historical,history_camera,endpoint)
        center=self.station(self.historical,history_camera,origin)
        if not far["known"] or not center["known"]:
            raise ValueError("Frozen far-only numerical control was built outside the visible skin")
        world=self.historical.world.astype(np.float64)
        radius_mm=1.5
        weights=(np.maximum(0.,1.-(np.linalg.norm(world-far["world_m"],axis=1)*self.historical.unit_mm/radius_mm)**2))**2
        variant=world-weights[:,None]*self.axis*.25/self.historical.unit_mm
        if not np.array_equal(variant[center["ordered_vertices"]],world[center["ordered_vertices"]]):
            raise ValueError("Independent far-only numerical control touches center geometry")
        return self.measure(origin.tolist(),origin.tolist(),"cheekward_slope",override_world_m=variant,override_source=self.historical),variant,weights

    def read_selected_draft(self,section,world_mm,triangles):
        if not np.array_equal(self.faces,triangles) or np.asarray(world_mm).shape!=self.current.world.shape:
            raise ValueError("Actual trial native topology does not match the section's original frames")
        result=[]
        world=np.asarray(world_mm)/self.current.unit_mm
        cameras={role:ScreenMesh(world,self.faces,self.current.data["views"][role]) for role in ("front","oblique")}
        for row in section["paired_native"]:
            old=row["historical_material_point"]
            now=row["current_material_point"]
            observed={"step_in_front_raster_mm":row["step_in_front_raster_mm"],"same_current_and_historic_material_point":row["same_material"]}
            if not row["same_material"]:
                result.append(observed)
                continue
            trial=np.asarray(now["weights"]) @ world[now["ordered_vertices"]]
            checks={}
            for view,camera in cameras.items():
                pixel=camera.camera.project(trial)
                hit,reason=camera.front_face(pixel)
                checks[view]={"pixel":pixel.tolist(),"actual_first_hit_triangle":hit[0] if hit else None,
                              "actual_first_hit_difference_mm":float(np.linalg.norm(hit[2]-trial)*self.current.unit_mm) if hit else None,
                              "known_same_material_point":bool(hit and hit[0]==now["triangle"] and
                                   np.linalg.norm(hit[2]-trial)*self.current.unit_mm<=NATIVE_RAY_TOL_MM),"reason":reason}
            visible=all(item["known_same_material_point"] for item in checks.values())
            before=row["historical_minus_current_outward_mm"]
            error=float((np.asarray(old["world_m"])-trial)@self.axis*self.current.unit_mm)
            result.append({**observed,"triangle":now["triangle"],"world_stroke_m":trial.tolist(),
                           "dual_view_rays":checks,"native_actual_stroke_mm":float((trial-np.asarray(now["world_m"]))@self.axis*self.current.unit_mm),
                           "initial_historical_minus_current_mm":before,"remaining_historical_minus_trial_mm":error if visible else None,
                           "absolute_history_error_improvement_mm":abs(before)-abs(error) if visible else None})
        known=[item["absolute_history_error_improvement_mm"] for item in result if item.get("absolute_history_error_improvement_mm") is not None]
        return {"stations_in_both_views_after_actual_trial":len(known),"total":len(result),"station_native_readback":result,
                "strictly_improved_stations":sum(value>REPEAT_MM for value in known),"strictly_worsened_stations":sum(value<-REPEAT_MM for value in known),
                "remaining_station_magnitude_repeat_mm":REPEAT_MM}


def numeric_controls():
    base=np.linspace(0.,.5,8)
    target={"just_inside_repetition":[.020999999,*[0.]*7],"exact_repetition":[.021,*[0.]*7],"just_outside_repetition":[.021000001,*[0.]*7],
            "only_far_lower":[*[0.]*7,.196932],"center_lower":[.907712,*[0.]*7],"center_higher":[-.250,*[0.]*7],
            "common_translation":[.177]*8,"same_shape":[0.]*8,"moving_far_conflict":[.154645,*[.55]*6,.206380]}
    result={label:coherent(base,(base+delta).tolist()) for label,delta in target.items()}
    missing=base.tolist()
    missing[-1]=None
    result["missing_far"]=coherent(base,missing)
    return result


def independent_preflight():
    plan=frozen("PREFLIGHT.json")
    study=PairedSection()
    measures={}
    for label,feature in (("prior_A_cheekward","cheekward_slope"),("moving_far_control","cheekward_slope"),
                          ("prior_B_horizontal","horizontal_relief")):
        case=plan[label]
        volume=study.measure(case["current_pixel"],case["historical_pixel"],feature)
        expected=case["historical_minus_current_outward_mm"]
        independently=[row.get("historical_minus_current_outward_mm") for row in volume["paired_native"]]
        if (any(value is None for value in independently) or not np.allclose(independently,expected,rtol=0,atol=1e-6) or
                [row["current_material_point"]["triangle"] for row in volume["paired_native"]]!=case["paired_native_faces"]):
            raise ValueError(f"Frozen numerical preflight does not replay: {label}")
        volume["max_difference_to_frozen_height_mm"]=float(np.max(np.abs(np.asarray(independently)-expected)))
        measures[label]=volume
    far,fixture,weights=study.far_only()
    expected=plan["normal_center_only_far_damaged"]
    identity=sha256(fixture.astype("<f8").tobytes()).hexdigest()
    if (not np.allclose(far["decomposition"]["historical_minus_current_each_station_mm"],expected["historical_minus_current_outward_mm"],atol=1e-6,rtol=0)
         or int(np.count_nonzero(weights))!=expected["changed_vertices_in_fixture"]):
        raise ValueError("Far-only profile differs from frozen control")
    far_end=measures["prior_A_cheekward"]["paired_native"][-1]["current_material_point"]["ordered_vertices"]
    return {"source_npz":[pin(study.current.native),pin(study.historical.native)],"repeat_mm":REPEAT_MM,
            "source_matches_all_faces_loops_slots_and_pose":study.study.common,"frozen_planning_data_sha256":PREFLIGHT_SHA,
            "geometry_replayed":measures,"same_original_corner_coordinates_at_fixed_far":bool(np.array_equal(study.current.world[far_end],study.historical.world[far_end])),
            "far_only_numerical_fixture":{"native_world_f64le_sha256":identity,"different_float_order_from_planning":identity!=expected["current_world_f64le_sha256"],
                                          "moved_vertices":int(np.count_nonzero(weights)),"control":far},
            "numeric_examples_not_ordinary":numeric_controls()}


def authored_controls():
    results={}
    for name in ("normal","far_only","common","higher"):
        study=PairedSection(ROOT/"controlled"/name)
        fixture=study.control
        profile=study.measure([1002.5,570.],[1002.5,570.],"cheekward_slope")
        index=profile["paired_native"][0]["current_material_point"]["ordered_vertices"]
        fixture["center_native_corners_equal_before_control"]=bool(np.array_equal(study.current.world[index],study.historical.world[index]))
        results[name]={"archive":fixture,"independent_actual_geometry":profile}
    return results


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    kind=cli.add_mutually_exclusive_group(required=True)
    kind.add_argument("--calibration-out",type=Path)
    kind.add_argument("--authored-controls-out",type=Path)
    args=cli.parse_args()
    if args.calibration_out:
        save(args.calibration_out,independent_preflight())
    else:
        save(args.authored_controls_out,authored_controls())
