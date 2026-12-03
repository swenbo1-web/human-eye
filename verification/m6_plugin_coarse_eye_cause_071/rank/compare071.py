"""Freeze the shared physical rankings, then score via independent native change fields."""
from pathlib import Path
from time import perf_counter_ns
import sys
import tracemalloc

import numpy as np

from fixtures071 import ROOT,pin,put,read

sys.path.insert(0,str(Path(__file__).resolve().parents[3]))
from human_eye_plugin.local_refine_coarse_eye_rank import fit_eye_weights,prepare_eye,rank_prepared


FIELDS = ("points_world_mm","triangles","triangle_corner_normals_world","material_index","screen_xy")
DEVELOPMENT = ROOT/"known_capture_003"
FACE = ROOT/"face_capture_003"
CONTROLS = ROOT/"blind_capture_001"
FACE_ROLES = {"f01":"normal","f02":"geometry","f03":"normal","f04":"mixed","f05":"light","f06":"occluded"}
PRIVATE_CAL = {"d02":("d01",None),"d03":("d01","d01"),"d04":("d01","d02"),
               "d07":("d06","d06"),"t02":("t01",None),"f02":("f01",None),
               "f03":("f01","f01"),"f04":("f01","f02"),"f06":("f01",None)}


def capture_directory(key):
    return (FACE if key in ("f01","f02") else CONTROLS if key.startswith("f") else DEVELOPMENT)/key


def source(key):
    directory = capture_directory(key)
    with np.load(directory/"ARRAYS.npz",allow_pickle=False) as handle:
        arrays = {name:handle[name] for name in (*FIELDS,"polygons","loops")}
    meta = read(directory/"VISIBILITY.json")
    return arrays,meta


def normals_by_loop(source):
    cor = source["loops"].ravel()
    buf = np.zeros((int(cor.max())+1,3))
    buf[cor] = source["triangle_corner_normals_world"].reshape(-1,3)
    return buf


def vertex_field(asset,baseline):
    a,b=asset["points_world_mm"],baseline["points_world_mm"]
    if a.shape != b.shape:
        raise ValueError("no certified common native vertex mapping")
    return np.linalg.norm(a-b,axis=1)


def direction_field(asset,baseline):
    a,b=normals_by_loop(asset),normals_by_loop(baseline)
    if a.shape != b.shape:
        raise ValueError("no certified common native corner mapping")
    if not np.array_equal(np.unique(asset["loops"]),np.unique(baseline["loops"])):
        raise ValueError("native common corner IDs could not be confirmed")
    return np.degrees(np.arctan2(np.linalg.norm(np.cross(a,b),axis=1),np.einsum("ij,ij->i",a,b)))


def visibility_reasons(meta):
    result={}
    for seed in meta["seeds"]:
        result[seed["row"]]=seed
    return result


