"""Reopen three unchanged Wind drafts and measure frozen two-eye lines, without any fitting or edits."""
from __future__ import annotations

import argparse
from collections import Counter
from itertools import combinations, product
from pathlib import Path
import sys
from time import perf_counter_ns

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1]/"m6_plugin_refine_opposite_eye_048"),
                str(HERE.parents[1]/"m6_plugin_refine_local_profile_037")]
from native037 import BLENDER, _run_blender, load, load_snapshot, receipt, write
from registration048 import Registration, ROOT as ARCHIVE, SIDES, pixel_to_yz, xyz_to_pixel
from section037 import _front, _linear, _plane_cut, _q, _sample

RUNS = ARCHIVE.parent
SOURCE = RUNS/"M6-PLUGIN-EYE-REFERENCE-GUIDED-TRANSITION-068"
RAW = RUNS/"M6-PLUGIN-HELD-OUT-SKIN-TARGET-075"/"wind"
START = perf_counter_ns()
NATIVE_WORKER = HERE.parents[1]/"m6_plugin_refine_local_profile_037"/"native037.py"
RAY_WORKER = HERE/"native_wind_rays075.py"
LINES = {"registered_horizontal": ("x", 0.), "longitudinal": ("up", 0.),
         "parallel_lid_0p5": ("x", .5), "parallel_cheek_1p0": ("x", -1.)}


def freeze():
    RAW.mkdir(parents=True, exist_ok=False)
    prior = load(SOURCE/"presentation/wind_001/WIND_COMPARISON.json")
    ordinary = load(SOURCE/"ordinary/physical_002/wind/RESULT.json")
    files = {"before": prior["input_native"]["source"], "052": prior["historic_052_native"]["source"],
             "068": ordinary["delivery"]}
    for pin in files.values():
        if receipt(pin["path"]) != pin:
            raise ValueError("Closed draft archive changed")
    plan = load(ARCHIVE/"registration/FROZEN.json")
    write(RAW/"FROZEN.json", {"cases": files, "key_and_scene_selection_from_saved_files": True,
        "landmarks": receipt(ARCHIVE/"registration/FROZEN.json"),
        "registration": receipt(ARCHIVE/"INPUTS.json"), "frame_camera": receipt(plan["provenance"]["baseline_cameras"]),
        "motion_scope_kept_and_observation_only": True, "same_side_healthy_truth": False,
        "source_ordinary_read_only_legacy": receipt(SOURCE/"presentation/wind_001/open_images/PRESENTATION.json"),
        "recipe": receipt(__file__), "lines": LINES, "span_mm": 7., "line_pitch_mm": .125,
        "patch_pitch_mm": .25, "patch_mm": [7., 3.], "area_paired_required_fraction": .8,
        "registration_support": "same 048 four eye corners, three held-out lower-rim landmarks; millimetres on both sides",
        "guard_policy": "same two native same-layer witnesses; observations beyond frozen guard or protected face are named unknown",
        "visibility": "fractional exact continuous front envelope; true oblique source witnesses at span midpoint and fixed offsets; intervals do not claim unsampled oblique",
        "uncertainties": {"depth_mm": .008, "scene_ray_mm": .002, "min_surface_gap_mm": .01,
                          "map_samples": "nominal plus same prior Cartesian 5×5 reference registration shifts"},
        "attempts_no_new_preview_no_source_write": True, "intake_wall_ns": perf_counter_ns()-START})


def capture():
    bound = load(RAW/"FROZEN.json")
    registration = load(bound["registration"]["path"])["registration"]
    answer = {}
    for stage, source in bound["cases"].items():
        destination = RAW/"native"/stage
        destination.mkdir(parents=True, exist_ok=False)
        process = _run_blender(BLENDER, {"source": source, "registration": registration, "stage": stage},
                    destination, 60, worker=NATIVE_WORKER)
        readback = load(destination/"NATIVE.json")
        if readback.get("uncaptured_surface_reasons") or receipt(source["path"]) != source:
            raise ValueError("Native surface or source identity incomplete")
        answer[stage] = {"closed": process, "native": receipt(destination/"NATIVE.json"),
                         "arrays": receipt(destination/"NATIVE.npz")}
    write(RAW/"NATIVE_READS.json", {"wall_ns":perf_counter_ns()-START,"drafts":answer})


