"""Trace current registered render edges back to actual Blender surface witnesses."""
from collections import Counter, defaultdict
from pathlib import Path
from time import perf_counter_ns

import bpy
import numpy as np

from . import local_refine_coarse_eye_native as coarse
from . import local_refine_native as native
from . import local_refine_visual as visual
from .local_refine_visible_seam_rank import rank_visible_seams


_previous = None
SECOND_LAYER_MM = 1.5


def _render_data(spec,config,scene,obj,key):
    global _previous
    if _previous is not None and _previous[0] == key:
        record = _previous[1]
        for original in record["frames"].values():
            current = visual.image_pin(Path(original["path"]))
            native.require(current["sha256"] == original["sha256"],"visible_seam_current_photo_bytes_changed")
        return record, True
    front,angle = (coarse.Camera(config["cameras"][name]) for name in ("front","oblique"))
    target = obj.matrix_world.translation
    recipe = {"size":front.size,"views":{"portrait":front.pose(target),"front":front.pose(target),
                                       "target_angle":angle.pose(target)},
              "coarse_current_scene":True,"seam_controls":True}
    geometry = native.mesh_read(obj).geometry()
    _,appearance,_ = visual.context(scene,obj,geometry)
    slot = visual._visual_root(spec["output_root"])
    frames,worker = visual._owned_snapshot(recipe,scene,obj,geometry,appearance,slot,
                                           ("portrait","target_angle"),spec["deadline_ns"])
    portrait = frames["portrait"]
    raw_controls = portrait.pop("render_controls")
    render_audit, pixels = {},{}
    read_start = perf_counter_ns()

    def decode(photo):
        native.require(photo["camera"] == portrait["camera"],"visible_seam_control_camera_mismatch")
        rows,_ = visual._studio_png_pixels(photo["path"],front.size,(0,0,front.size,front.size),spec["deadline_ns"])
        return np.frombuffer(b"".join(rows),dtype=np.uint8).reshape(front.size,front.size,3)

    pixels["current"] = decode(portrait)
    for kind,record in raw_controls.items():
        packet = {field:value for field,value in record.items() if field != "frame"}
        packet["source_png"] = record["frame"]["sha256"] if "frame" in record else None
        if "frame" in record:
            pixels[kind] = decode(record["frame"])
        render_audit[kind] = packet
    native.require("repeat" in pixels,"visible_seam_repeat_render_required")
    record = {"frames":frames,"controls":render_audit,"pixels":pixels,"worker":worker,
              "decode_ns":perf_counter_ns()-read_start}
    _previous = key,record
    return record,False


def _trace(pixel,front,angle,scene,graph,obj,mesh,polys,config):
    xy = [value+.5 for value in pixel]
    hit,where,norm,polygon,owner,_ = front.ray(scene,graph,xy)
    if not hit:
        return {"pixel":pixel,"status":"no_first_surface"}
    if owner.original != obj:
        return {"pixel":pixel,"status":"first_surface_is_other_object","object":owner.original.name_full}
    if polygon not in polys or int(mesh["slots"][polys[polygon][0]]) not in config["skin_material_slots"]:
        return {"pixel":pixel,"status":"first_surface_is_different_skin_layer","source_polygon":int(polygon)}
    mm = 1000*config["units_m"]
    epsilon = coarse.RAY_EPSILON_MM/mm
    native_point = np.asarray(where,dtype=np.float64)
    identified = coarse._triangle(native_point,polys[polygon],mesh,epsilon)
    if identified is None or np.asarray(norm) @ front.back <= .15:
        return {"pixel":pixel,"status":"first_native_triangle_unverified","source_polygon":int(polygon)}
    row,bary = identified
    visible,reason,other = coarse._other_view(obj,scene,graph,angle,native_point,polygon,epsilon)
    adjacent,behind,_,other_face,other_owner,_ = scene.ray_cast(
        graph,where + front.direction*epsilon, front.direction, distance=SECOND_LAYER_MM/mm)
    slot = int(mesh["slots"][row])
    nearby = None
    if adjacent:
        same = other_owner.original == obj
        other_slot = int(mesh["slots"][polys[other_face][0]]) if same and other_face in polys else None
        nearby = {"gap_mm":(behind-where).length*mm,"same_native_mesh":same,
                  "same_material":same and other_slot == slot,"source_polygon":int(other_face) if same else None,
                  "within_reported_depth_mm":SECOND_LAYER_MM+coarse.RAY_EPSILON_MM}
    return {"pixel":pixel,"status":"paired" if visible else "front_only","source_triangle":row,
            "source_polygon":int(polygon),"source_corners":mesh["triangles"][row].tolist(),"barycentric":list(bary),
            "hit_world_mm":(native_point*mm).tolist(),"material_slot":slot,"oblique_pixel":other,
            "second_view_reason":reason,"nearby_behind":nearby}


def _candidate(entry,idx,ref,capture,scene,graph,obj,mesh,polys,config,spec,front,angle):
    edge = [_trace(pixel,front,angle,scene,graph,obj,mesh,polys,config) for pixel in entry["strongest_edge"]]
    checks = Counter()
    a,b,c,d = entry["image_box"]
    for sample in capture["samples"]:
        x,y = sample["xy"]
        if a <= x < c and b <= y < d:
            checks[sample["state"]] += sample["area_px2"]
    strongest = next((item for item in edge if item["status"] == "paired"),None)
    both = all(item["status"] == "paired" for item in edge)
    return {**entry,"index":idx,"native_edge":edge,"both_source_points_verified_in_two_views":both,
            "observed_window_cells_px2":dict(checks),"write_permission":False,
            "interpretation":"camera_luma_response_only; normal, light, material and surface overlap may coexist",
            "next_read":coarse._read_action(spec,obj.name,strongest["source_triangle"]) if strongest else None,
            "close_view":{"op":"diagnose_visible_seam","session_id":spec["session_id"],"pictures":"detail",
                          "picture_ref":ref,"candidate_index":idx} if strongest else None}


