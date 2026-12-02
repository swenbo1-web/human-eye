"""Evaluate the frozen real geometry without supplying a healthy target to the profile."""
from pathlib import Path
from time import perf_counter_ns

import numpy as np

from native037 import load_snapshot
from profile_section037 import compare_profiles
from run037 import ROOT, FREEZE, need, pin, put, read, checked


CAPTURE=ROOT/"independent_capture_001"
INTAKE=ROOT/"independent_freeze_001/CANDIDATE_INPUTS.json"


def trusted_pair(a,b,m,n):
    scene_keys=("scene","view_layer","object","mesh","frame","units_m","registered_triangle",
                "registered_polygon","material_binding","registered_material_slot")
    native_keys=("triangles","polygons","triangle_loops","matrix","material_slots")
    return {"two_actual_states":m["status"]==n["status"]=="captured",
            "same_native_pose_and_skin_material":all(m[k]==n[k] for k in scene_keys),
            "same_native_topology":all(np.array_equal(a["subject"][k],b["subject"][k]) for k in native_keys),
            "same_companion_surfaces":set(a["occluders"])==set(b["occluders"]) and
                all(np.array_equal(a["occluders"][key][attr],b["occluders"][key][attr])
                    for key in a["occluders"] for attr in ("world","triangles","material_slots","matrix"))}


def evaluate(family, before, after, fixed, rule, *, panel=None):
    started=perf_counter_ns()
    start=CAPTURE/family/before
    end=CAPTURE/family/after
    a,b=(load_snapshot(leaf) for leaf in (start,end))
    meta={str(leaf):read(leaf/"NATIVE.json") for leaf in (start,end)}
    m,n=meta[str(start)],meta[str(end)]
    geometry=trusted_pair(a,b,m,n)
    layout=rule["axes"][family]
    need((fixed["right"],fixed["up"],fixed["outward"])==(layout["horizontal"],layout["vertical"],layout["outward"]),
         "Independently registered frame differs from prereregistered one")
    reg=fixed["registration"]
    vertices=len(a["subject"]["world"])
    allowed=np.isin(np.arange(vertices),reg["transition_vertices"])
    protected=np.isin(np.arange(vertices),[i for group in reg["hard_regions"].values() for i in group])
    before_capture={state:pin(leaf/"NATIVE.json") for state,leaf in (("before",start),("after",end))}
    if panel is not None:
        mesh=panel["foreground_mesh"]
        extra={"world":np.asarray(mesh["world_vertices"],dtype=np.float64),
               "triangles":np.asarray([[0,1,2],[0,2,3]],dtype=np.int32)}
        for scene in (a,b):
            scene["occluders"][mesh["name"]]=extra
    report=compare_profiles(a,b,registered_triangle=reg["source_triangle"],barycentric=reg["barycentric"],
            allowed_vertices=allowed,protected_vertices=protected,outward_world=layout["outward"],
            tangent_axes_world={key:layout[key] for key in ("horizontal","vertical")},
            radius_m=reg["max_radius_m"],units_m=reg["units_m"],scene_identity_verified=all(geometry.values()),
            material_drift_limit_mm=rule["maximum_material_tangent_drift_mm"],
            depth_uncertainty_mm=rule["minimum_unrelated_layer_separation_mm"],
            comparison_uncertainty_mm=2*2*rule["native_first_surface_match_mm"])
    return {"from":before,"to":after,"physics":report,"identity":geometry,"sources":before_capture,
            "scope":{"allowed":int(allowed.sum()),"protected":int(protected.sum())},
            "wall_ns":perf_counter_ns()-started}


def main():
    root=ROOT/"scoring"/"prototype_001"
    root.mkdir(exist_ok=False,parents=True)
    row=read(INTAKE)["cases"]
    rule=read(FREEZE)
    panel_file=ROOT/"ordinary_host/stock_001/midgap/REAL_FIRST_HITS.json"
    panel=read(panel_file)
    result={}
    for label,family,before,after in (("wind_subtle","wind","before","subtle"),
          ("wind_light","wind","before","light"),("face_trial","face","before","trial"),
          ("wind_physical_midgap","wind","before","subtle")):
        observed=evaluate(family,before,after,row[family],rule,panel=panel if label.endswith("midgap") else None)
        result[label]=observed
        print(label,observed["identity"],round(observed["physics"]["wall_ns"]/1e9,3),
              {key:(v["status"],v.get("center_sag_decrease_mm"),v.get("center_outward_motion_mm"),
                    v["before"].get("reason"),v["after"].get("reason"))
               for key,v in observed["physics"]["sections"].items()},flush=True)
    put(root/"RESULT.json",{"cases":result,"inputs":pin(INTAKE),"frozen_rule":pin(FREEZE),
            "physical_midgap_pin":pin(panel_file),"reference_target_used":False,"model_sessions":0,
            "ordinary_new_probe_enabled":False})


if __name__=="__main__":
    main()