def path_geometry(plan, label, side, center=None):
    kind, shifted_up = LINES[label]
    direction = np.array([0, 1, 0] if kind=="x" else [0, 0, 1])
    if side=="reference" and kind=="x":
        direction = -direction
    transverse = np.array([0, 0, 1] if kind=="x" else [0, 1, 0])
    base = np.r_[0.,plan.centers[side] if center is None else center]
    base[2] += shifted_up/plan.scale
    basis = np.column_stack((direction, transverse, [1,0,0]))
    constant, across, _ = map(_q, base@basis)
    half = _q(3.5/plan.scale)
    return base, basis, constant, (constant-half, constant+half, across)


def qualify(plan, scene, side, rays, projected):
    row = plan.sample(projected, side, rays)
    if row["status"] == "measured":
        return row
    first = row.get("front_first") or row.get("front")
    if row["reason"] == "first_surface_unproven_skin" and first:
        if first["owner"] != "subject":
            reason = "front_external_foreground"
        else:
            face = first["row"]
            corners = scene["subject"]["triangles"][face]
            lid = plan.reg["hard_regions"]["lower_lid"]
            opposite = plan.reg["hard_regions"]["contralateral_eye"]
            material = plan.topology["target_material" if side=="target" else "ref_material"]
            if first["material"] != material:
                reason = "front_material_or_separate_layer"
            elif np.isin(corners, lid).any():
                reason = "at_lower_lid_protection_or_boundary"
            elif side == "target" and np.isin(corners, opposite).any():
                reason = "opposite_hard_protection_target_ineligible"
            elif side == "target" and not np.isin(corners, plan.reg["transition_vertices"]).all():
                reason = "outside_original_registered_target_surface"
            else:
                reason = "outside_connected_skin_or_lower_rim_guard"
        row["binding_reason"]=reason
    else:
        row["binding_reason"]=row["reason"]
    return row


def sample_line(plan, scene, side, rays, label, positions, center=None):
    base,basis,_,_=path_geometry(plan,label,side,center)
    rows=[]
    for offset in positions:
        world=base+basis[:,0]*offset/plan.scale
        row=qualify(plan,scene,side,rays,world[1:])
        rows.append({"offset_mm":float(offset),"plane_world_yz":world[1:].tolist(),**row})
    return rows


def first_layer_spans(plan, scene, side, rays, label):
    base, basis, center, bounds = path_geometry(plan,label,side)
    cuts, unknown = [], []
    for owner, mesh in (("subject",scene["subject"]),*scene["occluders"].items()):
        segments,issues=_plane_cut(mesh["world"],mesh["triangles"],basis,bounds,owner)
        cuts.extend(segments)
        unknown.extend(issues)
    stops={bounds[0],center,bounds[1]}
    for cut in cuts:
        stops.update((max(cut[0],bounds[0]),min(cut[1],bounds[1])))
    for a,b in combinations(cuts,2):
        if (i:=_linear(a)) is None or (j:=_linear(b)) is None or i[1]==j[1]:
            continue
        shared_lo=max(bounds[0],a[0],b[0]); shared_hi=min(bounds[1],a[1],b[1])
        for clearance in (0, _q(plan.separation), -_q(plan.separation)):
            at=(j[0]-i[0]+clearance)/(i[1]-j[1])
            if shared_lo<at<shared_hi:
                stops.add(at)
    stops=sorted(stops)
    spans=[]
    for left,right in zip(stops,stops[1:]):
        t=(left+right)/2
        if float(right-left)*plan.scale < 1e-7:
            continue
        local=(float(t)*basis[:,0]+float(bounds[2])*basis[:,1])[1:]
        first,height=_front(cuts,t)
        witness=qualify(plan,scene,side,rays,local)
        out={"lo_mm":float(left-center)*plan.scale,"hi_mm":float(right-center)*plan.scale,
             "front_spans":[[owner,face] for *_,owner,face in first],"point_witness":witness}
        if first:
            out["front_limits_world"]=[(float(u)*basis[:,0]+float(bounds[2])*basis[:,1]+
                     float(_sample(first[0],u))*basis[:,2]).tolist() for u in (left,right)]
        spans.append(out)
    return {"exact_geometric_first_layer":"with_edge_events" if not unknown else "ambiguous_edge_events",
            "ambiguous":unknown,"spans":spans}