def _specified(point,ref,ranked,scene,graph,obj,mesh,polys,config,spec,front,angle):
    if point is None:
        return None
    x,y = point
    for side,area in ranked["coverage"].items():
        a,b,c,d = area["image_box"]
        if a <= x < c and b <= y < d:
            result = _trace(point,front,angle,scene,graph,obj,mesh,polys,config)
            result.update(screen_side=side,write_permission=False,next_read=None,close_view=None)
            if result["status"] == "paired":
                result.update(next_read=coarse._read_action(spec,obj.name,result["source_triangle"]),
                    close_view={"op":"diagnose_visible_seam","session_id":spec["session_id"],"pictures":"detail",
                                "picture_ref":ref,"pixel":point})
            return result
    return {"pixel":point,"status":"outside_registered_rough_range","write_permission":False}


def dispatch(spec):
    started = perf_counter_ns()
    native.guard_deadline(spec)
    approved,_ = native.isolated_file(spec)
    source_hash = native.file_hash(approved)
    native.require(source_hash == spec["expected_input_sha256"],"visible_seam_armed_source_file_changed")
    config = spec["coarse_eye"]
    scene = bpy.context.scene
    obj = scene.objects.get(config["object_name"])
    native.require(obj is not None and obj.type == "MESH" and obj.visible_get(),"visible_seam_subject_unavailable")
    captured = coarse.capture(obj,config,guard=lambda:native.guard_deadline(spec))
    geometry = captured["source_state_sha256"]
    appearance = coarse._appearance(scene,obj,geometry)
    key = native.fingerprint([source_hash,geometry,appearance,config,native.frame_identity(scene),
                              native.scene_manifest(scene),str(spec["output_root"])])
    ref = "visible-seam:"+key
    native.require(spec.get("picture_ref",ref)==ref,"visible_seam_picture_expired_reobserve")
    render, reused = _render_data(spec,config,scene,obj,key)
    pixels = render["pixels"]
    point = spec.get("pixel")
    ranked = rank_visible_seams(config["eyes"],pixels["current"],pixels["repeat"],
              normal_only=pixels.get("normal_only"),lighting_only=pixels.get("lighting_only"),pixel=point)
    mesh = coarse._subject(obj)
    polys = defaultdict(list)
    for row,polygon in enumerate(mesh["polygons"]):
        polys[int(polygon)].append(row)
    graph = bpy.context.evaluated_depsgraph_get()
    front,angle = (coarse.Camera(config["cameras"][name]) for name in ("front","oblique"))
    choices = [_candidate(row,index,ref,captured,scene,graph,obj,mesh,polys,config,spec,front,angle)
               for index,row in enumerate(ranked["candidates"],1)]
    for choice in choices:
        if point is not None and choice["close_view"]:
            del choice["close_view"]["candidate_index"]
            choice["close_view"]["pixel"] = point
    specified = _specified(point,ref,ranked,scene,graph,obj,mesh,polys,config,spec,front,angle)
    result = {**ranked,"candidates":choices,"observation_ref":ref,"picture_ref":ref,
              "specified_native":specified,
              "armed_source_file_sha256":source_hash,"source_geometry_sha256":captured["source_geometry_sha256"],
              "source_native_coverage":captured["coverage"],"source_object":obj.name,"frame":config["frame"],
              "render_controls":render["controls"],"source_render_counts":{"reused":reused,
                  "worker":None if reused else render["worker"],"decode_ns":0 if reused else render["decode_ns"]},
              "current_front_sha256":render["frames"]["portrait"]["sha256"],"writes":0,
              "cause":"unresolved; an optical response alone does not establish a defect or a target surface",
              "work_ns":perf_counter_ns()-started}
    if spec["pictures"] == "overview":
        result["_coarse_eye_images"] = [{**photo,"observation_sha256":key,"view":role,"role":role,"original_crop":False}
                                        for role,photo in render["frames"].items()]
    if spec["pictures"] == "detail":
        if specified is not None:
            witness,side = specified,specified.get("screen_side")
        else:
            index = spec["candidate_index"]-1
            choice = choices[index] if index < len(choices) else None
            witness = next((p for p in choice["native_edge"] if p["status"] == "paired"),None) if choice else None
            side = choice["screen_side"] if choice else None
        if witness is not None and witness["status"] == "paired":
            _,w,_ = coarse.eye_band(config["eyes"][side],front.size)
            centred = {**witness,"eye_width_mm":w*front.world_per_pixel*config["units_m"]*1000}
            images,work = coarse._frames(spec,obj,config,centred,key)
            native.require(images[0]["role"] == "portrait" and images[0]["sha256"] == result["current_front_sha256"],
                           "visible_seam_detail_original_photo_changed")
            result.update(_coarse_eye_images=images,image_work=work)
        else:
            result["detail_status"] = "unknown_no_verified_native_source"
    native.guard_deadline(spec)
    native.require(native.file_hash(approved)==source_hash,"visible_seam_armed_source_file_changed")
    return result
