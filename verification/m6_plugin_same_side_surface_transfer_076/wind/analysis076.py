"""Compare historical first surfaces, author boundary lineage and guarded transfer alternatives."""
from collections import Counter
from itertools import product
from pathlib import Path
import sys
from time import perf_counter_ns

import numpy as np

from wind076 import HERE, RAW, W075, load, receipt, write
from native037 import load_snapshot

sys.path.insert(0,str(HERE.parents[1]/"m6_plugin_refine_opposite_eye_048"))
from registration048 import Rays, pixel_to_yz, xyz_to_pixel


FRONT=np.eye(3)[:,[1,2,0]]
AS_MILLIMETRES=1000.


def native(data, *, historical=False, alternate=False):
    return {"world":data["world"],"triangles":data["alt_triangles" if alternate else "triangles"],
            "polygons":data["polygons"],"material_slots":(np.full(len(data["polygons"]),-1) if historical else data["material_slots"])}


def pair(body, angle, extra=None):
    scene={"subject":body,"occluders":{} if extra is None else extra}
    return Rays(scene,FRONT),Rays(scene,np.asarray(angle["world_camera"])[:3,:3])


def first_hit(views, yz):
    front,side=views
    hits,issue=front.hits(yz)
    if issue or not hits:
        return {"front":None,"proof":issue or "empty"}
    top=hits[0]
    check,issue=side.hits((np.asarray(top["world"]) @ side.basis)[:2])
    if issue or not check:
        return {"front":top,"proof":issue or "empty_oblique"}
    p=np.asarray(top["world"])
    alike=[hit for hit in check if (check[0]["depth"]-hit["depth"])*1000<=.002 and
            (hit["owner"],hit["polygon"])==(top["owner"],top["polygon"]) and
            np.linalg.norm(p-hit["world"])*1000<=.002]
    return {"front":top,"oblique":check[0],"proof":"same_native_polygon" if alike else "oblique_other_source_or_depth",
            "two_view_position_error_mm":float(np.linalg.norm(p-check[0]["world"])*1000)}


def vertex_visible(views, mesh, vertex):
    point=mesh["world"][vertex]
    evidence={}
    for name,view in zip(("front","oblique"),views,strict=True):
        candidates,error=view.hits((point @ view.basis)[:2])
        if error or not candidates:
            evidence[name]={"status":"unknown","reason":error or "empty"}
            continue
        first=candidates[0]
        gap=float(np.linalg.norm(np.asarray(first["world"])-point)*1000)
        owner_ok=any(hit["owner"]=="subject" and vertex in mesh["triangles"][hit["row"]]
                     for hit in candidates if (first["depth"]-hit["depth"])*1000<=.002)
        evidence[name]={"status":"verified" if owner_ok and gap<=.002 else "not_same_foremost_vertex",
                        "first_polygon":first["polygon"],"position_mm":gap}
    return evidence


def anchor(old, live, original, current, row, center, shared_uv, hard, boundary_index):
    a,b=old["world"][row],live["world"][row]
    uv_faces=shared_uv.get(row,[])
    witnesses={"historical":vertex_visible(original,old,row),"current":vertex_visible(current,live,row)}
    check=all(entry["status"]=="verified" for view in witnesses.values() for entry in view.values())
    return {"point":row,"ring_index":boundary_index,"admissible_for_diagnostic_fit":bool(uv_faces and check and row not in hard),
            "hard_protection":row in hard,"same_uv_retained_faces":uv_faces,"observation":witnesses,
            "before_mm":((a-center)*1000).tolist(),"current_mm":((b-center)*1000).tolist(),"delta_mm":((b-a)*1000).tolist()}


def fitting(anchors, held):
    if len(anchors)<4:
        return {"status":"too_few_verified_boundary_points","sample_count":len(anchors)},None
    coordinates=np.asarray([row["before_mm"][1:] for row in anchors]); fit_coords=np.c_[np.ones(len(anchors)),coordinates]
    offset=np.asarray([row["delta_mm"] for row in anchors]); value,_,rank,_=np.linalg.lstsq(fit_coords,offset,rcond=None)
    if rank<3:
        return {"status":"verified_boundary_points_rank_deficient","sample_count":len(anchors)},None
    predict=fit_coords@value
    error=np.linalg.norm(predict-offset,axis=1)
    samples=[{"vertex":row["point"],"scaled_error_mm":float(np.linalg.norm(np.r_[1,row["before_mm"][1:]] @ value-row["delta_mm"])),
              "normal_error_mm":float((np.r_[1,row["before_mm"][1:]]@value)[0]-row["delta_mm"][0])} for row in held]
    return {"status":"diagnostic_fit","points":len(anchors),"mean_normal_displacement_at_registered_axis_mm":float(value[0,0]),
            "fit_rms_mm":float(np.sqrt(np.mean(error**2))),"fit_max_mm":float(error.max()),
            "held_checks":samples,"held_max_mm":max((x["scaled_error_mm"] for x in samples),default=None),
            "used_ids":[row["point"] for row in anchors],"coefficients":value.tolist()},value