def depths(rows):
    if any(rows[i]["status"]!="measured" for i in (0,-1)):
        return np.full(len(rows),np.nan)
    y=np.array([row["front"]["depth"]*1000 if row["status"]=="measured" else np.nan for row in rows])
    return np.linspace(y[0],y[-1],len(y))-y


def listing(values):
    return [float(value) if np.isfinite(value) else None for value in values]


def difference(across, sample_step=.125):
    result=depths(across["target"])-depths(across["reference"])
    center=len(result)//2
    before,mid,after=result[center-1:center+2]
    return {"n_with_common_ends_and_native_measurement":int(np.isfinite(result).sum()),
            "n_line_total":len(result),"sag_target_minus_reference_mm":listing(result),
            "center_mm":listing([mid])[0],"slope_target_minus_reference_mm_per_mm":{
                "low_to_center":listing([(mid-before)/sample_step])[0],
                "center_to_high":listing([(after-mid)/sample_step])[0]},
            "rms_mm":float(np.sqrt(np.mean(result[np.isfinite(result)]**2))) if np.isfinite(result).any() else None}


def permitted(plan, loaded):
    original=loaded["before"]["subject"]
    hard=plan.reg["hard_regions"]
    outside=np.setdiff1d(np.arange(len(original["world"])),plan.reg["transition_vertices"])
    rows={**hard,"outside":outside}
    checks={}
    for stage, scene in loaded.items():
        target=scene["subject"]
        if any(not np.array_equal(original[name],target[name]) for name in ("triangles","polygons","material_slots","matrix")):
            raise ValueError("Readback differs in registered topology, pose transform or material assignment")
        moved=(original["world"]!=target["world"]).any(axis=1)
        checks[stage]={zone:{"vertices":len(vertices),"changed":int(moved[vertices].sum())} for zone,vertices in rows.items()}
    return checks