def truth(key, current, meta):
    shape_ref, normal_ref = PRIVATE_CAL.get(key,(None,None))
    faces, skin = current["triangles"], current["material_index"] == 0
    changed = vertex_field(current,source(shape_ref)[0]) if shape_ref else np.zeros(len(current["points_world_mm"]))
    angles = direction_field(current,source(normal_ref)[0]) if normal_ref else np.zeros(int(current["loops"].max())+1)
    shape = np.any(changed[faces]>.008,axis=1) & skin
    normals = np.any(angles[current["loops"]]>.05,axis=1) & skin
    if key in ("f03","f04"):
        with np.load(ROOT/"blind_controls_001"/(key+"_PRIVATE.npz"),allow_pickle=False) as labels:
            authored=labels["normal_loop_mask"]
        other=(angles>.05)&(~authored)
        if other.any():
            raise ValueError(f"normal-only control has {int(other.sum())} unplanned loop divergences exceeding .05 deg")
    area = np.linalg.norm(np.cross(current["points_world_mm"][faces[:,1]]-current["points_world_mm"][faces[:,0]],
                                   current["points_world_mm"][faces[:,2]]-current["points_world_mm"][faces[:,0]]),axis=1)*.5
    field = np.c_[shape,normals]
    box = np.stack([eye["front_extent_px"] for eye in meta["coverage"].values()])
    vertices_px=current["screen_xy"][faces]
    lower,upper=vertices_px.min(axis=1),vertices_px.max(axis=1)
    in_band=np.any((lower[:,0,None] <= box[:,2]) & (upper[:,0,None]>=box[:,0]) &
                   (lower[:,1,None] <= box[:,3]) & (upper[:,1,None]>=box[:,1]),axis=1)
    seeds=visibility_reasons(meta)
    observed=np.isin(np.arange(len(faces)),list(seeds))
    verified=np.isin(np.arange(len(faces)),[row for row,info in seeds.items() if info["oblique_visible"]])
    observed_damage = observed & np.any(field,axis=1)
    verified_damage = verified & np.any(field,axis=1)
    den={"total_native_triangle_area_mm2":float(area[np.any(field,axis=1)].sum()),
         "whole_damage_triangles":int(np.count_nonzero(np.any(field,axis=1))),
         "whole_damage_area_by_layer_mm2":area@field,
         "confirmed_outside_coarse_bands_triangle_area_mm2":float(area[np.any(field,axis=1)&~in_band].sum()),
         "in_box_not_sampled_as_visible_skin_triangle_area_mm2":float(area[np.any(field,axis=1)&in_band&~observed].sum()),
         "front_visible_native_triangle_area_mm2":float(area[observed_damage].sum()),
         "front_and_oblique_native_triangle_area_mm2":float(area[verified_damage].sum()),
         "front_sampled_skin_damage_px2":sum(seeds[i]["area_px2"] for i in np.flatnonzero(observed_damage)),
         "paired_sampled_skin_damage_px2":sum(seeds[i]["area_px2"] for i in np.flatnonzero(verified_damage)),
         "exact_scorer_native_rows": np.flatnonzero(np.any(field,axis=1)).tolist(),
         "front_area_by_state_px2":{key:value["front_area_by_first_hit_px2"] for key,value in meta["coverage"].items()},
         "maximum_position_change_mm":float(changed.max()), "maximum_direction_change_deg":float(angles.max())}
    den["whole_damage_area_by_layer_mm2"] = den["whole_damage_area_by_layer_mm2"].tolist()
    return field,area,den


def same_input_digests(key):
    directory = capture_directory(key)
    return {file:pin(directory/file) for file in ("ARRAYS.npz","VISIBILITY.json","CALL.json","PROCESS.json")}


def rank(key, weights):
    arrays,meta = source(key)
    t = perf_counter_ns()
    tracemalloc.start()
    common=prepare_eye({k:arrays[k] for k in FIELDS} | {"seeds":meta["seeds"]})
    _,peak=tracemalloc.get_traced_memory()
    tracemalloc.stop()
    elapsed_instrumented=perf_counter_ns()-t
    # Timing without the Python allocation sampler.
    common=prepare_eye({k:arrays[k] for k in FIELDS} | {"seeds":meta["seeds"]})
    return common,{"A":rank_prepared(common),"B":rank_prepared(common,weights),
                   "shared_peak_traced_bytes":peak,"instrumented_feature_wall_ns":elapsed_instrumented,
                   "capture_ns":meta["capture_ns"],"asset":meta["actual_asset"],"input":same_input_digests(key)}