def reference_uv(base, raw, pairs):
    origins={}
    archive_uv=np.asarray(raw["uv"],dtype=np.float32)
    current_uv=base["uv_0"]
    loop_begin,loop_length=base["loop_start"],base["loop_total"]
    for old,new in pairs.items():
        span=slice(loop_begin[new],loop_begin[new]+loop_length[new])
        corners=raw["polyloops"][old]
        if not np.array_equal(current_uv[span],archive_uv[corners]):
            continue
        for vert in raw["polygons"][old]:
            origins.setdefault(vert,[]).append([old,new])
    return origins


def states_line(info, side):
    row=info["lines"][side]["target"]
    return {"sample_count":sum(p["status"]=="measured" for p in row["points"]),
            "own_center_inward_mm":row["sag_mm"][len(row["points"])//2],"points":row["points"]}


def sag(x):
    n=len(x)//2
    return float((x[0]+x[-1])/2-x[n]) if np.isfinite(x[[0,n,-1]]).all() else None


def slopes(samples):
    mid=len(samples)//2
    low,center,high=samples[mid-1:mid+2]
    return {"low_to_center":float((center-low)/.125) if np.isfinite([low,center]).all() else None,
            "center_to_high":float((high-center)/.125) if np.isfinite([center,high]).all() else None}


def traced(views, points):
    rows=[first_hit(views,np.asarray(yz)) for yz in points]
    x=np.array([r["front"]["world"][0]*1000 if r["proof"]=="same_native_polygon" else np.nan for r in rows])
    return rows,x


def values(x):
    return [float(y) if np.isfinite(y) else None for y in x]


def section(label, reads, old_pair, alt_pair, center, maps, fit):
    current={key:states_line(stage,label) for key,stage in reads.items()}
    points=np.asarray([p["plane_world_yz"] for p in current["before"]["points"]])
    before=current["before"]["points"]
    x=np.array([p["front"]["world"][0]*1000 if p["status"]=="measured" else np.nan for p in before])
    old,history=traced(old_pair,points)
    alt,alternative=traced(alt_pair,points)
    k=len(points)//2
    history_middle=old[k]["front"]
    variants=[]
    for dy,dz in product((-.344,0.,.344),repeat=2):
        _,shifted=traced(old_pair,points+np.array([dy,dz])/1000.)
        variants.append({"screen_shift_mm":[dy,dz],"historical_inward_from_own_chord_mm":sag(shifted)})
    transferred={}
    for name,coeff in fit.items():
        if coeff is None:
            continue
        sample=(points-center[1:])*1000.
        # Affine Δ(y,z) is inverted into the old chart before evaluating the old first layer.
        new_to_old=np.linalg.inv(np.eye(2)+coeff[1:,1:])
        old_coordinates=(sample-coeff[0,1:])@new_to_old
        _,raw=traced(old_pair,old_coordinates/1000.+center[1:])
        path=raw+np.c_[np.ones(len(raw)),old_coordinates]@coeff[:,0]
        endpoints_known=bool(np.isfinite(np.array([x[0],x[-1],path[0],path[-1]])).all())
        joined=path+np.linspace(x[0]-path[0],x[-1]-path[-1],len(path)) if endpoints_known else np.full(len(path),np.nan)
        transferred[name]={"old_yz_from_low_frequency_boundary_fit_mm":old_coordinates.tolist(),
            "transported_inward_from_own_chord_mm":sag(path),"center_delta_before_forcing_ends_mm":values([path[k]-x[k]])[0],
            "assumed_end_fixed_center_delta_mm":values([joined[k]-x[k]])[0],
            "assumed_end_fixed_slope_mm_per_mm":slopes(joined),"both_current_and_historical_endpoint_positions":endpoints_known,
            "historic_shape_not_qualified_for_transfer":True,"counterfactual_only":True}
    return {"historical":{"projected_points":old,"native_polygons":sorted({r["front"]["polygon"] for r in old if r["front"]}),
                          "old_center_inward_from_own_chord_mm":sag(history),"center":history_middle,
                          "first_surface_two_view_count":int(np.isfinite(history).sum()),"present_polygon_from_archived_face":maps.get(history_middle["polygon"])},
            "alternate":{"projected_points":alt,"center_inward_from_own_chord_mm":sag(alternative),
                         "maximum_paired_depth_difference_mm":float(np.nanmax(np.abs(alternative-history)))},
            "projection_variant":variants,"current":current,"transport_counterfactuals":transferred,
            "no_change_current_slope_mm_per_mm":slopes(x),"direct_old_slope_mm_per_mm":slopes(history),
            "direct_paste_center_delta_mm":values([history[k]-x[k]])[0],"current_visibility_is_observation_only":True}


def main():
    start=perf_counter_ns()
    dest=RAW/"analysis_001";dest.mkdir(exist_ok=False)
    fixed=load(RAW/"FROZEN.json")["sources"]; state=load(RAW/"construct_001/SOURCES.json")
    old=load(fixed["historical_mesh_original"]["path"]); maps=load(fixed["directed_v18_lineage"]["path"])
    registration=load(fixed["baseline_geometry_readback"]["path"])["registration"]
    camera=load(fixed["camera"]["path"]); center=np.asarray(registration["point_world"])
    current_data=np.load(state["native_current"]["path"],allow_pickle=False)
    old_data=np.load(state["native_archive"]["path"],allow_pickle=False)
    live=native(current_data); previous=native(old_data,historical=True)
    retained={int(k):v for k,v in state["same_current_directed_face_index"].items()}
    shared=reference_uv(current_data,old,retained)
    current_surfaces=load_snapshot(W075/"native/before")
    if not np.array_equal(current_surfaces["subject"]["world"],live["world"]):
        raise ValueError("Prior scene-ray occluder capture differs from the independent new native V21 read")
    past=pair(previous,camera["target_angle"]); new=pair(live,camera["target_angle"],current_surfaces["occluders"])
    alternate=pair(native(old_data,historical=True,alternate=True),camera["target_angle"])
    forbidden=set().union(*map(set,registration["hard_regions"].values()))
    ring=[anchor(previous,live,past,new,i,center,shared,forbidden,k) for k,i in enumerate(maps["outer_boundary"],1)]
    used=[point for point in ring if point["ring_index"]%5 and point["admissible_for_diagnostic_fit"]]
    held=[point for point in ring if not point["ring_index"]%5 and point["admissible_for_diagnostic_fit"]]
    cheek_array=(previous["world"]-center)*1000.
    seen=set(maps["outer_boundary"])|set(registration["transition_vertices"]); cheeks=[]
    for y,z in ((-5,-6),(5,-6),(-5,-9),(5,-9)):
        candidates=sorted((idx for idx in shared if idx not in seen and abs(cheek_array[idx,1]-y)<=2.5 and abs(cheek_array[idx,2]-z)<=2.5),
            key=lambda vertex:float(np.linalg.norm(cheek_array[vertex,1:]-[y,z])))
        for idx in candidates:
            c=anchor(previous,live,past,new,idx,center,shared,forbidden,None)
            if c["admissible_for_diagnostic_fit"]:
                seen.add(idx);cheeks.append({**c,"design_offset_mm":[y,z]});break
    fits={};coeff={}
    for name,anchors in {"all_verified_ring":used,"cheek_side_of_ring":[r for r in used if r["before_mm"][2]<-.75],
              "nasal_side_of_ring":[r for r in used if r["before_mm"][1]<0],
              "temple_side_of_ring":[r for r in used if r["before_mm"][1]>=0]}.items():
        fits[name],coeff[name]=fitting(anchors,[*held,*cheeks])
    held_lid=[]
    landmark=load(fixed["landmarks"]["path"])
    for led in landmark["holdout_lower_rim"]:
        spot=pixel_to_yz(led["target"],camera["front"])
        a,b=first_hit(past,spot),first_hit(new,spot)
        x=a["front"]; y=b["front"]
        matched=x and y and retained.get(x["polygon"])==y["polygon"]
        held_lid.append({"original_075_lower_rim_landmark":led,"old":a,"new":b,
             "exact_old_retained_face_matches_current":bool(matched),"common_projected_depth_offset_mm":
              (x["world"][0]-y["world"][0])*1000. if x and y else None})
    reads={key:load(W075/"reading_001"/key/"READINGS.json") for key in ("before","052","068")}
    sections={label:section(label,reads,past,alternate,center,retained,coeff) for label in ("registered_horizontal","longitudinal")}
    write(dest/"RESULTS.json",{"native_archive":state["native_archive"],"native_current":state["native_current"],
        "outer_ring":ring,"cheek_landmarks_not_fitted":cheeks,"held_lower_lid_anatomy":held_lid,"fits":fits,
        "section":sections,"same_side_central_target_qualified":False,"writes":0,"wall_ns":perf_counter_ns()-start})


if __name__=="__main__": main()
