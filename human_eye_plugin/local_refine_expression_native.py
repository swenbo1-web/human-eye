"""Register a coarse repair location and feed signed expression evidence to the native stroke."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from time import perf_counter_ns

import bpy
import numpy as np

from . import local_refine_coarse_eye_native as coarse
from . import local_refine_native as native
from .local_refine_coarse_eye_rank import prepare_eye, rank_prepared
from .local_refine_expression_fit import expression_repair


def _cameras(config):
    return [coarse.Camera(config["observation"]["cameras"][role]) for role in ("front","oblique")]


def _source(spec,config):
    disk,_ = native.isolated_file(spec)
    disk_hash = native.file_hash(disk)
    native.require(disk_hash == spec["expected_input_sha256"],"local_refine_expression_armed_file_changed")
    scene = bpy.context.scene
    obs = config["observation"]
    obj = scene.objects.get(obs["object_name"])
    native.require(obj is not None and obj.type == "MESH" and obj.visible_get(),"local_refine_expression_source_missing")
    return obj,disk_hash


def _within(xy,box):
    a,b,c,d = box
    return (a<=xy[...,0]) & (xy[...,0]<c) & (b<=xy[...,1]) & (xy[...,1]<d)


def _hard(front, config, mesh):
    projected = front.pixels(mesh.world)
    eyes = config["observation"]["eyes"]
    own = config["side"]
    other = "screen_right" if own=="screen_left" else "screen_left"
    a,_,c,_ = coarse.eye_band(eyes[own],front.size)[0]
    own_eye = (a<=projected[:,0]) & (projected[:,0]<c)
    # The top of the permitted cheek is independent of the detected dent.
    lid = own_eye & (projected[:,1]<config["upper_lid_y"])
    contra = _within(projected,coarse.eye_band(eyes[other],front.size)[0]) & ~lid
    return lid,contra


def _visual(config, front, oblique, registration):
    point = np.asarray(registration["point_world"])
    angle = oblique.pose(point)
    half = min(front.scale*.34,.035)
    frame = {"size":front.size,"coarse_current_scene":True,
             "views":{"front":front.pose(point),"portrait":front.pose(point),"target_angle":angle}}
    # Fix the detail camera to the original material region for both draft states.
    marker = {key: registration[field] for key,field in (("triangle","source_triangle"),("polygon","source_polygon"),
              ("vertices","source_vertices"),("corner_loops","source_corner_loops"),("barycentric","barycentric"))}
    frame["closeup"] = {"center_triangle":marker["triangle"],"target":point.tolist(),"scale":half,
                        "position":oblique.origin(oblique.pixels(point)).tolist(),"markers":[marker],
                        "outward":registration["view_direction_outward"]}
    return frame


def plan(spec):
    config = spec["expression_repair"]
    obj,disk_hash = _source(spec,config)
    state = bpy.app.driver_namespace.get(native.STORE,{"scope":None})
    if state["scope"] and state["scope"]["active"] is not None:
        raise ValueError("local_refine_expression_read_existing_preview_before_new_scope")
    if "same_side_history" in config:
        from .local_refine_same_side_native import plan as measure_source

        return measure_source(spec, obj, disk_hash)
    obs = config["observation"]
    read = coarse.capture(obj,obs,guard=lambda:native.guard_deadline(spec))
    broad = rank_prepared(prepare_eye(read["rank_input"]))
    front,oblique = _cameras(config)
    mesh = native.mesh_read(obj)
    surface = read["rank_input"]
    licensed = native.mask(config["licensed"],len(mesh.world),"local_refine_expression_scope_outside_native_mesh")
    support = native.mask(config["support"],len(mesh.world),"local_refine_expression_support_outside_native_mesh")
    lid,contra = _hard(front,config,mesh)
    licensed &= ~(lid | contra)
    a,b,c,d = config["box"]
    midpoint = np.array([(a+c)/2.,(b+d)/2.])
    candidates = [item for item in surface["seeds"] if item["side"]==config["side"] and item["oblique_visible"]
                  and min(item["barycentric"])>1e-5 and _within(np.array(item["first_hit_px"]),config["box"])
                  and licensed[mesh.faces[item["row"]]].all()]
    result = {"status":"keep_original","writes":0,"direction":"surface_outward_explicit_permit",
              "coarse_box_px":config["box"],"scope_source":"operator_indicated_rough_region",
              "blind_native_leads":[{k:v for k,v in item.items() if k not in {"patch_faces","hit_world_mm"}}
                                    for item in broad["candidates"]],
              "coverage":read["coverage"],"eligible_source_faces":len(candidates),"current_scope_not_a_damage_diagnosis":True}
    if not candidates or not lid.any() or not contra.any():
        return {**result,"reason":"native_same_skin_location_or_independent_protection_unverified"}
    selected = min(candidates,key=lambda row:(float(np.linalg.norm(np.array(row["first_hit_px"])-midpoint)),row["row"]))
    row = selected["row"]
    point = np.array(selected["hit_world_mm"])/(1000.*obs["units_m"])
    proof = {"object_name":obj.name,"frame":obs["frame"],"units_m":obs["units_m"],
             "source_triangle":row,"source_polygon":int(mesh.polygons[row]),"source_vertices":mesh.faces[row].tolist(),
             "source_corner_loops":mesh.loops[row].tolist(),"barycentric":selected["barycentric"],"point_world":point.tolist(),
             "view_direction_outward":config["direction"],"visibility_ray":{"origin_world":front.origin(selected["first_hit_px"]).tolist(),
                       "direction_world":list(front.direction),"max_distance_world":coarse.FAR},
             "hard_regions":{"lower_lid":np.flatnonzero(lid).tolist(),"contralateral_eye":np.flatnonzero(contra).tolist()},
             "transition_vertices":np.flatnonzero(licensed).tolist(),"max_radius_m":config["radius_mm"]/1000.}
    native.registered_surface(mesh,obj,proof)
    optics = _visual(config, front, oblique, proof)
    result.update(status="source_identified",source_triangle=row,source_pixel=selected["first_hit_px"],
                  source_polygon=proof["source_polygon"],oblique_pixel=selected["oblique_xy"],
                  registered_licensed_points=int(licensed.sum()),read_only_ring_control_points=int(support.sum()),
                  next_read=coarse._read_action(spec,obj.name,row),_expression_registration=proof,
                  _expression_visual=optics,armed_source_file_sha256=disk_hash)
    if spec.get("pictures") == "overview":
        current = coarse._subject(obj)["subject_state"]
        stamp = native.fingerprint([disk_hash,current,config["box"],native.frame_identity(bpy.context.scene)])
        result["observation_ref"] = "coarse-eye:"+stamp
        result["_coarse_eye_images"],result["image_work"] = coarse._frames(spec,obj,obs,None,stamp)
    return result


def oblique_check(spec):
    _,oblique = _cameras(spec["expression_repair"])
    return {"origin":oblique.position,"direction":np.asarray(oblique.direction),"reach":coarse.FAR}


def _two_view_vertices(spec,obj,mesh,requested):
    """Verify material points just inside incident faces, outside the protected write policy."""
    config = spec["expression_repair"]
    front,oblique = _cameras(config)
    obs = config["observation"]
    scene = bpy.context.scene
    graph = bpy.context.evaluated_depsgraph_get()
    slots = native.coordinates(obj.evaluated_get(graph).data.polygons,"material_index",1,np.int32)
    allowed = np.isin(slots[mesh.polygons],obs["skin_material_slots"])
    blocked = np.zeros_like(requested)
    blocked[mesh.faces[~allowed].ravel()] = True
    qualified = np.zeros_like(requested)
    eps = coarse.RAY_EPSILON_MM/(1000.*obs["units_m"])
    for row in np.flatnonzero(allowed & requested[mesh.faces].any(axis=1)):
        native.guard_deadline(spec)
        poly = int(mesh.polygons[row])
        triangle = mesh.faces[row]
        centre = mesh.world[triangle].mean(axis=0)
        for vertex in triangle[requested[triangle] & ~blocked[triangle] & ~qualified[triangle]]:
            point = .985*mesh.world[vertex] + .015*centre
            front_px = front.pixels(point)
            ok,_,_ = coarse._other_view(obj,scene,graph,front,point,poly,eps)
            if ok and np.all((front_px>=0)&(front_px<front.size)):
                side,_,_ = coarse._other_view(obj,scene,graph,oblique,point,poly,eps)
                qualified[vertex] = side
    return qualified


def _references(spec):
    refs, byte_count = [],0
    for item in spec["expression_repair"]["references"]:
        native.guard_deadline(spec)
        with Path(item["path"]).open("rb") as stream:
            data = stream.read(item["bytes"]+1)
        if len(data)!=item["bytes"] or sha256(data).hexdigest()!=item["sha256"]:
            raise ValueError("local_refine_expression_donor_bytes_changed")
        with np.load(BytesIO(data),allow_pickle=False) as source:
            native.require(set(source.files)=={"world_mm","faces"},"local_refine_expression_donor_array_invalid")
            refs.append({"name":item["name"],"points_mm":source["world_mm"],"triangles":source["faces"]})
        byte_count += len(data)
    return refs,byte_count


def estimate_delta(spec,scope,obj,live,amount):
    config = spec["expression_repair"]
    started = perf_counter_ns()
    front,_ = _cameras(config)
    units = scope["metres"]*1000.
    fit_ring = native.mask(config["support"],len(live.world),"local_refine_expression_support_outside_native_mesh")
    raw_edit = scope["weights"] > 0.
    paired = _two_view_vertices(spec,obj,live,fit_ring | raw_edit)
    qualified = paired & raw_edit
    reference_started = perf_counter_ns()
    refs,data_bytes = _references(spec)
    load_time = perf_counter_ns()-reference_started
    total = min(config["total_mm"],amount*float(scope["weights"].sum())*1000.)
    cap = min(config["peak_mm"],amount*1000.)
    same_side = config.get("same_side_history")
    model = expression_repair(live.world*units,live.faces,scope["anchor"]*units,
        np.column_stack((front.right,front.up,front.back)),qualified,paired&fit_ring,[] if same_side else refs,
        aperture_mm=config["aperture_mm"],ring_mm=config["ring_mm"],amount_mm=total,peak_mm=cap)
    name = "B_mm" if config["method"] == "expression_modes" else "A_mm"
    movement = model[name]
    note = {"method":config["method"],"pure_fit_status":model["status"],"pure_fit_reason":model["reason"],
            "fit":model["meta"],"same_skin_fit_vertices":int(np.count_nonzero(paired&fit_ring)),
            "eligible_brush_vertices":int(raw_edit.sum()),"paired_and_eligible_vertices":int(qualified.sum()),
            "pose_file_count":len(refs),"pose_source_bytes":data_bytes,"pose_load_ns":load_time,
            "peak_limit_mm":cap,"total_limit_mm":total}
    if config["method"] == "same_side_continuous":
        from .local_refine_same_side_native import proposed

        movement, history = proposed(spec, scope, obj, live, refs[0], qualified, paired & fit_ring,
                                     movement, cap, total)
        note["same_side_history"] = history
        if movement is None:
            return None, {**note, "status": "insufficient_evidence", "reason": history["reason"],
                          "wall_ns": perf_counter_ns()-started}
        note["continuous_stroke"] = history["continuous_stroke"]
    if movement is None or not np.any(movement>0.):
        status = "unchanged" if model["status"] == "unchanged" else "insufficient_evidence"
        return None,{**note,"status":status,"reason":model["reason"],"wall_ns":perf_counter_ns()-started}
    if config["method"] in ("continuous_total", "continuous_peak"):
        from .local_refine_continuous import continuous_stroke

        mesh = obj.data
        pairs = native.coordinates(mesh.edges, "vertices", 2, np.int32)
        boundary = (native.coordinates(mesh.edges, "use_edge_sharp", 1, np.bool_)
                    | native.coordinates(mesh.edges, "use_seam", 1, np.bool_))
        fixed = np.zeros(len(live.points), dtype=bool)
        fixed[pairs[boundary].ravel()] = True
        radial = np.linalg.norm((live.world - scope["anchor"]) @ np.column_stack(
            (front.right, front.up)), axis=1) * units / config["aperture_mm"]
        movement, details = continuous_stroke(
            live.world * units, live.faces, scope["direction"], radial, qualified, movement, fixed,
            match=config["method"].removeprefix("continuous_"), total_limit=total, peak_limit=cap,
            slope_limit=native.MAX_SLOPE, guard=lambda: native.guard_deadline(spec))
        note["continuous_stroke"] = details
        if movement is None:
            return None, {**note, "status": "insufficient_evidence", "reason": details["reason"],
                          "wall_ns": perf_counter_ns() - started}
    native.require(np.all(movement>=0.) and not np.any(movement[~qualified])
                   and float(movement.max())<=cap and float(movement.sum())<=total,
                   "local_refine_expression_estimated_write_exceeds_permit")
    return movement[:,None]/units*scope["direction"],{**note,"status":"proposed",
            "reason":"same_skin_outward_proposal_within_registered_allowance",
            "planned_total_mm":float(movement.sum()),"planned_peak_mm":float(movement.max()),
            "wall_ns":perf_counter_ns()-started}