def score(arm,field,area,meta,den):
    all_selected=set()
    selections=[]
    meta=visibility_reasons(meta)
    def projected(rows):
        return sum(meta[i]["area_px2"] for i in rows)

    for item in arm["candidates"]:
        rows=set(item["patch_faces"])
        if not rows or rows & all_selected or not all(meta[row]["oblique_visible"] for row in rows):
            raise ValueError("ranked region invariants broken")
        all_selected.update(rows)
        labels=field[list(rows)]
        native=item["source_triangle"]
        observed=item["evidence"]["supported_observations"]
        support=np.array(["local_shape_residual" in observed,"resolved_shading_direction_difference" in observed])
        layers=np.any(labels,axis=0)
        hitrows={row for row in rows if field[row].any()}
        selections.append({"source_triangle":native,"anchor_hits_truth":bool(field[native].any()),
            "patch_hits_truth":bool(hitrows),"native_pixels_in_damage":projected(hitrows),"area_px2":projected(rows),
            "layers_in_patch":layers.tolist(),"layer_evidence_at_anchor":support.tolist(),
            "unsupported_layer_flags":(support&~layers).tolist(),"truth_layers_not_supported":(layers&~support).tolist(),
            "established_defect":item["evidence"]["localized_defect_confirmed"],"protected_observation":item["protection"] != "read_only_local_observation"})
    if len(selections)>3 or projected(all_selected)>arm["area_budget"]["permitted_px2"]+1e-4:
        raise ValueError("ranked region over frozen budget")
    correct={row for row in all_selected if field[row].any()}
    pixels=projected(correct)
    full, visible = den["total_native_triangle_area_mm2"],den["front_sampled_skin_damage_px2"]
    return {"ranked_regions":selections,"first_region_hit":bool(selections and selections[0]["patch_hits_truth"]),
            "first_anchor_hit":bool(selections and selections[0]["anchor_hits_truth"]),
            "top3_hit":bool(correct),"top3_true_layers":np.any(field[list(correct)],axis=0).tolist(),
            "first_region_selected_area_px2":selections[0]["area_px2"] if selections else 0.,
            "damage_sample_mass_inside_px2":pixels,
            "projected_area_precision":pixels/projected(all_selected) if all_selected else None,
            "front_visible_coarse_area_recall":pixels/visible if visible else None,
            "full_damage_native_triangle_recall":float(area[list(correct)].sum()/full) if full else None,
            "front_paired_damage_left_unranked_px2":den["paired_sampled_skin_damage_px2"]-pixels,
            "wrong_defect_certifications":int(sum(item["established_defect"] for item in selections)),
            "protected_edit_proposals":sum(bool(item["write_permission"]) for item in arm["candidates"])}


def training(out):
    packets=[]
    rows={}
    for key in sorted(p.name for p in DEVELOPMENT.glob("d*")):
        arrays,meta=source(key)
        prepared=prepare_eye({name:arrays[name] for name in FIELDS}|{"seeds":meta["seeds"]})
        labels,_,den=truth(key,arrays,meta)
        usable = [row for row in prepared["rows"] if key != "d09"]
        y=np.asarray([labels[row["row"]] for row in usable],dtype=bool).reshape((-1,2))
        packets.append(([row["features"] for row in usable],y))
        rows[key]={"positive_paired_rows":y.sum(axis=0).tolist(),"paired_rows_in_fit":len(y),
                   "sampled_truth":den,"input":same_input_digests(key)}
    weights=fit_eye_weights(packets)
    put(out/"FROZEN_WEIGHTS.json",weights)
    put(out/"DEVELOPMENT_INPUTS.json",{"rows":rows,"fit_model_parameters_bytes":8*weights["parameter_count"],
                "source_group_count":1,"characters_in_fit":2,"native_occluded_kept_for_evaluation_only":"d09",
                "weight_module":pin(Path(__file__).resolve().parents[3]/"human_eye_plugin/local_refine_coarse_eye_rank.py")})
    return weights


if __name__=="__main__":
    mode, generation=sys.argv[1:3]
    out=ROOT/generation
    if mode=="train":
        out.mkdir(exist_ok=False)
        training(out)
    if mode=="predict":
        weights=read(out/"FROZEN_WEIGHTS.json")
        predictions=out/"locked_predictions"
        predictions.mkdir(exist_ok=False)
        keys=sys.argv[3:]
        for key in keys:
            _, result=rank(key,weights)
            print(key, [sorted(x["source_triangle"] for x in result[arm]["candidates"]) for arm in ("A","B")], flush=True)
            put(predictions/(key+".json"),result)
    if mode=="score":
        predictions=out/"locked_predictions"
        results={}
        known = read(ROOT/"frozen_known_001/KNOWN_PRIVATE.json")["scoring_only"]
        for file in sorted(predictions.glob("*.json")):
            key=file.stem
            arrays,meta=source(key)
            result=read(file)
            try:
                labels,area,den=truth(key,arrays,meta)
                role=known[key]["role"] if key in known else FACE_ROLES[key]
                results[key]={"truth":den,"role":role,"locked_prediction":pin(file),**{
                    arm:score(result[arm],labels,area,meta,den) for arm in ("A","B")}}
            except ValueError as e:
                results[key]={"score_state":"unknown","reason":str(e),"locked_prediction":pin(file)}
        print(put(out/"SCORES.json",results))