def score(generation):
    leaf=RAW/generation
    leaf.mkdir(exist_ok=False)
    bound=load(RAW/"FROZEN.json")
    fixed=load(RAW/"NATIVE_READS.json")
    plan=Registration(ARCHIVE)
    chosen={stage:load_snapshot(RAW/"native"/stage) for stage in bound["cases"]}
    present=permitted(plan,chosen)
    positions=np.linspace(-3.5,3.5,57)
    summary={}
    for stage,scene in chosen.items():
        tick=perf_counter_ns()
        entry=leaf/stage
        entry.mkdir()
        if any(receipt(fixed["drafts"][stage][key]["path"])!=fixed["drafts"][stage][key] for key in ("native","arrays")):
            raise ValueError("Native read receipt no longer exact")
        pairs={side:plan.ray_pair(scene,side) for side in SIDES}
        outputs={}
        native_queries=[]
        for label in LINES:
            sides={}
            for side in SIDES:
                measured=sample_line(plan,scene,side,pairs[side],label,positions)
                continuous=first_layer_spans(plan,scene,side,pairs[side],label)
                witnesses=[span["point_witness"] for span in continuous["spans"]]
                for kind, rows in (("point",measured),("span",witnesses)):
                    for index,row in enumerate(rows):
                        witness=row.get("front") or row.get("front_first")
                        if witness:
                            native_queries.append({"line":label,"side":side,"kind":kind,"index":index,
                                "front":witness,"oblique":row.get("angled"),"claimed":row["status"]})
                sides[side]={"points":measured,"continuous":continuous,
                    "point_read_reasons":dict(Counter(row.get("binding_reason", "matched_skin") for row in measured)),
                    "front_span_total_mm":sum(s["hi_mm"]-s["lo_mm"] for s in continuous["spans"]),
                    "front_midpoint_double_verified_span_sum_mm":sum(s["hi_mm"]-s["lo_mm"] for s in continuous["spans"]
                                  if s["point_witness"]["status"]=="measured"),"sag_mm":listing(depths(measured))}
            outputs[label]={**sides,"differences":difference({side:sides[side]["points"] for side in SIDES})}
        maps=plan.variants(); variants=[]
        for x,y in product(np.linspace(maps[:,0].min(),maps[:,0].max(),5),np.linspace(maps[:,1].min(),maps[:,1].max(),5)):
            variants.append({"reference_center_px":[float(x),float(y)],"by_line":{label:difference({
                "target":outputs[label]["target"]["points"][::4],
                "reference":sample_line(plan,scene,"reference",pairs["reference"],label,positions[::4],
                                         center=pixel_to_yz([x,y],plan.camera["front"]))}, .5) for label in LINES}})
        patch={side:plan.patch(side,pairs[side]) for side in SIDES}
        valid=np.isfinite(patch["target"][0])&np.isfinite(patch["reference"][0])
        patch_few={"bilaterally_read_and_own_endpoints":int(valid.sum()),"total":valid.size,
            "bilaterally_visible_without_chord_requirement":sum(a["status"]==b["status"]=="measured" for ta,rb in
              zip(patch["target"][1],patch["reference"][1],strict=True) for a,b in zip(ta,rb,strict=True)),
            "row_y_mm":plan.offsets[1].tolist(),"each_row_paired_positions":valid.sum(1).tolist(),
            "coverage_gate_pass":bool(valid.mean()>=bound["area_paired_required_fraction"])}
        write(entry/"READINGS.json", {"draft":bound["cases"][stage],"guard":present[stage],"lines":outputs,
            "patch":patch_few,"mapping_points":variants,"landmark_holdout":plan.holdout,"wall_ns":perf_counter_ns()-tick})
        write(entry/"NATIVE_RECHECK_REQUEST.json", {"source":bound["cases"][stage],"registration":plan.reg,
                "cameras":plan.camera,"queries":native_queries,"occluder_array_sources":load(RAW/"native"/stage/"NATIVE.json")["occluder_arrays"]})
        summary[stage]={"lines":{key:{"difference":row["differences"],**{side:row[side]["point_read_reasons"] for side in SIDES}}
                                    for key,row in outputs.items()},"patch":patch_few,"guard":present[stage],
                        "evidence":receipt(entry/"READINGS.json"),"phase_wall_ns":perf_counter_ns()-tick}
    write(leaf/"SUMMARY.json", {"stage":summary,"same_side_healthy_unknown":True,
             "no_preview_save_or_recommendation":True,"wall_ns":perf_counter_ns()-START})


def validate(generation):
    base=RAW/generation
    results={}
    for stage in ("before","052","068"):
        entry=base/stage
        job=load(entry/"NATIVE_RECHECK_REQUEST.json")
        check=entry/"actual_rays"
        check.mkdir()
        process=_run_blender(BLENDER,job,check,90,worker=RAY_WORKER,required_result="RAYS.json")
        data=load(check/"RAYS.json")
        results[stage]={"native":receipt(check/"RAYS.json"),"closed":process,
                        "counts":data["counts"],"maximum_error_mm":data["maximum_verified_error_mm"]}
    write(base/"RAY_RECHECK.json", {"stage":results,"wall_ns":perf_counter_ns()-START})


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action",choices=("freeze","capture","score","verify"))
    cli.add_argument("--generation",default="reading_001")
    options=cli.parse_args()
    if options.action=="freeze": freeze()
    elif options.action=="capture": capture()
    elif options.action=="score": score(options.generation)
    else: validate(options.generation)
